"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { PageHeader, Stats } from "../../ui";

interface OrgStats {
  seats_limit: number;
  used: number;
  monthly_quota: number;
  checks_this_month: number;
  valid_until?: string | null;
  days_until_expiry?: number | null;
}

export default function InvoicesPage() {
  const { L, num } = useT();
  const [stats, setStats] = useState<OrgStats | null>(null);

  useEffect(() => {
    apiFetch<OrgStats>("/api/v1/org/stats").then(setStats).catch(() => {});
  }, []);

  return (
    <>
      <PageHeader title={L("Счета", "Hisoblar", "Invoices")} />
      <Stats
        items={[
          {
            label: L("Подписка действует до", "Obuna amal qiladi", "Subscription valid until"),
            value: stats?.valid_until ?? "—",
            note: stats?.days_until_expiry != null ? L(`осталось ${stats.days_until_expiry} дн.`, `${stats.days_until_expiry} kun qoldi`, `${stats.days_until_expiry} days left`) : undefined,
          },
          {
            label: L("Проверок в месяц", "Oyiga tekshiruvlar", "Checks per month"),
            value: stats ? `${num(stats.checks_this_month)} / ${num(stats.monthly_quota)}` : "—",
          },
          {
            label: L("Преподавателей", "Oʻqituvchilar", "Teachers"),
            value: stats ? `${stats.used} / ${stats.seats_limit}` : "—",
          },
        ]}
      />
      <div className="px-4 md:px-6 py-6 max-w-2xl text-sm text-gray-700 space-y-3">
        <p>
          {L(
            "Для организаций оплата — по договору и счёту. Закрывающие документы, продление и изменение тарифа оформляет менеджер Markly.",
            "Tashkilotlar uchun toʻlov — shartnoma va hisob-faktura asosida. Hujjatlar, uzaytirish va tarifni oʻzgartirishni Markly menejeri rasmiylashtiradi.",
            "Organisations pay by contract and invoice. A Markly manager handles documents, renewals and plan changes.",
          )}
        </p>
        <p>
          {L("Запросить счёт или продление: ", "Hisob yoki uzaytirishni soʻrash: ", "Request an invoice or renewal: ")}
          <a className="link" href="mailto:hello@markly.study">hello@markly.study</a>
        </p>
      </div>
    </>
  );
}
