"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { PageHeader, Stats, Status } from "../../ui";
import { useT } from "@/lib/i18n";

interface OwnIndexStats {
  ok?: boolean;
  error?: string;
  status?: number;
  checked_at?: string;
  pages_total?: number;
  pages_by_source?: Record<string, number>;
  crawl_queue?: number;
  crawl_seen?: number;
  embedded_pages?: number;
  embed_chunks?: number;
  embed_backlog?: number;
  qdrant_points?: number | null;
  qdrant_indexed_vectors?: number | null;
  qdrant_status?: string | null;
  disk_total_gb?: number;
  disk_used_gb?: number;
  disk_free_gb?: number;
  disk_used_pct?: number;
  disk_stop_gb?: number;
  services?: Record<string, string>;
  embed_dim?: number;
  embed_model?: string;
}

const SOURCE_LABEL: Record<string, string> = {
  crawl: "Сайты (crawl)",
  commoncrawl: "Common Crawl",
  "wikipedia:uz": "Wikipedia uz",
  "fineweb2:uzn_Latn": "FineWeb uzn_Latn",
  "fineweb2:uzn_Cyrl": "FineWeb uzn_Cyrl",
};

function fmt(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return "—";
  return new Intl.NumberFormat("ru-RU").format(n);
}

function serviceTone(state: string): "green" | "amber" | "red" {
  if (state === "active") return "green";
  if (state === "activating") return "amber";
  return "red";
}

export default function OwnIndexPage() {
  const { t, time } = useT();
  const [data, setData] = useState<OwnIndexStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);

  async function fetchStats() {
    try {
      const res = await apiFetch<OwnIndexStats>("/api/v1/admin/own-index/stats");
      setData(res);
      setFailed(!res || res.ok === false);
    } catch {
      setFailed(true);
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchStats();
    const timer = setInterval(fetchStats, 60_000);
    return () => clearInterval(timer);
  }, []);

  const sources = Object.entries(data?.pages_by_source || {}).sort((a, b) => b[1] - a[1]);
  const services = Object.entries(data?.services || {});

  return (
    <>
      <PageHeader title={t("Собственный индекс")}>
        {data?.checked_at && (
          <span className="hidden sm:block text-xs text-gray-500">
            {t("Обновлено в {time}", { time: time(new Date(data.checked_at)) })}
          </span>
        )}
        <button onClick={fetchStats} className="btn btn-secondary">
          {t("Обновить")}
        </button>
      </PageHeader>

      {loading && <p className="px-4 md:px-6 py-4 text-gray-500">{t("Загрузка...")}</p>}

      {failed && (
        <p role="alert" className="px-4 md:px-6 py-3 border-b text-red-700">
          {t("Индекс недоступен")}
          {data?.error ? `: ${data.error}` : data?.status ? ` (HTTP ${data.status})` : ""}
          {". "}
          {t("Нужен GET /stats на index VM и OWN_INDEX_* на проде.")}
        </p>
      )}

      {data?.ok && (
        <>
          <Stats
            items={[
              { label: t("Страниц"), value: fmt(data.pages_total) },
              {
                label: t("Векторы Qdrant"),
                value: fmt(data.qdrant_points ?? undefined),
                note: data.qdrant_status ? String(data.qdrant_status) : undefined,
              },
              {
                label: t("Очередь crawl"),
                value: fmt(data.crawl_queue),
                note: t("seen: {n}", { n: fmt(data.crawl_seen) }),
              },
              {
                label: t("Диск"),
                value: `${data.disk_used_gb ?? "—"} / ${data.disk_total_gb ?? "—"} ГБ`,
                note: t("стоп при {n} ГБ · свободно {free} ГБ", {
                  n: data.disk_stop_gb ?? 180,
                  free: data.disk_free_gb ?? "—",
                }),
              },
            ]}
          />

          <h2 className="px-4 md:px-6 pt-4 pb-2 font-semibold">{t("По источникам")}</h2>
          <Stats
            items={sources.map(([src, n]) => ({
              label: t(SOURCE_LABEL[src] || src),
              value: fmt(n),
            }))}
          />

          <h2 className="px-4 md:px-6 pt-4 pb-2 font-semibold">{t("Эмбеддинги")}</h2>
          <Stats
            items={[
              {
                label: t("Страниц с векторами"),
                value: fmt(data.embedded_pages),
                note: data.embed_model,
              },
              { label: t("Чанков"), value: fmt(data.embed_chunks) },
              { label: t("Backlog embed"), value: fmt(data.embed_backlog) },
              {
                label: t("Indexed vectors"),
                value: fmt(data.qdrant_indexed_vectors ?? undefined),
                note: data.embed_dim ? `dim=${data.embed_dim}` : undefined,
              },
            ]}
          />

          {services.length > 0 && (
            <>
              <h2 className="px-4 md:px-6 pt-4 pb-2 font-semibold">{t("Сервисы index VM")}</h2>
              <ul className="divide-y divide-gray-100 border-b">
                {services.map(([name, state]) => (
                  <li key={name} className="px-4 md:px-6 py-3 flex items-center gap-4">
                    <p className="flex-1 min-w-0 font-medium text-gray-900">{name}</p>
                    <Status tone={serviceTone(state)}>{state}</Status>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </>
  );
}
