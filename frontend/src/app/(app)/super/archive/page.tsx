"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { PageHeader } from "../../ui";
import { useT } from "@/lib/i18n";

interface Org {
  id: string;
  name: string;
}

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
}

interface BatchError {
  file: string;
  error: string;
}

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function SuperArchivePage() {
  const { t, dateTime } = useT();
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [orgId, setOrgId] = useState("");
  const [batches, setBatches] = useState<Batch[]>([]);
  const [uploading, setUploading] = useState(false);
  const [msg, setMsg] = useState("");
  const [errorsFor, setErrorsFor] = useState<string | null>(null);
  const [errors, setErrors] = useState<BatchError[]>([]);
  const zipRef = useRef<HTMLInputElement>(null);
  const csvRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    apiFetch<Org[]>("/api/v1/admin/organizations")
      .then((list) => {
        setOrgs(list);
        if (list[0]) setOrgId(list[0].id);
      })
      .catch(() => {});
  }, []);

  const load = useCallback(async () => {
    if (!orgId) return;
    try {
      const data = await apiFetch<Batch[]>(`/api/v1/admin/archive/batches?org_id=${orgId}`);
      setBatches(data);
    } catch {
      /* ignore */
    }
  }, [orgId]);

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
    if (!orgId) return;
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
      const res = await fetch(`${BASE_URL}/api/v1/admin/archive/batches?org_id=${orgId}`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new ApiError(res.status, body.detail || `HTTP ${res.status}`);
      }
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
      setErrors(await apiFetch<BatchError[]>(`/api/v1/admin/archive/batches/${id}/errors`));
    } catch {
      setErrors([]);
    }
  }

  return (
    <>
      <PageHeader title={t("Архив работ вуза")} />
      <form onSubmit={upload} className="px-4 md:px-6 py-4 border-b flex flex-wrap gap-3 items-end">
        <label className="text-sm">
          {t("Организация")}
          <select
            className="block mt-1 border rounded-lg px-2 py-1.5 text-sm min-w-[200px]"
            value={orgId}
            onChange={(e) => setOrgId(e.target.value)}
          >
            {orgs.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          ZIP
          <input ref={zipRef} type="file" accept=".zip" className="block mt-1 text-sm" />
        </label>
        <label className="text-sm">
          CSV
          <input ref={csvRef} type="file" accept=".csv" className="block mt-1 text-sm" />
        </label>
        <button type="submit" disabled={uploading || !orgId} className="px-4 py-2 rounded-lg bg-gray-900 text-canvas text-sm disabled:opacity-50">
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
            </tr>
          </thead>
          <tbody>
            {batches.length === 0 ? (
              <tr>
                <td colSpan={6} className="table-empty">
                  {t("Архивов пока нет")}
                </td>
              </tr>
            ) : (
              batches.map((b) => (
                <tr key={b.id}>
                  <td className="max-w-[220px] truncate">{b.original_zip_name}</td>
                  <td>{b.status}</td>
                  <td>
                    {b.processed_files} / {b.total_files}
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
                  </td>
                  <td className="text-xs whitespace-nowrap">{dateTime(b.created_at)}</td>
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
            <ul className="text-sm space-y-2">
              {errors.map((e, i) => (
                <li key={i}>
                  <span className="font-medium">{e.file}</span>
                  <div className="text-gray-600">{e.error}</div>
                </li>
              ))}
            </ul>
            <button type="button" className="mt-4 text-sm underline" onClick={() => setErrorsFor(null)}>
              {t("Закрыть")}
            </button>
          </div>
        </div>
      )}
    </>
  );
}
