"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { PageHeader } from "../../ui";
import { useT } from "@/lib/i18n";

interface Batch {
  id: string;
  org_id: string;
  status: string;
  original_zip_name: string;
  total_files: number;
  processed_files: number;
  skipped_duplicates: number;
  error_count: number;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

interface BatchError {
  file: string;
  error: string;
}

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function AdminArchivePage() {
  const { t, dateTime } = useT();
  const [batches, setBatches] = useState<Batch[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState("");
  const [errorsFor, setErrorsFor] = useState<string | null>(null);
  const [errors, setErrors] = useState<BatchError[]>([]);
  const zipRef = useRef<HTMLInputElement>(null);
  const csvRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const data = await apiFetch<Batch[]>("/api/v1/org/archive/batches");
      setBatches(data);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const active = batches.some((b) => b.status === "pending" || b.status === "processing");
    if (!active) return;
    const tmr = setInterval(load, 2500);
    return () => clearInterval(tmr);
  }, [batches, load]);

  async function upload(e: React.FormEvent) {
    e.preventDefault();
    const zip = zipRef.current?.files?.[0];
    if (!zip) {
      setMsg(t("Выберите ZIP-архив"));
      return;
    }
    setUploading(true);
    setMsg("");
    try {
      const fd = new FormData();
      fd.append("zip_file", zip);
      const csv = csvRef.current?.files?.[0];
      if (csv) fd.append("csv_file", csv);
      const token = localStorage.getItem("access_token");
      const res = await fetch(`${BASE_URL}/api/v1/org/archive/batches`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new ApiError(res.status, body.detail || `HTTP ${res.status}`);
      }
      if (zipRef.current) zipRef.current.value = "";
      if (csvRef.current) csvRef.current.value = "";
      await load();
      setMsg(t("Архив принят в очередь"));
    } catch (err) {
      setMsg(err instanceof Error ? err.message : t("Ошибка"));
    } finally {
      setUploading(false);
    }
  }

  async function showErrors(id: string) {
    setErrorsFor(id);
    try {
      const data = await apiFetch<BatchError[]>(`/api/v1/org/archive/batches/${id}/errors`);
      setErrors(data);
    } catch {
      setErrors([]);
    }
  }

  return (
    <>
      <PageHeader title={t("Архив работ вуза")} />
      <p className="px-4 md:px-6 py-3 border-b text-gray-600">
        {t(
          "Загрузите ZIP (docx/pdf, до 2 ГБ) и опционально CSV с колонками filename, student, group, year, type. Повторная загрузка того же текста не создаёт дубликат."
        )}
      </p>

      <form onSubmit={upload} className="px-4 md:px-6 py-4 border-b flex flex-wrap gap-3 items-end">
        <label className="text-sm text-gray-700">
          ZIP
          <input ref={zipRef} type="file" accept=".zip,application/zip" className="block mt-1 text-sm" />
        </label>
        <label className="text-sm text-gray-700">
          CSV ({t("необязательно")})
          <input ref={csvRef} type="file" accept=".csv,text/csv" className="block mt-1 text-sm" />
        </label>
        <button
          type="submit"
          disabled={uploading}
          className="px-4 py-2 rounded-lg bg-gray-900 text-canvas text-sm disabled:opacity-50"
        >
          {uploading ? t("Загрузка...") : t("Загрузить архив")}
        </button>
        {msg && <span className="text-sm text-gray-600">{msg}</span>}
      </form>

      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{t("Файл")}</th>
              <th>{t("Статус")}</th>
              <th>{t("Прогресс")}</th>
              <th>{t("Дубликаты")}</th>
              <th>{t("Ошибки")}</th>
              <th>{t("Дата")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {batches.length === 0 ? (
              <tr>
                <td colSpan={7} className="table-empty">
                  {loading ? t("Загрузка...") : t("Архивов пока нет")}
                </td>
              </tr>
            ) : (
              batches.map((b) => (
                <tr key={b.id}>
                  <td className="font-medium max-w-[220px] truncate">{b.original_zip_name}</td>
                  <td>{b.status}</td>
                  <td>
                    {b.processed_files} / {b.total_files}
                    {b.status === "processing" || b.status === "pending"
                      ? ` (${t("обработано")})`
                      : ""}
                  </td>
                  <td>{b.skipped_duplicates}</td>
                  <td>
                    {b.error_count > 0 ? (
                      <button type="button" className="text-red-600 underline text-sm" onClick={() => showErrors(b.id)}>
                        {b.error_count}
                      </button>
                    ) : (
                      "0"
                    )}
                    {b.error_message && (
                      <div className="text-xs text-red-500 mt-0.5">{b.error_message}</div>
                    )}
                  </td>
                  <td className="text-xs text-gray-500 whitespace-nowrap">{dateTime(b.created_at)}</td>
                  <td />
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {errorsFor && (
        <div className="fixed inset-0 z-30 bg-black/40 flex items-center justify-center p-4" onClick={() => setErrorsFor(null)}>
          <div className="bg-surface rounded-xl max-w-lg w-full max-h-[70vh] overflow-auto p-4" onClick={(e) => e.stopPropagation()}>
            <h3 className="font-medium mb-2">{t("Ошибочные файлы")}</h3>
            {errors.length === 0 ? (
              <p className="text-sm text-gray-500">{t("Нет деталей")}</p>
            ) : (
              <ul className="text-sm space-y-2">
                {errors.map((e, i) => (
                  <li key={i}>
                    <span className="font-medium">{e.file}</span>
                    <div className="text-gray-600">{e.error}</div>
                  </li>
                ))}
              </ul>
            )}
            <button type="button" className="mt-4 text-sm underline" onClick={() => setErrorsFor(null)}>
              {t("Закрыть")}
            </button>
          </div>
        </div>
      )}
    </>
  );
}
