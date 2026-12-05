"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { PageHeader, Stats } from "../../ui";
import { useT } from "@/lib/i18n";

interface CostAgg {
  checks: number;
  cost_usd: number;
  brave_queries: number;
  serper_queries: number;
  brave_cache_hits: number;
  docmaxxing_windows: number;
  avg_total_ms: number;
  avg_cost_usd: number;
  avg_checks_per_student: number | null;
  org_id?: string;
  org_name?: string;
}

interface CostsResponse {
  period: "day" | "month";
  from: string;
  to: string;
  prices: {
    brave_query_usd: number;
    serper_query_usd?: number;
    docmaxxing_window_usd: number;
  };
  platform: CostAgg;
  organizations: CostAgg[];
}

function usd(n: number) {
  return `$${n.toFixed(n < 1 ? 4 : 2)}`;
}

function ms(n: number) {
  if (n >= 1000) return `${(n / 1000).toFixed(1)} с`;
  return `${n} мс`;
}

export default function CostsPage() {
  const { t } = useT();
  const [period, setPeriod] = useState<"day" | "month">("month");
  const [data, setData] = useState<CostsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<CostsResponse>(`/api/v1/admin/costs?period=${period}`);
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    load();
  }, [load]);

  const p = data?.platform;

  return (
    <>
      <PageHeader title={t("Расходы")}>
        <div className="flex gap-2">
          <button
            type="button"
            className={`btn ${period === "day" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setPeriod("day")}
          >
            {t("День")}
          </button>
          <button
            type="button"
            className={`btn ${period === "month" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setPeriod("month")}
          >
            {t("Месяц")}
          </button>
          <button type="button" className="btn btn-secondary" onClick={load}>
            {t("Обновить")}
          </button>
        </div>
      </PageHeader>

      {data && (
        <p className="px-4 md:px-6 py-2 text-sm text-gray-500">
          {t("Тариф Serper")}: {usd(data.prices.serper_query_usd ?? 0.001)}/{t("запрос")}
          {" · "}
          {t("Тариф Brave")}: {usd(data.prices.brave_query_usd)}/{t("запрос")}
          {data.prices.docmaxxing_window_usd > 0
            ? ` · DocMaxxing: ${usd(data.prices.docmaxxing_window_usd)}/${t("окно")}`
            : ""}
          {" · "}
          {t("cache hit = $0")}
        </p>
      )}

      <Stats
        items={[
          {
            label: t("Расход платформы"),
            value: loading || !p ? "—" : usd(p.cost_usd),
            note: period === "day" ? t("за сегодня") : t("за этот месяц"),
          },
          {
            label: t("Средняя стоимость проверки"),
            value: loading || !p ? "—" : usd(p.avg_cost_usd),
            note: t("проверок: {n}", { n: p?.checks ?? 0 }),
          },
          {
            label: t("Среднее время"),
            value: loading || !p ? "—" : ms(p.avg_total_ms),
            note: t("на проверку"),
          },
          {
            label: t("Проверок на студента"),
            value: loading || !p || p.avg_checks_per_student == null ? "—" : p.avg_checks_per_student,
            note: t("в среднем"),
          },
        ]}
      />

      <div className="px-4 md:px-6 py-3 border-b flex flex-wrap gap-x-6 gap-y-1 text-gray-600 tabular text-sm">
        <span className="font-medium text-gray-900">{t("Serper")}</span>
        <span>
          {t("запросов")}: {loading || !p ? "—" : (p.serper_queries ?? 0)}
          {!loading && p && data
            ? ` (${usd((p.serper_queries ?? 0) * (data.prices.serper_query_usd ?? 0.001))})`
            : ""}
        </span>
        <span className="font-medium text-gray-900">{t("Brave")}</span>
        <span>
          {t("запросов")}: {loading || !p ? "—" : p.brave_queries}
          {!loading && p && data
            ? ` (${usd(p.brave_queries * data.prices.brave_query_usd)})`
            : ""}
        </span>
        <span>
          {t("из кэша")}: {loading || !p ? "—" : p.brave_cache_hits}
        </span>
        <span>
          DocMaxxing {t("окон")}: {loading || !p ? "—" : p.docmaxxing_windows}
        </span>
      </div>

      <div className="section-title">
        <h2>{t("По школам")}</h2>
      </div>

      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{t("Школа")}</th>
              <th>{t("Проверки")}</th>
              <th>{t("Расход")}</th>
              <th>{t("Ср. стоимость")}</th>
              <th>{t("Ср. время")}</th>
              <th>{t("На студента")}</th>
              <th>Serper</th>
              <th>Brave</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={8} className="table-empty">
                  {t("Загрузка...")}
                </td>
              </tr>
            ) : !data?.organizations.length ? (
              <tr>
                <td colSpan={8} className="table-empty">
                  {t("Пока нет данных о расходах за период")}
                </td>
              </tr>
            ) : (
              data.organizations.map((o) => (
                <tr key={o.org_id}>
                  <td className="font-medium">{o.org_name}</td>
                  <td className="tabular">{o.checks}</td>
                  <td className="tabular">{usd(o.cost_usd)}</td>
                  <td className="tabular">{usd(o.avg_cost_usd)}</td>
                  <td className="tabular">{ms(o.avg_total_ms)}</td>
                  <td className="tabular">{o.avg_checks_per_student ?? "—"}</td>
                  <td className="tabular text-gray-600">{o.serper_queries ?? 0}</td>
                  <td className="tabular text-gray-600">
                    {o.brave_queries}
                    {o.brave_cache_hits ? ` (+${o.brave_cache_hits} cache)` : ""}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
