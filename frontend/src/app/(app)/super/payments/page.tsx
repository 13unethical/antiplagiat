"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { packageName, paymentStatus, type Payment } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { formatSum } from "@/lib/public";
import { Notice, PageHeader, Stats, Status } from "../../ui";

interface Item extends Omit<Payment, "payer"> {
  user: string;
  user_contact: string | null;
  mode: string | null;
}

interface Data {
  days: number;
  totals: { paid_count: number; revenue: number };
  by_package: { package_code: string; count: number; revenue: number }[];
  by_provider: { provider: string; count: number; revenue: number }[];
  items: Item[];
}

export default function SuperPaymentsPage() {
  const { L, num, locale, dateTime } = useT();
  const [days, setDays] = useState(30);
  const [status, setStatus] = useState("");
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    apiFetch<Data>(`/api/v1/admin/payments?days=${days}${status ? `&status=${status}` : ""}`)
      .then(setData)
      .catch(() => setError(true));
  }, [days, status]);

  const sum = L("сум", "soʻm", "UZS");
  const pkgCount = (code: string) => data?.by_package.find((p) => p.package_code === code);

  return (
    <>
      <PageHeader title={L("Платежи и продажи", "Toʻlovlar va savdo", "Payments and sales")}>
        <select className="field !w-auto" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label={L("Период", "Davr", "Period")}>
          {[7, 30, 90, 365].map((d) => (
            <option key={d} value={d}>{L(`${d} дней`, `${d} kun`, `${d} days`)}</option>
          ))}
        </select>
      </PageHeader>
      {error && <Notice kind="err">{L("Не удалось загрузить", "Yuklab boʻlmadi", "Couldn’t load")}</Notice>}
      {data && (
        <>
          <Stats
            items={[
              { label: L("Выручка", "Tushum", "Revenue"), value: `${formatSum(data.totals.revenue, locale)} ${sum}` },
              { label: L("Оплаченных платежей", "Toʻlangan toʻlovlar", "Paid payments"), value: num(data.totals.paid_count) },
              { label: L("1 проверка", "1 ta tekshiruv", "1 check"), value: num(pkgCount("single")?.count ?? 0) },
              {
                label: L("Пакеты 10 / 100", "Paketlar 10 / 100", "Packs of 10 / 100"),
                value: `${num(pkgCount("pack10")?.count ?? 0)} / ${num(pkgCount("pack100")?.count ?? 0)}`,
                note: data.by_provider.map((p) => `${p.provider === "payme" ? "Payme" : "Click"}: ${num(p.count)}`).join(" · ") || undefined,
              },
            ]}
          />
          <div className="flex items-center gap-2 px-4 md:px-6 py-3 border-b">
            <select className="field !w-auto" value={status} onChange={(e) => setStatus(e.target.value)} aria-label={L("Статус", "Holat", "Status")}>
              <option value="">{L("Все статусы", "Barcha holatlar", "All statuses")}</option>
              <option value="paid">{L("Оплачен", "Toʻlangan", "Paid")}</option>
              <option value="pending">{L("Ожидает", "Kutilmoqda", "Pending")}</option>
              <option value="cancelled">{L("Отменён", "Bekor qilingan", "Cancelled")}</option>
            </select>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{L("Дата", "Sana", "Date")}</th>
                  <th>{L("Покупатель", "Xaridor", "Customer")}</th>
                  <th>{L("Пакет", "Paket", "Package")}</th>
                  <th>{L("Сумма", "Summa", "Amount")}</th>
                  <th>{L("Способ", "Usul", "Method")}</th>
                  <th>{L("Статус", "Holat", "Status")}</th>
                  <th>{L("Чек", "Chek", "Receipt")}</th>
                </tr>
              </thead>
              <tbody>
                {data.items.length === 0 ? (
                  <tr><td colSpan={7} className="table-empty">{L("Платежей нет", "Toʻlovlar yoʻq", "No payments")}</td></tr>
                ) : (
                  data.items.map((p) => {
                    const [tone, label] = paymentStatus(p.status, L);
                    return (
                      <tr key={p.id}>
                        <td className="whitespace-nowrap">{dateTime(p.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
                        <td>
                          <span className="block">{p.user}</span>
                          <span className="block text-xs text-gray-500">{p.user_contact}</span>
                        </td>
                        <td>{packageName(p.package_code, p.credits, L)}</td>
                        <td className="tabular whitespace-nowrap">{formatSum(p.amount, locale)} {sum}</td>
                        <td>
                          {p.provider === "payme" ? "Payme" : "Click"}
                          {p.mode === "mock" && <span className="ml-1 text-xs text-gray-400">{L("тест", "test", "test")}</span>}
                        </td>
                        <td><Status tone={tone}>{label}</Status></td>
                        <td className="font-mono text-xs">{p.receipt_no ?? "—"}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
