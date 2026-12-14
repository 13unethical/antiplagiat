"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { PageHeader, Stats, Status, type Tone } from "../ui";
import { useT } from "@/lib/i18n";

interface OrgStats {
  active: number;
  pending_invitations: number;
  used: number;
  seats_limit: number;
  available: number;
  monthly_quota: number;
  checks_this_month: number;
  flagged_this_month: number;
  valid_until?: string | null;
  days_until_expiry?: number | null;
  subscription_warning?: "expires_soon" | "expired" | null;
}

interface Teacher {
  id: string;
  email: string;
  full_name: string;
  status: string;
}

const STATUS_LABEL: Record<string, string> = {
  active: "Активен",
  inactive: "Отключён",
  pending: "Приглашён",
};

const STATUS_TONE: Record<string, Tone> = { active: "green", inactive: "gray", pending: "amber" };

export default function AdminOverviewPage() {
  const router = useRouter();
  const { t, num } = useT();
  const [stats, setStats] = useState<OrgStats | null>(null);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
  const [repoTotal, setRepoTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchData = useCallback(async () => {
    try {
      const [s, t, repo] = await Promise.all([
        apiFetch<OrgStats>("/api/v1/org/stats"),
        apiFetch<Teacher[]>("/api/v1/org/teachers"),
        apiFetch<{ total: number }>("/api/v1/org/repository/stats"),
      ]);
      setStats(s);
      setTeachers(t);
      setRepoTotal(repo.total);
    } catch {}
    finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  const warn = stats?.subscription_warning;

  return (
    <>
      <PageHeader title={t("Обзор школы")} />
      {warn === "expired" && (
        <div className="mx-4 md:mx-6 mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {t("Срок подписки истёк")}
          {stats?.valid_until ? ` (${stats.valid_until}).` : "."}{" "}
          {t("Новые проверки недоступны. Обратитесь в поддержку Markly.")}
        </div>
      )}
      {warn === "expires_soon" && (
        <div className="mx-4 md:mx-6 mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {t("Подписка заканчивается через {n} дн.", { n: stats?.days_until_expiry ?? 0 })}
          {stats?.valid_until ? ` (${stats.valid_until}).` : "."}{" "}
          {t("Продлите тариф, чтобы проверки не остановились.")}
        </div>
      )}
      <Stats
        items={[
          {
            label: t("Места учителей"),
            value: stats ? <>{stats.used} <span className="text-base font-normal text-gray-500">{t("из {n}", { n: stats.seats_limit })}</span></> : "—",
            note: stats && t("активны: {a}, ожидают: {p}, свободно: {f}", { a: stats.active, p: stats.pending_invitations, f: stats.available }),
          },
          {
            label: t("Проверок в этом месяце"),
            value: stats ? <>{stats.checks_this_month} <span className="text-base font-normal text-gray-500">{t("из {n}", { n: num(stats.monthly_quota) })}</span></> : "—",
            note: stats && t("осталось {n}", { n: num(stats.monthly_quota - stats.checks_this_month) }),
          },
          { label: t("Работ в репозитории"), value: repoTotal ?? "—", note: t("база для сравнения") },
          { label: t("Попытки обхода"), value: stats ? stats.flagged_this_month : "—", note: t("работ за месяц") },
        ]}
      />

      {/* Teachers table */}
      <div className="section-title">
        <h2>{t("Учителя")}</h2>
        <button onClick={() => router.push("/admin/teachers")} className="link">
          {t("Управлять")}
        </button>
      </div>

      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{t("Имя")}</th>
              <th>Email</th>
              <th>{t("Статус")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={4} className="table-empty">{t("Загрузка...")}</td>
              </tr>
            ) : teachers.length === 0 ? (
              <tr>
                <td colSpan={4} className="table-empty">
                  {t("Нет учителей. Перейдите в «Учителя», чтобы пригласить первого.")}
                </td>
              </tr>
            ) : (
              teachers.map((tc) => (
                <tr key={tc.id}>
                  <td className="font-medium text-gray-900">{tc.full_name || "—"}</td>
                  <td className="text-gray-500">{tc.email}</td>
                  <td>
                    <Status tone={STATUS_TONE[tc.status]}>{STATUS_LABEL[tc.status] ? t(STATUS_LABEL[tc.status]) : tc.status}</Status>
                  </td>
                  <td>
                    <button
                      onClick={() => router.push("/admin/teachers")}
                      className="link"
                    >
                      {t("Изменить")}
                    </button>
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
