"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n";
import {
  DEFAULT_CONFIG,
  demoQuota,
  formatSum,
  getPublicConfig,
  langLabel,
  runDemo,
  savePendingDeep,
  type DemoResult,
  type PublicConfig,
} from "@/lib/public";
import { Icon } from "../(app)/ui";

const ACCEPT = ".docx,.pdf,.txt";

function countWords(s: string) {
  const m = s.trim().match(/\S+/g);
  return m ? m.length : 0;
}

export function Captcha({ config, onToken }: { config: PublicConfig["captcha"]; onToken: (t: string) => void }) {
  const box = useRef<HTMLDivElement>(null);

  // Без Turnstile (тест) проверку не показываем: токен выдаём сразу
  useEffect(() => {
    if (config.provider !== "turnstile") onToken("mock-ok");
  }, [config.provider, onToken]);

  useEffect(() => {
    if (config.provider !== "turnstile" || !config.site_key || !box.current) return;
    const el = box.current;
    const render = () => {
      const ts = (window as unknown as { turnstile?: { render: (el: HTMLElement, o: object) => void } }).turnstile;
      ts?.render(el, { sitekey: config.site_key, callback: (t: string) => onToken(t) });
    };
    if ((window as unknown as { turnstile?: unknown }).turnstile) render();
    else {
      const s = document.createElement("script");
      s.src = "https://challenges.cloudflare.com/turnstile/v0/api.js";
      s.async = true;
      s.onload = render;
      document.head.appendChild(s);
    }
  }, [config, onToken]);

  if (config.provider === "turnstile") return <div ref={box} />;
  return null;
}

function tone(p: number) {
  if (p >= 50) return { color: "#dc2626", text: "text-red-700" };
  if (p >= 20) return { color: "#d08700", text: "text-amber-700" };
  return { color: "#17935a", text: "text-green-700" };
}

/** Подсветка фрагментов, похожих на ИИ (как в PDF-отчёте, цвет AI_HL). */
export function AiHighlightedText({ text, spans }: { text: string; spans: [number, number][] }) {
  const ranges = spans
    .map(([s, e]) => [Math.max(0, s), Math.min(text.length, e)] as const)
    .filter(([s, e]) => e > s)
    .sort((a, b) => a[0] - b[0]);
  const parts: { t: string; ai: boolean }[] = [];
  let pos = 0;
  for (const [s, e] of ranges) {
    if (s < pos) continue;
    if (s > pos) parts.push({ t: text.slice(pos, s), ai: false });
    parts.push({ t: text.slice(s, e), ai: true });
    pos = e;
  }
  if (pos < text.length) parts.push({ t: text.slice(pos), ai: false });
  if (!parts.length) parts.push({ t: text, ai: false });

  return (
    <div className="text-sm leading-7 text-gray-800 whitespace-pre-wrap">
      {parts.map((p, i) =>
        p.ai ? (
          <mark
            key={i}
            className="bg-[#D6E4FF] text-gray-900 rounded-[3px] px-0.5"
            title="Похоже на ИИ"
          >
            {p.t}
          </mark>
        ) : (
          <span key={i}>{p.t}</span>
        ),
      )}
    </div>
  );
}

function Gauge({ value }: { value: number }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const { color } = tone(value);
  return (
    <svg width={132} height={132} viewBox="0 0 132 132" aria-hidden className="-rotate-90 shrink-0">
      <circle cx={66} cy={66} r={r} fill="none" stroke="#e6e6e9" strokeWidth={12} />
      <circle
        cx={66}
        cy={66}
        r={r}
        fill="none"
        stroke={color}
        strokeWidth={12}
        strokeLinecap="round"
        strokeDasharray={`${(Math.min(100, value) / 100) * c} ${c}`}
      />
    </svg>
  );
}

/** Результат ИИ-проверки: процент, вердикт и текст с подсветкой — общий для демо и кабинета. */
export function AiResultBody({
  result,
  preview,
  buyLabel,
  onBuy,
}: {
  result: DemoResult;
  /** Текст автора для размытого превью (без подсветки — её видят только купившие). */
  preview?: string;
  buyLabel?: string;
  onBuy?: () => void;
}) {
  const { L, num } = useT();
  const t = tone(result.ai_percent);
  const verdict =
    result.ai_percent >= 50
      ? L("Много признаков ИИ-генерации", "SI belgilari koʻp", "Strong signs of AI generation")
      : result.ai_percent >= 20
        ? L("Есть признаки ИИ-генерации", "SI belgilari bor", "Some signs of AI generation")
        : L("Признаков ИИ-генерации мало", "SI belgilari kam", "Few signs of AI generation");
  return (
    <>
          <div className="p-5 md:p-6 flex flex-col sm:flex-row sm:items-center gap-5">
            <div className="relative w-[132px] h-[132px] shrink-0">
              <Gauge value={result.ai_percent} />
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <span className={`text-[34px] leading-none font-semibold tracking-tight tabular ${t.text}`}>
                  {Math.round(result.ai_percent)}%
                </span>
                <span className="text-xs text-gray-500 mt-1">{L("ИИ", "SI", "AI")}</span>
              </div>
            </div>
            <div className="space-y-1.5">
              <p className="text-xl font-semibold">{verdict}</p>
              <p className="text-sm text-gray-600">
                {L("Язык текста", "Matn tili", "Language")}: {langLabel(result.language, L)} ·{" "}
                {L("проверено слов", "tekshirilgan soʻzlar", "words checked")}: {num(result.analyzed_words)}
                {result.truncated && (
                  <> {L(`из ${num(result.total_words)}`, `${num(result.total_words)} tadan`, `of ${num(result.total_words)}`)}</>
                )}
              </p>
              <p className="text-xs text-gray-500 max-w-md">
                {L(
                  "Это вероятностная оценка, а не доказательство. Решение о работе принимает человек.",
                  "Bu ehtimoliy baho, isbot emas. Ish boʻyicha qarorni inson qabul qiladi.",
                  "This is a probability estimate, not proof. A person makes the final call.",
                )}
              </p>
            </div>
          </div>

          {result.text ? (
            <div className="border-t border-gray-100 px-5 md:px-6 py-5">
              <div className="flex flex-wrap items-center gap-3 mb-3 text-xs text-gray-500">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-[3px] bg-[#D6E4FF] border border-[#b6c8f0]" />
                  {L("Похоже на ИИ", "SI ga o‘xshaydi", "Looks like AI")}
                </span>
                <span>
                  {L("Остальной текст без подсветки", "Qolgan matn belgilarsiz", "Unmarked text has no highlight")}
                </span>
              </div>
              <div className="max-h-[420px] overflow-y-auto rounded-[12px] bg-gray-50 p-4">
                <AiHighlightedText text={result.text} spans={result.ai_spans ?? []} />
              </div>
            </div>
          ) : onBuy ? (
            <div className="border-t border-gray-100 px-5 md:px-6 py-5">
              <div className="relative rounded-[12px] bg-gray-50 overflow-hidden">
                <div aria-hidden className="p-4 max-h-[220px] overflow-hidden select-none blur-[6px] pointer-events-none text-sm leading-7 text-gray-800">
                  {preview?.trim() ? (
                    preview.slice(0, 900)
                  ) : (
                    <div className="space-y-2.5">
                      {[96, 88, 100, 72, 94, 60, 90, 80].map((w, i) => (
                        <div key={i} className="h-3 rounded bg-gray-300" style={{ width: `${w}%` }} />
                      ))}
                    </div>
                  )}
                </div>
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-white/40 px-4 text-center">
                  <Icon name="lock" className="!w-6 !h-6 text-blue-600" />
                  <p className="text-sm font-medium text-gray-800 max-w-xs">
                    {L(
                      "Где именно в тексте ИИ — доступно в полном отчёте",
                      "Matnning qayerida SI borligi — toʻliq hisobotda",
                      "See exactly where the AI is in the full report",
                    )}
                  </p>
                  <button type="button" onClick={onBuy} className="btn btn-primary h-9 px-4">
                    {buyLabel}
                  </button>
                </div>
              </div>
            </div>
          ) : null}
    </>
  );
}

export function DetectorTool({ mode }: { mode: "ai" | "antiplagiat" }) {
  const { L, num, locale } = useT();
  const [tab, setTab] = useState<"ai" | "antiplagiat">(mode);
  const router = useRouter();
  const [config, setConfig] = useState<PublicConfig>(DEFAULT_CONFIG);
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [captcha, setCaptcha] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<DemoResult | null>(null);
  const [remaining, setRemaining] = useState<number | null>(null);
  const [drag, setDrag] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    getPublicConfig().then(setConfig);
    demoQuota().then((q) => q && setRemaining(q.remaining));
  }, []);

  const words = countWords(text);
  const max = config.demo.max_words;
  const single = config.packages?.find((p) => p.code === "single")?.price ?? 5000;
  const limitReached = remaining === 0;
  const ready = file ? true : words >= 40;
  const canRun = !busy && !limitReached && !!captcha && ready;

  // Проверка на робота — только когда есть что проверять; спрятали — токен сбрасываем
  useEffect(() => {
    if (!ready) setCaptcha("");
  }, [ready]);

  function errorText(e: unknown) {
    const code = e instanceof ApiError ? e.message : "";
    switch (code) {
      case "demo_limit":
        return L(
          "Бесплатные проверки на сегодня закончились. Завтра будет ещё 3 — или получите полный отчёт.",
          "Bugungi bepul tekshiruvlar tugadi. Ertaga yana 3 ta boʻladi — yoki toʻliq hisobot oling.",
          "You’ve used today’s free checks. You get 3 more tomorrow, or you can order a full report.",
        );
      case "captcha_failed":
        return L("Подтвердите, что вы не робот.", "Robot emasligingizni tasdiqlang.", "Please confirm you’re not a robot.");
      case "too_short":
        return L("Нужно хотя бы 40 слов.", "Kamida 40 ta soʻz kerak.", "Please enter at least 40 words.");
      case "unsupported_file":
        return L("Поддерживаются DOCX, PDF и TXT.", "DOCX, PDF va TXT qoʻllab-quvvatlanadi.", "Only DOCX, PDF and TXT files are supported.");
      case "parse_failed":
      case "empty_file":
        return L("Не удалось прочитать файл.", "Faylni oʻqib boʻlmadi.", "We couldn’t read this file.");
      case "file_too_large":
        return L("Файл больше 20 МБ.", "Fayl 20 MB dan katta.", "The file is larger than 20 MB.");
      default:
        return L("Не удалось выполнить проверку. Попробуйте ещё раз.", "Tekshiruvni bajarib boʻlmadi. Qayta urining.", "The check didn’t go through. Please try again.");
    }
  }

  async function submit() {
    setError("");
    setBusy(true);
    try {
      const r = await runDemo({ text, file, captcha, page: tab === "ai" ? "landing" : "antiplagiat" });
      setResult(r);
      setRemaining(r.remaining);
    } catch (e) {
      setError(errorText(e));
      if (e instanceof ApiError && e.message === "demo_limit") setRemaining(0);
    } finally {
      setBusy(false);
    }
  }

  async function getDeep() {
    await savePendingDeep(text, file);
    router.push("/deep?go=1");
  }

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    setFile(f);
    setResult(null);
    setError("");
  }

  const plag = tab === "antiplagiat";
  const fullLabel = L(
    `Полный отчёт — ${formatSum(single, locale)} сум`,
    `Toʻliq hisobot — ${formatSum(single, locale)} soʻm`,
    `Full report — ${formatSum(single, locale)} UZS`,
  );
  const tabs: [typeof tab, string][] = [
    ["ai", L("ИИ-детектор", "SI detektori", "AI detector")],
    ["antiplagiat", L("Антиплагиат", "Antiplagiat", "Plagiarism")],
  ];

  return (
    <div className="grid gap-4 text-gray-900">
      <div role="tablist" className="mx-auto inline-grid grid-cols-2 p-0.5 rounded-[12px] bg-gray-200 dark:bg-white/10 text-sm font-medium">
        {tabs.map(([k, label]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            onClick={() => {
              setTab(k);
              setError("");
            }}
            className={`h-9 px-5 rounded-[10px] transition-colors ${
              tab === k ? "bg-surface text-gray-900 dark:bg-white/20 dark:text-white" : "text-gray-600 hover:text-gray-900 dark:text-white/70 dark:hover:text-white"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div
        className={`bg-surface rounded-[20px] shadow-[0_4px_32px_rgba(24,24,27,0.06)] transition-shadow ${drag ? "ring-2 ring-blue-300" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          pickFile(e.dataTransfer.files?.[0]);
        }}
      >
        {file ? (
          <div className="min-h-[220px] p-5 flex flex-col items-center justify-center gap-3 text-center">
            <Icon name="doc" className="!w-8 !h-8 text-blue-600" />
            <div>
              <p className="text-base font-medium break-all">{file.name}</p>
              <p className="text-xs text-gray-500">
                {num(Math.ceil(file.size / 1024))} KB ·{" "}
                {plag
                  ? L("проверим целиком", "toʻliq tekshiramiz", "we’ll check the whole file")
                  : L(`проверим первые ${max} слов`, `birinchi ${max} ta soʻz tekshiriladi`, `we’ll check the first ${max} words`)}
              </p>
            </div>
            <button type="button" className="link" onClick={() => setFile(null)}>
              {L("Убрать файл", "Faylni olib tashlash", "Remove file")}
            </button>
          </div>
        ) : (
          <textarea
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setResult(null);
            }}
            aria-label={L("Текст для проверки", "Tekshiriladigan matn", "Text to check")}
            placeholder={L(
              "Вставьте текст или перетащите файл — DOCX, PDF, TXT",
              "Matnni joylashtiring yoki faylni shu yerga tashlang — DOCX, PDF, TXT",
              "Paste your text or drop a file here: DOCX, PDF, TXT",
            )}
            className="w-full min-h-[220px] md:min-h-[260px] md:h-[calc(100svh-var(--hero-chrome,470px))] p-5 bg-transparent resize-y rounded-t-[20px] text-base leading-7 focus:outline-none"
          />
        )}
        <div className="flex flex-wrap items-center gap-2 px-4 py-3 bg-gray-50 rounded-b-[20px]">
          <input
            ref={fileInput}
            type="file"
            accept={ACCEPT}
            className="hidden"
            onChange={(e) => {
              pickFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            onClick={() => fileInput.current?.click()}
            aria-label={L("Загрузить файл DOCX, PDF или TXT", "DOCX, PDF yoki TXT fayl yuklash", "Upload a DOCX, PDF or TXT file")}
            title={L("Загрузить файл · DOCX, PDF, TXT", "Fayl yuklash · DOCX, PDF, TXT", "Upload file · DOCX, PDF, TXT")}
            className="btn btn-secondary btn-icon shrink-0"
          >
            <Icon name="plus" className="!w-[18px] !h-[18px]" />
          </button>
          {!file && (
            <span className={`text-xs tabular ${!plag && words > max ? "text-amber-700" : "text-gray-500"}`}>
              {plag
                ? words === 0
                  ? L("Любой объём — до 25 000 слов", "Istalgan hajm — 25 000 soʻzgacha", "Any length, up to 25,000 words")
                  : `${num(words)} ${L("слов", "soʻz", "words")}`
                : words === 0
                  ? L(`Макс. ${num(max)} слов`, `Maks. ${num(max)} soʻz`, `Max ${num(max)} words`)
                  : `${num(words)} / ${num(max)} ${L("слов", "soʻz", "words")}`}
            </span>
          )}
          <div className="flex-1" />
          {!plag && remaining !== null && remaining > 0 && remaining < config.demo.daily_limit && (
            <span className="text-xs text-gray-500 tabular">
              {L(
                `Осталось ${remaining} из ${config.demo.daily_limit} сегодня`,
                `Bugun ${config.demo.daily_limit} tadan ${remaining} ta qoldi`,
                `${remaining} of ${config.demo.daily_limit} left today`,
              )}
            </span>
          )}
          {plag ? (
            <button type="button" className="btn btn-primary h-9 px-4" disabled={!ready} onClick={getDeep}>
              {fullLabel}
            </button>
          ) : (
            <>
              {ready && <Captcha config={config.captcha} onToken={setCaptcha} />}
              <button type="button" className="btn btn-primary h-9 px-4" disabled={!canRun} onClick={submit}>
                {busy ? L("Проверяем…", "Tekshirilmoqda…", "Checking…") : L("Проверить на ИИ", "SI ga tekshirish", "Check for AI")}
              </button>
            </>
          )}
        </div>
      </div>


      {!plag && limitReached && !result && (
        <p className="text-sm text-amber-800 bg-amber-50 rounded-[12px] px-3 py-2">
          {errorText(new ApiError(429, "demo_limit"))}
        </p>
      )}

      {!plag && words > max && !file && !result && (
        <p className="text-sm text-amber-800 bg-amber-50 rounded-[12px] px-3 py-2">
          {L(
            `Бесплатно проверим первые ${max} слов. Вся работа целиком — в полном отчёте.`,
            `Birinchi ${max} ta soʻzni bepul tekshiramiz. Butun ish — toʻliq hisobotda.`,
            `We’ll check the first ${max} words for free. The full report covers the whole text.`,
          )}
        </p>
      )}

      {plag && (
        <p className="text-sm text-center text-gray-600 dark:text-white/70 max-w-2xl mx-auto">
          {L(
            "Бесплатного антиплагиата нет: проверка идёт по интернету, научным и узбекским источникам и стоит денег. Вы увидите источники совпадений, ИИ по разделам и PDF с QR. Работа не попадёт в базу сравнения.",
            "Bepul antiplagiat yoʻq: tekshiruv internet, ilmiy va oʻzbek manbalari boʻyicha boradi va pullik. Moslik manbalari, boʻlimlar boʻyicha SI va QR bilan PDF olasiz. Ish solishtirish bazasiga tushmaydi.",
            "There’s no free plagiarism check: it runs against the web, academic and Uzbek sources and costs money. You get match sources, AI by section and a PDF with a QR code. Your paper isn’t added to the comparison database.",
          )}
        </p>
      )}

      {error && (
        <div role="alert" className="text-sm text-red-700 bg-red-50 rounded-[12px] px-3 py-2">
          {error}
        </div>
      )}

      {!plag && result && (
        <div className="bg-surface rounded-[20px] shadow-[0_4px_32px_rgba(24,24,27,0.06)] overflow-hidden" aria-live="polite">
          <AiResultBody
            result={result}
            preview={text}
            buyLabel={L(
              `Купить за ${formatSum(single, locale)} сум`,
              `${formatSum(single, locale)} soʻmga sotib olish`,
              `Buy for ${formatSum(single, locale)} UZS`,
            )}
            onBuy={getDeep}
          />

          <div className="border-t border-gray-100 px-5 md:px-6 py-5 bg-gray-50">
            <div className="flex items-start gap-3">
              <Icon name="lock" className="text-blue-600 mt-0.5" />
              <div className="flex-1">
                <p className="text-base font-semibold">
                  {L("Полный отчёт", "Toʻliq hisobot", "Full report")} — {formatSum(single, locale)} {L("сум", "soʻm", "UZS")}
                </p>
                <p className="mt-1 text-sm text-gray-600">
                  {L(
                    "ИИ-анализ по разделам работы + антиплагиат по интернету, научным и узбекским источникам.",
                    "Ish boʻlimlari boʻyicha SI tahlili + internet, ilmiy va oʻzbek manbalari boʻyicha antiplagiat.",
                    "AI analysis by section plus a plagiarism check against the web, academic and Uzbek sources.",
                  )}
                </p>
                <button type="button" onClick={getDeep} className="btn btn-primary h-9 px-4 mt-4">
                  {L(
                    `Купить за ${formatSum(single, locale)} сум`,
                    `${formatSum(single, locale)} soʻmga sotib olish`,
                    `Buy for ${formatSum(single, locale)} UZS`,
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <p className="text-sm px-1 text-center text-gray-700 dark:text-white/70">
        {L("Вы преподаватель?", "Siz oʻqituvchimisiz?", "Are you a teacher?")}{" "}
        <Link href="/login?next=%2Fteacher" className="link dark:text-white dark:underline dark:underline-offset-4 dark:decoration-white/40 dark:hover:decoration-white">
          {L("Проверки бесплатно", "Tekshiruvlar bepul", "Checks are free")}
        </Link>
      </p>
    </div>
  );
}
