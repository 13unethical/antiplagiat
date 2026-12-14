"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch, ApiError } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { getUser } from "@/lib/auth";
import { getSummary, parseInsufficient, ruChecks, type BillingSummary } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { quickQuota, runQuickAi, type DemoResult, type QuickQuota } from "@/lib/public";
import { Icon, PageHeader } from "../ui";
import { AiResultBody } from "../../(public)/tool";

const ACCEPT = ".docx,.pdf,.txt";
const MIN_FULL_CHARS = 50;

function countWords(s: string) {
  const m = s.trim().match(/\S+/g);
  return m ? m.length : 0;
}

export default function CheckPage() {
  const { L, num } = useT();
  const router = useRouter();
  const user = getUser();
  const isOrg = !!user?.org_id;
  const canBatch = user?.role === "teacher" || isOrg;

  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [drag, setDrag] = useState(false);
  const [quota, setQuota] = useState<QuickQuota | null>(null);
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [busy, setBusy] = useState<"" | "quick" | "full">("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<DemoResult | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    quickQuota().then(setQuota);
    if (!isOrg) getSummary().then(setSummary).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const max = quota?.max_words ?? 1000;
  const words = countWords(text);
  const ready = file ? true : words >= 40;
  const limitReached = quota?.remaining === 0;

  const weekLeft = summary?.teacher ? Math.max(0, summary.teacher.week_limit - summary.teacher.week_used) : 0;
  const balance = summary?.balance ?? 0;
  const freeWeekly = !isOrg && !!summary?.teacher && weekLeft > 0;
  // Полный отчёт доступен, если: организация, бесплатная неделя преподавателя или есть купленные проверки
  const loading = !isOrg && !summary && !DEMO;
  const fullAvailable = isOrg || freeWeekly || balance > 0 || DEMO || loading;

  function errorText(e: unknown) {
    const code = e instanceof ApiError ? e.message : "";
    switch (code) {
      case "quick_limit":
        return L("Быстрые проверки на сегодня закончились. Завтра лимит обновится.", "Bugungi tezkor tekshiruvlar tugadi. Ertaga limit yangilanadi.", "You’ve used today’s quick checks. The limit resets tomorrow.");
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

  async function quick() {
    setError("");
    setBusy("quick");
    try {
      const r = await runQuickAi({ text, file });
      setResult(r);
      setQuota((q) => (q ? { ...q, remaining: r.remaining } : q));
    } catch (e) {
      setError(errorText(e));
      if (e instanceof ApiError && e.message === "quick_limit") setQuota((q) => (q ? { ...q, remaining: 0 } : q));
    } finally {
      setBusy("");
    }
  }

  async function full() {
    if (!fullAvailable) {
      router.push("/account");
      return;
    }
    setError("");
    setBusy("full");
    try {
      const fd = new FormData();
      if (file) fd.append("file", file);
      else fd.append("text_content", text.trim());
      const res = await apiFetch<{ id: string }>("/api/v1/checks", { method: "POST", body: fd });
      router.push(`/checks/${res.id}`);
    } catch (e) {
      const ins = parseInsufficient(e);
      if (ins) {
        setSummary((s) => (s ? { ...s, balance: ins.have } : s));
        setError(L(`Нужно ${ins.need} ${ruChecks(ins.need)}, на балансе ${ins.have}.`, `${ins.need} ta tekshiruv kerak, balansda ${ins.have}.`, `You need ${ins.need} checks and have ${ins.have}.`));
      } else if (e instanceof ApiError && e.message === "teacher_not_verified") {
        setError(L("Бесплатные проверки доступны после подтверждения статуса преподавателя.", "Bepul tekshiruvlar oʻqituvchi maqomi tasdiqlangach ochiladi.", "Free checks open once your teacher status is verified."));
      } else {
        setError(L("Не удалось запустить полный отчёт.", "Toʻliq hisobotni boshlab boʻlmadi.", "Couldn’t start the full report."));
      }
    } finally {
      setBusy("");
    }
  }

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    setFile(f);
    setResult(null);
    setError("");
  }

  const fullLabel = loading
    ? L("Полный отчёт: ИИ + антиплагиат", "Toʻliq hisobot: SI + antiplagiat", "Full report: AI + plagiarism")
    : !fullAvailable
    ? L("Купить проверки", "Tekshiruv sotib olish", "Buy checks")
    : isOrg
      ? L("Полный отчёт: ИИ + антиплагиат", "Toʻliq hisobot: SI + antiplagiat", "Full report: AI + plagiarism")
      : freeWeekly
        ? L(
            `Полный отчёт: ИИ + антиплагиат — бесплатно (осталось ${weekLeft})`,
            `Toʻliq hisobot: SI + antiplagiat — bepul (${weekLeft} ta qoldi)`,
            `Full report: AI + plagiarism — free (${weekLeft} left)`,
          )
        : L(
            `Полный отчёт: ИИ + антиплагиат — 1 проверка (у вас ${num(balance)})`,
            `Toʻliq hisobot: SI + antiplagiat — 1 tekshiruv (sizda ${num(balance)})`,
            `Full report: AI + plagiarism — 1 check (you have ${num(balance)})`,
          );

  const fullReady = file ? true : text.trim().length >= MIN_FULL_CHARS;

  return (
    <>
      <PageHeader title={L("Проверить", "Tekshirish", "Check")} />
      <div className="px-4 md:px-6 py-6 grid gap-4 max-w-4xl">
        <div
          className={`bg-surface rounded-[20px] shadow-[0_4px_32px_rgba(24,24,27,0.06)] border transition-shadow ${drag ? "ring-2 ring-blue-300" : ""}`}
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
            <div className="min-h-[200px] p-5 flex flex-col items-center justify-center gap-3 text-center">
              <Icon name="doc" className="!w-8 !h-8 text-blue-600" />
              <div>
                <p className="text-base font-medium break-all">{file.name}</p>
                <p className="text-xs text-gray-500">{num(Math.ceil(file.size / 1024))} KB</p>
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
              className="w-full min-h-[200px] md:min-h-[240px] p-5 bg-transparent resize-y rounded-t-[20px] text-base leading-7 focus:outline-none"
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
              className="btn btn-secondary btn-icon shrink-0"
            >
              <Icon name="plus" className="!w-[18px] !h-[18px]" />
            </button>
            {!file && (
              <span className="text-xs tabular text-gray-500">
                {words === 0 ? L("Вставьте текст или файл", "Matn yoki fayl qoʻshing", "Add text or a file") : `${num(words)} ${L("слов", "soʻz", "words")}`}
              </span>
            )}
          </div>
        </div>

        <div className="grid sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-3">
          <div className="grid gap-1.5 content-start">
            <button type="button" className="btn btn-secondary min-h-11 h-auto py-2 px-4 justify-center text-center whitespace-normal" disabled={!!busy || limitReached || !ready} onClick={quick}>
              {busy === "quick"
                ? L("Проверяем…", "Tekshirilmoqda…", "Checking…")
                : L("Быстро: % ИИ — бесплатно", "Tez: SI foizi — bepul", "Quick: AI % — free")}
            </button>
            {quota && (
              <p className="text-xs text-gray-500 px-1">
                {L(
                  `До ${num(max)} слов · осталось ${num(quota.remaining)} из ${num(quota.limit)} сегодня`,
                  `${num(max)} soʻzgacha · bugun ${num(quota.limit)} tadan ${num(quota.remaining)} ta qoldi`,
                  `Up to ${num(max)} words · ${num(quota.remaining)} of ${num(quota.limit)} left today`,
                )}
              </p>
            )}
          </div>
          <div className="grid gap-1.5 content-start">
            <button
              type="button"
              className="btn btn-primary min-h-11 h-auto py-2 px-4 justify-center text-center whitespace-normal"
              disabled={!!busy || loading || (fullAvailable && !fullReady)}
              onClick={full}
            >
              {busy === "full" ? L("Запускаем…", "Boshlanmoqda…", "Starting…") : fullLabel}
            </button>
            <p className="text-xs text-gray-500 px-1">
              {L(
                "Антиплагиат по интернету, научным и узбекским источникам + ИИ по разделам.",
                "Internet, ilmiy va oʻzbek manbalari boʻyicha antiplagiat + boʻlimlar boʻyicha SI.",
                "Plagiarism check against the web, academic and Uzbek sources + AI by section.",
              )}
            </p>
          </div>
        </div>

        {canBatch && (
          <p className="text-sm text-gray-600">
            <Link href="/checks/new" className="link">
              {L("Несколько работ, студент и группа →", "Bir nechta ish, talaba va guruh →", "Several papers, student and group →")}
            </Link>
          </p>
        )}

        {error && (
          <div role="alert" className="text-sm text-red-700 bg-red-50 rounded-[12px] px-3 py-2">
            {error}
          </div>
        )}

        {result && (
          <div className="bg-surface rounded-[20px] shadow-[0_4px_32px_rgba(24,24,27,0.06)] border overflow-hidden" aria-live="polite">
            <AiResultBody result={result} />
            {!result.text && (
              <p className="border-t px-5 md:px-6 py-3 text-xs text-gray-500">
                {L(
                  "Подсветку ИИ по предложениям видят подтверждённые преподаватели и организации.",
                  "Gaplar boʻyicha SI belgilarini tasdiqlangan oʻqituvchilar va tashkilotlar koʻradi.",
                  "Sentence-level AI highlighting is available to verified teachers and organisations.",
                )}{" "}
                {user?.role === "user" && (
                  <Link href="/teacher" className="link">{L("Я преподаватель", "Men oʻqituvchiman", "I’m a teacher")}</Link>
                )}
              </p>
            )}
          </div>
        )}
      </div>
    </>
  );
}
