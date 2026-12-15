"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { useT } from "@/lib/i18n";
import { Icon, Notice, Status, type Tone } from "./ui";

interface Batch {
  id: string;
  status: string;
  original_zip_name: string;
  total_files: number;
  processed_files: number;
  skipped_duplicates: number;
  error_count: number;
  error_message: string | null;
  created_at: string;
}

interface BatchError {
  file: string;
  error: string;
}

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const fileSize = (bytes: number, num: (n: number) => string) =>
  bytes >= 1024 * 1024 ? `${num(Math.round(bytes / 1024 / 1024))} MB` : `${num(Math.max(1, Math.round(bytes / 1024)))} KB`;

/** Область выбора одного файла: клик или перетаскивание. */
function FilePicker({
  title,
  hint,
  accept,
  ext,
  file,
  onFile,
}: {
  title: string;
  hint: string;
  accept: string;
  ext: string;
  file: File | null;
  onFile: (f: File | null) => void;
}) {
  const { t, L, num } = useT();
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const f = e.dataTransfer.files[0];
        if (f && f.name.toLowerCase().endsWith(ext)) onFile(f);
      }}
      className={`rounded-[20px] p-5 flex flex-col items-start gap-4 transition-colors ${over ? "bg-blue-100" : "bg-gray-100"}`}
    >
      <input
        ref={ref}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.[0]) onFile(e.target.files[0]);
          e.target.value = "";
        }}
      />
      <div className="flex-1">
        <p className="text-sm font-semibold text-gray-900">{title}</p>
        <p className="mt-1 text-sm text-gray-600">{hint}</p>
      </div>
      {file ? (
        <div className="w-full flex items-center gap-3 rounded-[12px] bg-surface pl-3 pr-1 min-h-11">
          <Icon name="doc" className="text-gray-500" />
          <span className="min-w-0 flex-1 truncate text-sm font-medium">{file.name}</span>
          <span className="shrink-0 text-xs text-gray-500 tabular">{fileSize(file.size, num)}</span>
          <button type="button" onClick={() => onFile(null)} aria-label={t("Убрать")} title={t("Убрать")} className="btn btn-ghost btn-icon">
            <Icon name="close" />
          </button>
        </div>
      ) : (
        <button type="button" onClick={() => ref.current?.click()} className="btn bg-surface text-gray-900 hover:bg-gray-200">
          <Icon name="upload" />
          {L("Выбрать файл", "Faylni tanlash", "Choose file")}
        </button>
      )}
    </div>
  );
}

/**
 * Загрузка ZIP-архивов в базу работ и список загрузок.
 * base — путь API без /batches, query — параметры (?org_id=… у суперадмина).
 */
export function ArchivePanel({
  base,
  query = "",
  disabled = false,
  onDone,
}: {
  base: string;
  query?: string;
  disabled?: boolean;
  /** Вызвать, когда партия завершилась (чтобы обновить список работ). */
  onDone?: () => void;
}) {
  const { t, L, num, dateTime } = useT();
  const [batches, setBatches] = useState<Batch[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [zip, setZip] = useState<File | null>(null);
  const [csv, setCsv] = useState<File | null>(null);
  const [errorsFor, setErrorsFor] = useState<Batch | null>(null);
  const [errors, setErrors] = useState<BatchError[] | null>(null);
  const prevActive = useRef(false);

  const load = useCallback(async () => {
    if (disabled) return;
    try {
      setBatches(await apiFetch<Batch[]>(`${base}/batches${query}`));
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, [base, query, disabled]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const active = batches.some((b) => b.status === "pending" || b.status === "processing");
    if (prevActive.current && !active) onDone?.();
    prevActive.current = active;
    if (!active) return;
    const tmr = setInterval(load, 2500);
    return () => clearInterval(tmr);
  }, [batches, load, onDone]);

  useEffect(() => {
    if (!errorsFor) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setErrorsFor(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [errorsFor]);

  async function upload(e: React.FormEvent) {
    e.preventDefault();
    if (disabled || !zip) return;
    setUploading(true);
    setMsg(null);
    try {
      if (DEMO) {
        await apiFetch(`${base}/batches${query}`, { method: "POST", body: JSON.stringify({ name: zip.name }) });
      } else {
        const fd = new FormData();
        fd.append("zip_file", zip);
        if (csv) fd.append("csv_file", csv);
        const token = localStorage.getItem("access_token");
        const res = await fetch(`${BASE_URL}${base}/batches${query}`, {
          method: "POST",
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: fd,
        });
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new ApiError(res.status, body.detail || `HTTP ${res.status}`);
        }
      }
      setZip(null);
      setCsv(null);
      await load();
      setMsg({
        kind: "ok",
        text: L(
          "Архив загружен. Работы добавляются в базу, страницу можно закрыть.",
          "Arxiv yuklandi. Ishlar bazaga qoʻshilmoqda, sahifani yopsangiz boʻladi.",
          "Archive uploaded. Papers are being added to the database; you can close this page.",
        ),
      });
    } catch (err) {
      setMsg({ kind: "err", text: err instanceof ApiError ? err.message : t("Ошибка загрузки") });
    } finally {
      setUploading(false);
    }
  }

  async function showErrors(b: Batch) {
    setErrorsFor(b);
    setErrors(null);
    try {
      setErrors(await apiFetch<BatchError[]>(`${base}/batches/${b.id}/errors`));
    } catch {
      setErrors([]);
    }
  }

  const status = (s: string): [Tone, string] =>
    s === "done"
      ? ["green", t("Готово")]
      : s === "processing"
        ? ["blue", t("Обработка")]
        : s === "failed"
          ? ["red", t("Ошибка")]
          : ["gray", t("В очереди")];

  return (
    <>
      <form onSubmit={upload} className="px-4 md:px-6 py-5">
        <div className="grid md:grid-cols-2 gap-3 max-w-4xl">
          <FilePicker
            title={L("ZIP-архив с работами", "Ishlar joylangan ZIP arxiv", "ZIP archive with papers")}
            hint={L(
              "Файлы DOCX, PDF или TXT, архив до 2 ГБ. Повторы одной и той же работы пропустим.",
              "DOCX, PDF yoki TXT fayllar, arxiv 2 GB gacha. Takroriy ishlarni oʻtkazib yuboramiz.",
              "DOCX, PDF or TXT files, up to 2 GB in total. Duplicate papers are skipped.",
            )}
            accept=".zip,application/zip"
            ext=".zip"
            file={zip}
            onFile={setZip}
          />
          <FilePicker
            title={L("Таблица CSV, необязательно", "CSV jadval, ixtiyoriy", "CSV table, optional")}
            hint={L(
              "Данные об авторах работ. Колонки: filename, student, group, year, type.",
              "Ishlar mualliflari haqida maʼlumot. Ustunlar: filename, student, group, year, type.",
              "Details about the authors. Columns: filename, student, group, year, type.",
            )}
            accept=".csv,text/csv"
            ext=".csv"
            file={csv}
            onFile={setCsv}
          />
        </div>
        <button type="submit" disabled={uploading || disabled || !zip} className="btn btn-primary mt-4 max-sm:w-full">
          {uploading ? t("Загрузка...") : t("Загрузить архив")}
        </button>
      </form>
      {msg && (
        <div className="-mt-4">
          <Notice kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Notice>
        </div>
      )}

      <h2 className="section-title border-t">{L("Загруженные архивы", "Yuklangan arxivlar", "Uploaded archives")}</h2>
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{t("Файл")}</th>
              <th>{t("Статус")}</th>
              <th>{L("Добавлено в базу", "Bazaga qoʻshildi", "Added to database")}</th>
              <th>{L("Повторы", "Takrorlar", "Duplicates")}</th>
              <th>{L("Ошибки", "Xatolar", "Errors")}</th>
              <th>{t("Дата")}</th>
            </tr>
          </thead>
          <tbody>
            {batches.length === 0 ? (
              <tr>
                <td colSpan={6} className="table-empty">
                  {loading && !disabled ? t("Загрузка...") : t("Архивов пока нет")}
                </td>
              </tr>
            ) : (
              batches.map((b) => {
                const [tone, label] = status(b.status);
                const handled = b.processed_files + b.skipped_duplicates + b.error_count;
                const pct = b.total_files ? Math.min(100, (handled / b.total_files) * 100) : 0;
                return (
                  <tr key={b.id}>
                    <td className="font-medium max-w-[260px] truncate" title={b.original_zip_name}>{b.original_zip_name}</td>
                    <td>
                      <Status tone={tone}>{label}</Status>
                      {b.error_message && <p className="mt-0.5 text-xs text-red-700 max-w-[240px]">{b.error_message}</p>}
                    </td>
                    <td className="tabular whitespace-nowrap">
                      {t("{n} из {m}", { n: num(b.processed_files), m: num(b.total_files) })}
                      {b.status === "processing" && (
                        <span className="block mt-1.5 h-1 w-28 rounded-full bg-gray-200 overflow-hidden">
                          <span className="block h-full rounded-full bg-blue-600 transition-[width]" style={{ width: `${pct}%` }} />
                        </span>
                      )}
                    </td>
                    <td className="tabular text-gray-600">{num(b.skipped_duplicates)}</td>
                    <td className="tabular">
                      {b.error_count > 0 ? (
                        <button type="button" className="link" onClick={() => showErrors(b)}>
                          {L("{n}, подробнее", "{n}, batafsil", "{n}, details").replace("{n}", num(b.error_count))}
                        </button>
                      ) : (
                        <span className="text-gray-600">0</span>
                      )}
                    </td>
                    <td className="text-xs text-gray-500 whitespace-nowrap">{dateTime(b.created_at)}</td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {errorsFor && (
        <div className="fixed inset-0 z-30 bg-black/40 flex items-center justify-center p-4" onClick={() => setErrorsFor(null)}>
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="archive-errors"
            className="bg-surface rounded-[20px] max-w-lg w-full max-h-[70vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 p-5 pb-3">
              <div className="min-w-0">
                <h3 id="archive-errors" className="text-base font-semibold">
                  {L("Не удалось добавить", "Qoʻshib boʻlmadi", "Couldn’t be added")}
                </h3>
                <p className="text-sm text-gray-500 truncate">{errorsFor.original_zip_name}</p>
              </div>
              <button type="button" autoFocus onClick={() => setErrorsFor(null)} aria-label={t("Закрыть")} className="btn btn-ghost btn-icon -mr-2 -mt-1">
                <Icon name="close" />
              </button>
            </div>
            <div className="overflow-auto px-5 pb-5">
              {errors === null || errors.length === 0 ? (
                <p className="text-sm text-gray-500">{errors === null ? t("Загрузка...") : t("Нет деталей")}</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {errors.map((e, i) => (
                    <li key={i} className="rounded-[12px] bg-gray-100 px-4 py-3 break-words">
                      <p className="font-medium">{e.file}</p>
                      <p className="mt-0.5 text-gray-600">{e.error}</p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
