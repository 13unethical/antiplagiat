"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { quickQuota, runQuickAi, type DemoResult, type QuickQuota } from "@/lib/public";
import { Icon } from "./ui";
import { AiResultBody } from "../(public)/tool";

const ACCEPT = ".docx,.pdf,.txt";

function countWords(s: string) {
  const m = s.trim().match(/\S+/g);
  return m ? m.length : 0;
}

export function QuickAiCheck() {
  const { L, num } = useT();
  const [quota, setQuota] = useState<QuickQuota | null>(null);
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<DemoResult | null>(null);
  const [drag, setDrag] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    quickQuota().then(setQuota);
  }, []);

  const max = quota?.max_words ?? 5000;
  const words = countWords(text);
  const ready = file ? true : words >= 40;
  const limitReached = quota?.remaining === 0;

  function errorText(e: unknown) {
    const code = e instanceof ApiError ? e.message : "";
    switch (code) {
      case "quick_limit":
        return L(
          "Быстрые проверки на сегодня закончились. Завтра лимит обновится.",
          "Bugungi tezkor tekshiruvlar tugadi. Ertaga limit yangilanadi.",
          "You’ve used today’s quick checks. The limit resets tomorrow.",
        );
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
      const r = await runQuickAi({ text, file });
      setResult(r);
      setQuota((q) => (q ? { ...q, remaining: r.remaining } : q));
    } catch (e) {
      setError(errorText(e));
      if (e instanceof ApiError && e.message === "quick_limit") setQuota((q) => (q ? { ...q, remaining: 0 } : q));
    } finally {
      setBusy(false);
    }
  }

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    setFile(f);
    setResult(null);
    setError("");
  }

  return (
    <div className="grid gap-4">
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
        <div className="min-h-[200px] p-5 flex flex-col items-center justify-center gap-3 text-center">
          <Icon name="doc" className="!w-8 !h-8 text-blue-600" />
          <div>
            <p className="text-base font-medium break-all">{file.name}</p>
            <p className="text-xs text-gray-500">
              {num(Math.ceil(file.size / 1024))} KB ·{" "}
              {L(`проверим первые ${num(max)} слов`, `birinchi ${num(max)} ta soʻz tekshiriladi`, `we’ll check the first ${num(max)} words`)}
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
          <span className={`text-xs tabular ${words > max ? "text-amber-700" : "text-gray-500"}`}>
            {words === 0
              ? L(`Макс. ${num(max)} слов`, `Maks. ${num(max)} soʻz`, `Max ${num(max)} words`)
              : `${num(words)} / ${num(max)} ${L("слов", "soʻz", "words")}`}
          </span>
        )}
        <div className="flex-1" />
        {quota && (
          <span className="text-xs text-gray-500 tabular">
            {L(
              `Осталось ${num(quota.remaining)} из ${num(quota.limit)} сегодня`,
              `Bugun ${num(quota.limit)} tadan ${num(quota.remaining)} ta qoldi`,
              `${num(quota.remaining)} of ${num(quota.limit)} left today`,
            )}
          </span>
        )}
        <button
          type="button"
          className="btn btn-primary h-9 px-4"
          disabled={busy || limitReached || !ready}
          onClick={submit}
        >
          {busy ? L("Проверяем…", "Tekshirilmoqda…", "Checking…") : L("Проверить на ИИ", "SI ga tekshirish", "Check for AI")}
        </button>
      </div>
    </div>

    {error && (
      <div role="alert" className="text-sm text-red-700 bg-red-50 rounded-[12px] px-3 py-2">
        {error}
      </div>
    )}

    {result && (
      <div className="bg-surface rounded-[20px] shadow-[0_4px_32px_rgba(24,24,27,0.06)] overflow-hidden" aria-live="polite">
        <AiResultBody result={result} />
      </div>
    )}
    </div>
  );
}
