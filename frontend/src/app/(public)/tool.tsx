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
  const { L } = useT();
  const box = useRef<HTMLDivElement>(null);
  const [checked, setChecked] = useState(false);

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

  return (
    <label className="inline-flex items-center gap-2 h-9 px-3 rounded-lg border bg-white text-sm text-gray-700 cursor-pointer select-none">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => {
          setChecked(e.target.checked);
          onToken(e.target.checked ? "mock-ok" : "");
        }}
      />
      {L("Я не робот", "Men robot emasman", "I’m not a robot")}
      <span className="text-xs text-gray-400">{L("тест", "test", "test")}</span>
    </label>
  );
}

function tone(p: number) {
  if (p >= 50) return { color: "#dc2626", text: "text-red-700" };
  if (p >= 20) return { color: "#d08700", text: "text-amber-700" };
  return { color: "#17935a", text: "text-green-700" };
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

export function DetectorTool({ mode }: { mode: "ai" | "antiplagiat" }) {
  const { L, num, locale } = useT();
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
  const single = config.packages?.find((p) => p.code === "single")?.price ?? 20000;
  const limitReached = remaining === 0;
  const canRun = !busy && !limitReached && !!captcha && (file ? true : words >= 40);

  function errorText(e: unknown) {
    const code = e instanceof ApiError ? e.message : "";
    switch (code) {
      case "demo_limit":
        return L(
          "Бесплатные проверки на сегодня закончились. Завтра будет ещё 3 — или получите глубокий отчёт.",
          "Bugungi bepul tekshiruvlar tugadi. Ertaga yana 3 ta boʻladi — yoki chuqur hisobot oling.",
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
      const r = await runDemo({ text, file, captcha, page: mode === "ai" ? "landing" : "antiplagiat" });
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
    router.push("/deep");
  }

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    setFile(f);
    setResult(null);
    setError("");
  }

  const t = result ? tone(result.ai_percent) : null;
  const verdict = result
    ? result.ai_percent >= 50
      ? L("Много признаков ИИ-генерации", "SI belgilari koʻp", "Strong signs of AI generation")
      : result.ai_percent >= 20
        ? L("Есть признаки ИИ-генерации", "SI belgilari bor", "Some signs of AI generation")
        : L("Признаков ИИ-генерации мало", "SI belgilari kam", "Few signs of AI generation")
    : "";

  return (
    <div className="grid gap-4">
      <div
        className={`bg-white border rounded-2xl shadow-sm transition-colors ${drag ? "border-blue-400 ring-4 ring-blue-100" : ""}`}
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
                {L(
                  `проверим первые ${max} слов`,
                  `birinchi ${max} ta soʻz tekshiriladi`,
                  `we’ll check the first ${max} words`,
                )}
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
            placeholder={
              mode === "ai"
                ? L(
                    "Вставьте текст работы — от 40 слов. Язык определим сами: узбекский, русский или английский.",
                    "Ish matnini joylashtiring — kamida 40 soʻz. Tilni oʻzimiz aniqlaymiz: oʻzbek, rus yoki ingliz.",
                    "Paste your text, at least 40 words. We detect the language ourselves: Uzbek, Russian or English.",
                  )
                : L(
                    "Вставьте текст работы — бесплатно покажем долю ИИ, а полный отчёт с антиплагиатом можно получить за 20 000 сум.",
                    "Ish matnini joylashtiring — SI ulushini bepul koʻrsatamiz, antiplagiatli toʻliq hisobot 20 000 soʻm.",
                    "Paste your text. The AI share is free; the full report with the plagiarism check costs 20,000 UZS.",
                  )
            }
            className="w-full min-h-[220px] md:min-h-[260px] p-5 bg-transparent resize-y rounded-t-2xl text-base leading-7 focus:outline-none"
          />
        )}
        <div className="flex flex-wrap items-center gap-2 px-4 py-3 border-t bg-gray-50 rounded-b-2xl">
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
          <button type="button" className="btn btn-secondary" onClick={() => fileInput.current?.click()}>
            <Icon name="upload" className="!w-4 !h-4" />
            {L("Загрузить файл", "Fayl yuklash", "Upload file")}
          </button>
          <span className="text-xs text-gray-500">DOCX · PDF · TXT</span>
          {!file && (
            <span className={`text-xs tabular ${words > max ? "text-amber-700" : "text-gray-500"}`}>
              {num(words)} / {num(max)} {L("слов", "soʻz", "words")}
            </span>
          )}
          <div className="flex-1" />
          <Captcha config={config.captcha} onToken={setCaptcha} />
          <button type="button" className="btn btn-primary h-9 px-4" disabled={!canRun} onClick={submit}>
            {busy ? L("Проверяем…", "Tekshirilmoqda…", "Checking…") : L("Проверить на ИИ", "SI ga tekshirish", "Check for AI")}
          </button>
        </div>
      </div>

      <p className="text-xs text-gray-500 px-1">
        {L(
          `Бесплатно, без регистрации: общий % ИИ, до ${max} слов, ${config.demo.daily_limit} проверки в день.`,
          `Bepul, roʻyxatdan oʻtmasdan: umumiy SI %, ${max} tagacha soʻz, kuniga ${config.demo.daily_limit} ta tekshiruv.`,
          `Free, no sign-up: overall AI %, up to ${max} words, ${config.demo.daily_limit} checks a day.`,
        )}
        {remaining !== null && (
          <> {L(`Осталось сегодня: ${remaining}.`, `Bugun qoldi: ${remaining}.`, `Left today: ${remaining}.`)}</>
        )}{" "}
        {L("Текст не сохраняется.", "Matn saqlanmaydi.", "We don’t store your text.")}
      </p>

      {words > max && !file && !result && (
        <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
          {L(
            `Бесплатно проверим первые ${max} слов. Вся работа целиком — в глубоком отчёте.`,
            `Birinchi ${max} ta soʻzni bepul tekshiramiz. Butun ish — chuqur hisobotda.`,
            `We’ll check the first ${max} words for free. The full report covers the whole text.`,
          )}
        </p>
      )}

      {error && (
        <div role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
          {error}
        </div>
      )}

      {result && t && (
        <div className="bg-white border rounded-2xl overflow-hidden" aria-live="polite">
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

          <div className="relative border-t bg-gray-50">
            <div aria-hidden className="p-5 md:p-6 grid gap-3 blur-[3px] select-none pointer-events-none opacity-70">
              {[
                [L("Введение", "Kirish", "Introduction"), 64],
                [L("Глава 1", "1-bob", "Chapter 1"), 22],
                [L("Глава 2", "2-bob", "Chapter 2"), 41],
                [L("Заключение", "Xulosa", "Conclusion"), 78],
              ].map(([label, v]) => (
                <div key={String(label)} className="grid grid-cols-[110px_1fr_48px] items-center gap-3 text-sm">
                  <span>{label}</span>
                  <span className="h-2 rounded-full bg-gray-200 overflow-hidden">
                    <span className="block h-full bg-blue-500" style={{ width: `${v}%` }} />
                  </span>
                  <span className="text-right tabular">{v}%</span>
                </div>
              ))}
            </div>
            <div className="absolute inset-0 flex items-center justify-center p-4">
              <div className="bg-white border rounded-2xl shadow-sm p-5 max-w-lg w-full">
                <div className="flex items-start gap-3">
                  <Icon name="lock" className="text-blue-600 mt-0.5" />
                  <div className="flex-1">
                    <p className="text-base font-semibold">
                      {L("Глубокий отчёт", "Chuqur hisobot", "Full report")} — {formatSum(single, locale)} {L("сум", "soʻm", "UZS")}
                    </p>
                    <p className="mt-1 text-sm text-gray-600">
                      {L(
                        "ИИ-анализ по разделам работы + антиплагиат по интернету, научным и узбекским источникам.",
                        "Ish boʻlimlari boʻyicha SI tahlili + internet, ilmiy va oʻzbek manbalari boʻyicha antiplagiat.",
                        "AI analysis by section plus a plagiarism check against the web, academic and Uzbek sources.",
                      )}
                    </p>
                    <button type="button" onClick={getDeep} className="btn btn-primary h-9 px-4 mt-4">
                      {L("Получить", "Olish", "Get it")}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      <p className="text-sm text-gray-700 px-1">
        {L("Вы преподаватель?", "Siz oʻqituvchimisiz?", "Are you a teacher?")}{" "}
        <Link href="/register?type=teacher" className="link">
          {L("Проверки бесплатно", "Tekshiruvlar bepul", "Checks are free")}
        </Link>
        <span className="text-gray-500">
          {" "}
          ·{" "}
          {L(
            `${config.limits?.teacher_free_weekly ?? 10} полных проверок в неделю после подтверждения.`,
            `Tasdiqlangandan keyin haftasiga ${config.limits?.teacher_free_weekly ?? 10} ta toʻliq tekshiruv.`,
            `${config.limits?.teacher_free_weekly ?? 10} full checks a week once you’re verified.`,
          )}
        </span>
      </p>
    </div>
  );
}
