"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { apiFetch, ApiError, downloadOriginalFile, downloadPdfReport } from "@/lib/api";
import { Icon, PageHeader, Ring } from "../../ui";
import { AiHighlightedText } from "../../../(public)/tool";
import { useT } from "@/lib/i18n";

interface Flag {
  id: string;
  type: string;
  severity: string;
  count: number;
  details: Record<string, unknown>;
}

interface Match {
  id: string;
  start_char: number;
  end_char: number;
  matched_text: string;
  source_title: string;
  source_url: string | null;
  source_lang: string;
  match_kind: string;
  score: number;
}

interface MTSegment {
  id: string;
  start_char: number;
  end_char: number;
  probability: number;
  mt_kind: string;
}

interface CheckDetail {
  id: string;
  filename: string;
  work_title: string | null;
  student_name: string | null;
  group_name: string | null;
  file_size: number;
  status: string;
  word_count: number | null;
  language: string | null;
  similarity_percent: number | null;
  similarity_sources_count: number | null;
  ai_percent: number | null;
  ai_model_version: string | null;
  ai_experimental?: boolean;
  ai_disclaimer?: string | null;
  flagged_percent?: number | null;
  mt_flag: boolean | null;
  mt_percent: number | null;
  stylometry_score: number | null;
  stylometry_prev_count?: number | null;
  internet_percent?: number | null;
  repo_percent?: number | null;
  excluded_sources: string[];
  created_at: string;
  completed_at: string | null;
  flags: Flag[];
  matches: Match[];
  mt_segments: MTSegment[];
  text_preview: string | null;
  full_text: string | null;
  error_message?: string | null;
  ocr_used?: boolean;
  origin?: string;
  ai_highlight_allowed?: boolean;
  ai_sections?: AiSection[];
  ai_spans?: [number, number][];
  web_search_status?: string | null;
  web_search_note?: string | null;
  report_version?: number;
  report_updated_at?: string | null;
  report_update_note?: string | null;
  web_hits?: Array<{
    id: string;
    query_text: string;
    url: string;
    fetched_at: string;
    match_excerpt: string;
    score: number;
    source_title?: string | null;
  }>;
}

const FLAG_LABELS: Record<string, string> = {
  homoglyph: "Подмена букв",
  invisible_char: "Невидимые символы",
  hidden_text: "Скрытый текст",
  spaced_text: "Разрядка",
  quote_abuse: "Кавычки",
};

const FLAG_HOW: Record<string, string> = {
  homoglyph:
    "Буквы заменены на похожие из другого алфавита (кириллица ↔ латиница): слово выглядит прежним, но не совпадает при поиске.",
  invisible_char:
    "В текст вставлены невидимые символы нулевой ширины — они разбивают слова, чтобы обойти поиск совпадений.",
  hidden_text:
    "В документе есть скрытый текст (белый цвет, крошечный кегль): не виден при чтении, но влияет на объём.",
  spaced_text:
    "Буквы в словах разделены пробелами («р а з р я д к а»), чтобы слово не распознавалось целиком.",
  quote_abuse:
    "Слишком большая доля текста заключена в кавычки, чтобы исключить её из проверки как цитаты.",
};

const SEVERITY_STYLES: Record<string, string> = {
  high: "bg-red-50 text-red-700",
  medium: "bg-yellow-50 text-yellow-700",
  low: "bg-gray-50 text-gray-600",
};

const SEVERITY_LABELS: Record<string, string> = {
  high: "высокий риск",
  medium: "средний риск",
  low: "низкий риск",
};

const LANG_LABELS: Record<string, string> = {
  "uz-Latn": "узбекский (латиница)",
  "uz-Cyrl": "узбекский (кириллица)",
  ru: "русский",
  mixed: "смешанный",
};

function formatSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function simColor(pct: number) {
  if (pct >= 50) return "text-red-600";
  if (pct >= 20) return "text-yellow-700";
  return "text-green-700";
}

function isVisibleMatch(check: CheckDetail, m: Match): boolean {
  if (Math.round(m.score * 100) <= 0) return false;
  const docWords = check.word_count || 0;
  if (!docWords) return true;
  const frag = (m.matched_text || "").trim().split(/\s+/).filter(Boolean).length;
  return Math.round((100 * frag) / docWords) > 0;
}

function visibleMatches(check: CheckDetail): Match[] {
  return check.matches.filter((m) => isVisibleMatch(check, m));
}

// ─── Highlighted text ───────────────────────────────────────────────────────

interface Segment {
  text: string;
  matchIdx: number | null; // null = plain text
}

function buildSegments(text: string, matches: Match[]): Segment[] {
  // Sort ranges by start position; skip if out of bounds
  const ranges = matches
    .map((m, i) => ({
      start: m.start_char,
      end: Math.min(m.end_char, text.length),
      idx: i,
    }))
    .filter((r) => r.start < text.length && r.end > r.start)
    .sort((a, b) => a.start - b.start);

  const segs: Segment[] = [];
  let pos = 0;

  for (const range of ranges) {
    if (range.start < pos) continue; // overlapping — skip
    if (range.start > pos) {
      segs.push({ text: text.slice(pos, range.start), matchIdx: null });
    }
    segs.push({ text: text.slice(range.start, range.end), matchIdx: range.idx });
    pos = range.end;
  }
  if (pos < text.length) {
    segs.push({ text: text.slice(pos), matchIdx: null });
  }
  return segs;
}

function HighlightedText({
  text,
  matches,
  activeIdx,
  onMatchClick,
}: {
  text: string;
  matches: Match[];
  activeIdx: number | null;
  onMatchClick: (idx: number) => void;
}) {
  const segments = buildSegments(text, matches);

  return (
    <div className="text-sm leading-relaxed text-gray-800 whitespace-pre-wrap font-sans">
      {segments.map((seg, i) => {
        if (seg.matchIdx === null) {
          return <span key={i}>{seg.text}</span>;
        }
        const m = matches[seg.matchIdx];
        const isActive = seg.matchIdx === activeIdx;
        const kind = m.match_kind; // exact | paraphrase | cross_lingual
        const activeClass =
          kind === "exact" ? "bg-red-400 text-white"
          : kind === "cross_lingual" ? "bg-purple-400 text-white"
          : kind === "web" ? "bg-orange-400 text-white"
          : "bg-yellow-400 text-gray-900";
        const idleClass =
          kind === "exact" ? "bg-red-100 text-red-900 hover:bg-red-200"
          : kind === "cross_lingual" ? "bg-purple-100 text-purple-900 hover:bg-purple-200"
          : kind === "web" ? "bg-orange-100 text-orange-900 hover:bg-orange-200"
          : "bg-yellow-100 text-yellow-900 hover:bg-yellow-200";
        return (
          <mark
            key={i}
            onClick={() => onMatchClick(seg.matchIdx!)}
            title={`${m.source_title} · ${(m.score * 100).toFixed(0)}%`}
            className={`cursor-pointer rounded px-0.5 transition-colors ${isActive ? activeClass : idleClass}`}
          >
            {seg.text}
          </mark>
        );
      })}
    </div>
  );
}

// ────────────────────────────────────────────────────────────────────────────

interface AiSection {
  kind: "intro" | "chapter" | "conclusion" | "refs" | "part" | "front" | "annotation";
  n: number | null;
  title: string;
  words: number;
  ai_percent: number | null;
}

function AiSections({ sections }: { sections: AiSection[] }) {
  const { L, num, pctHeadline } = useT();
  const label = (s: AiSection) => {
    switch (s.kind) {
      case "intro":
        return L("Введение", "Kirish", "Introduction");
      case "conclusion":
        return L("Заключение", "Xulosa", "Conclusion");
      case "annotation":
        return L(
          "Аннотации (часто машинный перевод)",
          "Annotatsiyalar (koʻpincha mashina tarjimasi)",
          "Annotations (often machine translation)"
        );
      case "refs":
        return L("Список литературы", "Adabiyotlar", "References");
      case "front":
        return L("Титул и содержание", "Titul va mundarija", "Title and contents");
      case "chapter":
        return s.n ? L(`Глава ${s.n}`, `${s.n}-bob`, `Chapter ${s.n}`) : s.title || L("Глава", "Bob", "Chapter");
      default:
        return L(`Часть ${s.n}`, `${s.n}-qism`, `Part ${s.n}`);
    }
  };
  return (
    <div className="border rounded-xl">
      <div className="px-5 py-3 border-b">
        <p className="text-sm font-medium">{L("ИИ по разделам", "Boʻlimlar boʻyicha SI", "AI by section")}</p>
      </div>
      <ul className="px-5 py-3 space-y-2.5">
        {sections.map((s, i) => (
          <li key={i} className="grid grid-cols-[minmax(0,140px)_1fr_48px] items-center gap-3 text-sm">
            <span className="truncate" title={s.title || undefined}>
              {label(s)}
              <span className="block text-xs text-gray-400">{num(s.words)} {L("слов", "soʻz", "words")}</span>
            </span>
            {s.ai_percent == null ? (
              <span className="text-xs text-gray-400 col-span-2">{L("не оценивается", "baholanmaydi", "not scored")}</span>
            ) : (
              <>
                <span className="h-2 rounded-full bg-gray-200 overflow-hidden">
                  <span
                    className={`block h-full ${s.ai_percent >= 50 ? "bg-red-500" : s.ai_percent >= 20 ? "bg-amber-500" : "bg-green-600"}`}
                    style={{ width: `${Math.min(100, s.ai_percent)}%` }}
                  />
                </span>
                <span className="text-right tabular">{pctHeadline(s.ai_percent)}% <span className="text-[10px] uppercase tracking-wide text-gray-400">{L("бета", "beta", "beta")}</span></span>
              </>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function TextView({
  check,
  activeMatch,
  onMatchClick,
}: {
  check: CheckDetail;
  activeMatch: number | null;
  onMatchClick: (idx: number) => void;
}) {
  const { L } = useT();
  const text = check.full_text ?? "";
  const aiSpans = check.ai_highlight_allowed !== false ? (check.ai_spans ?? []) : [];
  const hasAi = aiSpans.length > 0;
  const hasMatches = check.matches.length > 0;
  const [tab, setTab] = useState<"ai" | "matches">(hasAi ? "ai" : "matches");
  if (!text || (!hasAi && !hasMatches)) return null;
  const cur = tab === "ai" && hasAi ? "ai" : hasMatches ? "matches" : "ai";
  const tabBtn = (key: "ai" | "matches", label: string) => (
    <button
      type="button"
      onClick={() => setTab(key)}
      className={`px-3 h-8 rounded-lg text-sm transition-colors ${cur === key ? "bg-gray-900 text-white" : "bg-gray-100 text-gray-700 hover:bg-gray-200"}`}
    >
      {label}
    </button>
  );
  return (
    <div className="border rounded-xl">
      <div className="px-5 py-3 border-b flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium">{L("Текст работы", "Ish matni", "Paper text")}</p>
        <div className="flex gap-1.5">
          {hasAi && tabBtn("ai", L("Подсветка ИИ", "SI belgilari", "AI highlight"))}
          {hasMatches && tabBtn("matches", L("Совпадения", "Mosliklar", "Matches"))}
        </div>
      </div>
      <div className="px-5 py-4">
        {cur === "ai" ? (
          <>
            <p className="inline-flex items-center gap-1.5 mb-3 text-xs text-gray-500">
              <span className="w-3 h-3 rounded-[3px] bg-[#D6E4FF]" />
              {L("Похоже на ИИ", "SI ga oʻxshaydi", "Looks like AI")}
            </p>
            <div className="max-h-[560px] overflow-y-auto rounded-[12px] bg-gray-50 p-4">
              <AiHighlightedText text={text} spans={aiSpans} />
            </div>
          </>
        ) : (
          <div className="max-h-[560px] overflow-y-auto rounded-[12px] bg-gray-50 p-4">
            <HighlightedText text={text} matches={check.matches} activeIdx={activeMatch} onMatchClick={onMatchClick} />
          </div>
        )}
      </div>
    </div>
  );
}

export default function CheckDetailPage() {
  const { t, date, dateTime, pctHeadline } = useT();
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [check, setCheck] = useState<CheckDetail | null>(null);
  const [error, setError] = useState("");
  const [activeMatch, setActiveMatch] = useState<number | null>(null);
  const [showDispute, setShowDispute] = useState(false);
  const [disputeText, setDisputeText] = useState("");
  const [disputeSent, setDisputeSent] = useState(false);
  const [excludedSources, setExcludedSources] = useState<string[]>([]);
  const [recalcSim, setRecalcSim] = useState<number | null>(null);
  const matchRefs = useRef<(HTMLDivElement | null)[]>([]);

  useEffect(() => {
    if (!id) return;
    apiFetch<CheckDetail>(`/api/v1/checks/${id}`)
      .then((c) => {
        setCheck(c);
        setExcludedSources(c.excluded_sources ?? []);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : t("Ошибка загрузки"))
      );
  }, [id]);

  useEffect(() => {
    if (!id || !check || (check.status !== "pending" && check.status !== "processing")) return;
    const timer = setTimeout(() => {
      apiFetch<CheckDetail>(`/api/v1/checks/${id}`).then(setCheck).catch(() => {});
    }, 2500);
    return () => clearTimeout(timer);
  }, [id, check]);

  function handleMatchClick(idx: number) {
    setActiveMatch(idx === activeMatch ? null : idx);
    matchRefs.current[idx]?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function downloadReport(kind: "plagiarism" | "ai" | "flagged") {
    if (!check) return;
    try {
      await downloadPdfReport(check.id, kind);
    } catch (err) {
      alert(err instanceof Error ? err.message : t("Ошибка"));
    }
  }

  async function downloadFile() {
    if (!check) return;
    try {
      await downloadOriginalFile(check.id, check.filename);
    } catch (err) {
      alert(err instanceof Error ? err.message : t("Не удалось скачать файл"));
    }
  }

  if (error) {
    return (
      <div className="p-8">
        <button
          onClick={() => router.push("/checks")}
          className="text-sm text-gray-500 hover:text-gray-800 mb-6 inline-block"
        >
          ← {t("Назад")}
        </button>
        <div className="bg-red-50 text-red-700 px-4 py-3 rounded-xl text-sm">
          {error}
        </div>
      </div>
    );
  }

  if (!check) {
    return (
      <div className="p-8">
        <p className="text-gray-400 text-sm">{t("Загрузка...")}</p>
      </div>
    );
  }

  const simPct = check.similarity_percent ?? 0;
  const hasHighlight = check.full_text && check.matches.length > 0;

  const aiPct = check.status === "done" ? check.ai_percent : null;

  return (
    <>
      <PageHeader
        title={
          <span className="flex items-center gap-2 min-w-0 text-sm tracking-normal">
            <button
              onClick={() => router.push("/checks")}
              className="font-normal text-gray-500 hover:text-gray-900 transition-colors shrink-0"
            >
              {t("История проверок")}
            </button>
            <span className="text-gray-300">/</span>
            <span className="truncate">{check.work_title || check.filename}</span>
          </span>
        }
      >
        <button onClick={downloadFile} className="btn btn-secondary">
          <Icon name="download" className="text-gray-500" />
          {t("Скачать файл")}
        </button>
      </PageHeader>
    <div className="p-4 md:p-8 max-w-4xl mx-auto space-y-6">
      {(check.report_version ?? 1) > 1 && check.report_updated_at && (
        <div className="rounded-lg bg-blue-50 px-4 py-3 text-sm text-blue-900">
          <p className="font-medium">
            {t("Отчёт обновлён {date}: добавлены результаты веб-поиска", {
              date: date(check.report_updated_at, { day: "2-digit", month: "2-digit", year: "numeric" }),
            })}
          </p>
          <p className="mt-0.5 text-blue-700">
            {t("Версия отчёта: v{v}", { v: check.report_version ?? 1 })}
            {check.report_update_note ? ` · ${check.report_update_note}` : ""}
          </p>
        </div>
      )}
      {(check.web_search_status === "deferred" || check.web_search_status === "deferred_processing") ? (
        <div className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <p className="font-medium">{t("Веб-поиск будет добавлен позже")}</p>
          <p className="mt-0.5">
            {t(
              "Дневной лимит Brave исчерпан: отчёт пока выполнен по базе, веб-часть поставлена в очередь на ночь и дополнит этот отчёт автоматически."
            )}
          </p>
        </div>
      ) : check.web_search_status === "unavailable" || check.web_search_status === "quota" ? (
        <div className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-900">
          <p className="font-medium">{t("Поиск в интернете не выполнен")}</p>
          <p className="mt-0.5">
            {check.web_search_note ||
              t(
                "Проверка выполнена только по базе. «Интернет 0%» не означает, что заимствований из сети нет."
              )}
          </p>
        </div>
      ) : check.web_search_note ? (
        <div className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {check.web_search_note}
        </div>
      ) : null}
      <div>
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 className="font-semibold text-2xl tracking-tight">
              {check.work_title || check.filename}
            </h2>
            <div className="flex flex-wrap gap-x-3 gap-y-1 mt-1.5 text-xs text-gray-500">
              {check.student_name && (
                <span>
                  {check.student_name}
                  {check.group_name && ` · ${check.group_name}`}
                </span>
              )}
              {check.language && (
                <span>{LANG_LABELS[check.language] ? t(LANG_LABELS[check.language]) : check.language}</span>
              )}
              {check.word_count != null && <span>{t("{n} сл.", { n: check.word_count })}</span>}
              <span>{formatSize(check.file_size)}</span>
              {check.completed_at && (
                <span>
                  {dateTime(check.completed_at, {
                    day: "2-digit",
                    month: "2-digit",
                    year: "numeric",
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </span>
              )}
              {check.ocr_used && (
                <span className="bg-purple-100 text-purple-700 px-1.5 py-0.5 rounded">
                  OCR
                </span>
              )}
            </div>
          </div>
          <span
            className={`flex-shrink-0 text-xs font-medium px-2.5 py-1 rounded-full ${
              check.status === "done"
                ? "bg-green-100 text-green-700"
                : check.status === "failed"
                ? "bg-red-100 text-red-600"
                : "bg-blue-100 text-blue-700"
            }`}
          >
            {check.status === "done"
              ? t("Готово")
              : check.status === "failed"
              ? t("Ошибка")
              : t("Обработка...")}
          </span>
        </div>

        {check.status === "failed" && check.error_message && (
          <div className="mt-3 bg-red-50 text-red-700 text-sm px-3 py-2 rounded-lg">
            {check.error_message}
          </div>
        )}

        {/* Экспорт — только PDF: антиплагиат / ИИ / обход */}
        {check.status === "done" && (
          <div className="mt-4 pt-4 border-t border-gray-100 flex flex-col sm:flex-row gap-3">
            <div className="flex-1 flex flex-wrap items-center justify-between gap-2 border rounded-xl pl-4 pr-2 py-2">
              <p className="text-sm font-medium">{t("Отчёт антиплагиата")}</p>
              <button
                onClick={() => downloadReport("plagiarism")}
                className="btn btn-secondary"
              >
                <Icon name="download" className="text-gray-500" />
                PDF
              </button>
            </div>
            {check.ai_highlight_allowed !== false && (
              <div className="flex-1 flex flex-wrap items-center justify-between gap-2 border rounded-xl pl-4 pr-2 py-2">
                <p className="text-sm font-medium">{t("Отчёт ИИ-детектора")}</p>
                <button
                  onClick={() => downloadReport("ai")}
                  className="btn btn-secondary"
                >
                  <Icon name="download" className="text-gray-500" />
                  PDF
                </button>
              </div>
            )}
            <div className="flex-1 flex flex-wrap items-center justify-between gap-2 border rounded-xl pl-4 pr-2 py-2">
              <p className="text-sm font-medium">{t("Отчёт по обходу")}</p>
              <button
                onClick={() => downloadReport("flagged")}
                className="btn btn-secondary"
              >
                <Icon name="download" className="text-gray-500" />
                PDF
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Summary cards */}
      {check.status === "done" && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 border rounded-xl divide-y sm:divide-y-0 sm:divide-x tabular">
            <div className="px-5 py-4">
              <p className={`text-2xl font-semibold tracking-tight flex items-center gap-2.5 ${simColor(simPct)}`}>
                <Ring value={simPct} />
                {pctHeadline(simPct)}%
              </p>
              <p className="text-xs text-gray-500 mt-1">{t("Совпадения")}</p>
              {check.similarity_sources_count != null &&
                check.similarity_sources_count > 0 && (
                  <p className="text-xs text-gray-400 mt-0.5">
                    {t("источников: {n}", { n: check.similarity_sources_count })}
                  </p>
                )}
            </div>
            <div className="px-5 py-4">
              {aiPct !== null && aiPct !== undefined ? (
                <>
                  <p className="text-2xl font-semibold tracking-tight text-gray-900 flex items-baseline gap-2">
                    {pctHeadline(aiPct)}%
                    <span className="text-xs font-medium uppercase tracking-wide text-amber-700">{t("бета")}</span>
                  </p>
                  <p className="text-xs text-gray-500 mt-1">{t("Вероятный ИИ-текст")}</p>
                </>
              ) : (
                <>
                  <p className="text-2xl font-semibold tracking-tight text-gray-200">—</p>
                  <p className="text-xs text-gray-500 mt-1">{t("Вероятный ИИ-текст")}</p>
                </>
              )}
            </div>
            <div className="px-5 py-4">
              {check.flags.length > 0 ? (
                <ul className="space-y-1">
                  {check.flags.slice(0, 3).map((f) => (
                    <li key={f.id} className="text-sm text-orange-800 leading-snug">
                      {FLAG_LABELS[f.type] ? t(FLAG_LABELS[f.type]) : f.type}
                      {": "}
                      <span className="text-orange-700">
                        {SEVERITY_LABELS[f.severity]
                          ? t(SEVERITY_LABELS[f.severity])
                          : f.severity}
                      </span>
                    </li>
                  ))}
                  {check.flags.length > 3 && (
                    <li className="text-xs text-gray-400">
                      {t("ещё {n}", { n: check.flags.length - 3 })}
                    </li>
                  )}
                </ul>
              ) : (
                <p className="text-2xl font-semibold tracking-tight text-gray-400">—</p>
              )}
              <p className="text-xs text-gray-500 mt-1">{t("Попытки обхода")}</p>
            </div>
          </div>

          {check.ai_sections && check.ai_sections.length > 0 && <AiSections sections={check.ai_sections} />}

          <TextView check={check} activeMatch={activeMatch} onMatchClick={handleMatchClick} />

          {/* Disclaimer */}
          <p className="text-xs text-gray-600 bg-gray-50 rounded-xl px-4 py-3">
            {check.ai_disclaimer ? `${check.ai_disclaimer}. ` : ""}
            {t("Проценты совпадений — доля отмеченного текста, не доказательство. Перед выводами откройте подсветку и поговорите со студентом.")}
          </p>

          {/* MT flag */}
          {check.mt_flag && (
            <div className="bg-amber-50 rounded-xl px-4 py-3 text-sm text-amber-800 space-y-1">
              <p>
                <span className="font-medium">{t("Вероятно машинный перевод")}</span>
                {" — "}
                {t("фрагментов: {n} ({pct}% текста). Текст мог быть переведён с другого языка.", { n: check.mt_segments.length, pct: check.mt_percent != null ? pctHeadline(check.mt_percent) : "—" })}
              </p>
              <p>
                {t("Текст похож на перегонку через переводчик (любая цепочка языков). Такой приём часто используют, чтобы скрыть ИИ.")}
              </p>
            </div>
          )}

          {/* Stylometry alert — только при ≥3 прошлых работах */}
          {check.stylometry_score !== null &&
            (check.stylometry_prev_count ?? 0) >= 3 &&
            check.stylometry_score < 0.45 && (
            <div className="bg-orange-50 rounded-xl px-4 py-3 text-sm text-orange-800">
              {t(
                "Стиль заметно отличается от {n} предыдущих работ студента (сходство {pct}%). Это не доказательство — сравните сами и поговорите со студентом",
                {
                  n: check.stylometry_prev_count ?? 0,
                  pct: (check.stylometry_score * 100).toFixed(0),
                }
              )}
            </div>
          )}
        </>
      )}

      {/* Excluded sources banner */}
      {excludedSources.length > 0 && (
        <div className="bg-green-50 rounded-xl px-4 py-3 text-sm text-green-800">
          <span className="font-medium">{t("Исключено источников: {n}.", { n: excludedSources.length })}</span>
          {recalcSim !== null && ` ${t("Пересчитанный процент совпадений: {pct}%.", { pct: pctHeadline(recalcSim) })}`}
        </div>
      )}

      {/* ── Web search snapshot ─────────────────────────────────────────── */}
      {check.web_hits && check.web_hits.length > 0 && (
        <div>
          <h2 className="text-base font-semibold mb-2">
            {t("Веб-находки ({n})", { n: check.web_hits.length })}
          </h2>
          <p className="text-xs text-gray-500 mb-3">
            {t("Снимок запросов и URL на момент проверки — для комиссии через год.")}
          </p>
          <div className="space-y-2">
            {check.web_hits.map((h) => (
              <div key={h.id} className="border border-orange-100 rounded-lg p-3 text-sm">
                <div className="flex justify-between gap-2 text-xs text-gray-500">
                  <span className="truncate">{h.source_title || h.url}</span>
                  <span className="shrink-0">{Math.round((h.score || 0) * 100)}%</span>
                </div>
                {h.url && (
                  <a
                    href={h.url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-xs text-blue-600 truncate block mt-0.5"
                  >
                    {h.url}
                  </a>
                )}
                <p className="text-xs text-gray-400 mt-1 truncate">
                  {t("Запрос")}: {h.query_text}
                </p>
                {h.match_excerpt && (
                  <p className="text-sm text-gray-800 mt-1 line-clamp-3">{h.match_excerpt}</p>
                )}
                <p className="text-[11px] text-gray-400 mt-1">
                  {dateTime(h.fetched_at, {
                    day: "2-digit",
                    month: "2-digit",
                    year: "numeric",
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── Matches list ──────────────────────────────────────────────── */}
      {visibleMatches(check).length > 0 && (
        <div>
          <h2 className="text-base font-semibold mb-4">
            {t("Источники совпадений ({n})", { n: visibleMatches(check).length })}
          </h2>
          <div className="space-y-2">
            {check.matches.map((m, i) => {
              if (!isVisibleMatch(check, m)) return null;
              const isActive = activeMatch === i;
              return (
                <div
                  key={m.id}
                  ref={(el) => { matchRefs.current[i] = el; }}
                  onClick={() => setActiveMatch(isActive ? null : i)}
                  className={`border rounded-lg p-3 cursor-pointer transition-colors ${
                    isActive
                      ? m.match_kind === "exact"
                        ? "bg-red-50 border-transparent"
                        : m.match_kind === "cross_lingual"
                        ? "bg-purple-50 border-transparent"
                        : m.match_kind === "web"
                        ? "bg-orange-50 border-transparent"
                        : "bg-yellow-50 border-transparent"
                      : "hover:bg-gray-50 border-gray-100"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-medium text-sm text-gray-900 flex items-center gap-1.5">
                        <span className="text-xs text-gray-400 font-normal shrink-0">
                          {i + 1}
                        </span>
                        <span className="truncate">{m.source_title}</span>
                      </p>
                      {m.source_url && (
                        <p className="text-xs text-gray-400 truncate mt-0.5">
                          {m.source_url}
                        </p>
                      )}
                    </div>
                    <div className="flex-shrink-0 flex gap-1.5 items-center">
                      <span
                        className={`text-xs px-2 py-0.5 rounded-full ${
                          m.match_kind === "exact"
                            ? "bg-red-100 text-red-700"
                            : m.match_kind === "cross_lingual"
                            ? "bg-purple-100 text-purple-700"
                            : m.match_kind === "web"
                            ? "bg-orange-100 text-orange-700"
                            : "bg-yellow-100 text-yellow-700"
                        }`}
                      >
                        {m.match_kind === "exact" ? t("Точное")
                          : m.match_kind === "cross_lingual" ? t("Межъязыковое")
                          : m.match_kind === "web" ? t("Веб")
                          : t("Перефраз")}
                      </span>
                      <span className="text-xs font-medium text-gray-600">
                        {(m.score * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                  <p className={`mt-2 text-xs text-gray-600 rounded px-2 py-1.5 line-clamp-2 ${isActive ? "bg-surface" : "bg-gray-100"}`}>
                    «{m.matched_text}»
                  </p>
                  {!excludedSources.includes(m.source_title) ? (
                    <button
                      onClick={async (e) => {
                        e.stopPropagation();
                        try {
                          const res = await apiFetch<{ similarity_percent: number; excluded_sources: string[] }>(
                            `/api/v1/checks/${check.id}/exclude-source`,
                            {
                              method: "POST",
                              headers: { "Content-Type": "application/json" },
                              body: JSON.stringify({ source_title: m.source_title }),
                            }
                          );
                          setExcludedSources(res.excluded_sources);
                          setRecalcSim(res.similarity_percent);
                        } catch {}
                      }}
                      className="mt-2 text-xs text-gray-400 hover:text-red-600 hover:underline"
                    >
                      {t("Исключить источник")}
                    </button>
                  ) : (
                    <span className="mt-2 text-xs text-green-600">{t("Источник исключён")}</span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {check.status === "done" && (
        <div className="bg-surface border rounded-xl px-4 py-3 text-sm text-gray-700 space-y-1">
          <p>
            {t("Интернет-источники: {pct}%", {
              pct: pctHeadline(check.internet_percent ?? 0),
            })}
          </p>
          <p>
            {(check.repo_percent ?? 0) > 0
              ? t("База работ: {pct}%", { pct: pctHeadline(check.repo_percent ?? 0) })
              : t("База работ: совпадений нет")}
          </p>
        </div>
      )}

      {/* Flags */}
      {check.flags.length > 0 && (
        <div>
          <h2 className="text-base font-semibold mb-4">
            {t("Попытки обхода ({n})", { n: check.flags.length })}
          </h2>
          <div className="space-y-3">
            {check.flags.map((flag) => (
              <div
                key={flag.id}
                className={`rounded-lg p-3 ${
                  SEVERITY_STYLES[flag.severity] ?? "bg-gray-50"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="font-medium text-sm">
                    {FLAG_LABELS[flag.type] ? t(FLAG_LABELS[flag.type]) : flag.type}
                  </p>
                  <span className="text-xs opacity-70 shrink-0">
                    {SEVERITY_LABELS[flag.severity] ? t(SEVERITY_LABELS[flag.severity]) : flag.severity} · {t("{n} шт.", { n: flag.count })}
                  </span>
                </div>
                <div className="mt-1.5">
                  <span className="text-xs font-medium opacity-80">
                    {t("Где найдено")}
                  </span>
                  <FlagDetails type={flag.type} details={flag.details} />
                </div>
                {FLAG_HOW[flag.type] && (
                  <p className="mt-2 text-xs opacity-90">
                    <span className="font-semibold">{t("Почему это важно:")} </span>
                    {t(FLAG_HOW[flag.type])}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
    </>
  );
}

function HomoglyphWord({ word }: { word: string }) {
  return (
    <span>
      {Array.from(word).map((ch, i) => {
        const latin = /[A-Za-z\u00C0-\u024F]/.test(ch);
        return latin ? (
          <mark key={i} className="bg-red-200 text-red-900 rounded-sm px-0.5">
            {ch}
          </mark>
        ) : (
          <span key={i}>{ch}</span>
        );
      })}
    </span>
  );
}

function FlagDetails({
  type,
  details,
}: {
  type: string;
  details: Record<string, unknown>;
}) {
  const { t } = useT();
  if (type === "homoglyph") {
    const n = Number(details.word_count ?? 0);
    const pct = Number(details.word_percent ?? 0);
    const note =
      (typeof details.note === "string" && details.note) ||
      t("Подмена букв: {n} слов ({pct}%) содержат латинские буквы внутри кириллических слов", {
        n,
        pct: Number.isInteger(pct) ? pct : pct.toFixed(1),
      });
    const examples = (details.examples as Array<{ word: string; position?: number }> | undefined) ?? [];
    return (
      <div className="mt-1 text-xs space-y-1.5">
        <p>{note}.</p>
        {examples.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {examples.slice(0, 5).map((ex, i) => (
              <code
                key={i}
                title={ex.position != null ? t("позиция {n}", { n: ex.position }) : undefined}
                className="bg-surface bg-opacity-60 px-1.5 py-0.5 rounded"
              >
                <HomoglyphWord word={ex.word} />
              </code>
            ))}
          </div>
        )}
      </div>
    );
  }
  if (type === "invisible_char" && details.by_type) {
    const byType = details.by_type as Record<string, number>;
    return (
      <div className="mt-2 text-xs opacity-90 space-y-0.5">
        {Object.entries(byType).map(([name, count]) => (
          <p key={name}>
            {name}: {count}×
          </p>
        ))}
      </div>
    );
  }
  if (type === "hidden_text" && details.examples) {
    const examples = details.examples as string[];
    return (
      <div className="mt-2 text-xs opacity-90">
        {examples.slice(0, 2).map((ex, i) => (
          <p key={i} className="truncate">
            {ex}
          </p>
        ))}
      </div>
    );
  }
  if (type === "quote_abuse" && details.quoted_percent) {
    return (
      <p className="mt-2 text-xs opacity-90">
        {t("В кавычках: {pct}% текста (порог 25%)", { pct: details.quoted_percent as number })}
      </p>
    );
  }
  if (type === "spaced_text" && details.examples) {
    const examples = details.examples as string[];
    return (
      <div className="mt-2 text-xs opacity-90">
        {examples.slice(0, 3).map((ex, i) => (
          <p key={i}>«{ex}»</p>
        ))}
      </div>
    );
  }
  return null;
}
