"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { getSummary, packageName, paymentStatus, ruChecks, type BillingSummary, type Payment } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { formatSum } from "@/lib/public";
import { Notice, PageHeader, Status } from "../ui";

export default function AccountPage() {
  const { L, num, date, dateTime, locale } = useT();
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    getSummary().then(setSummary).catch(() => setError(L("Не удалось загрузить баланс", "Balansni yuklab boʻlmadi", "Couldn’t load your balance")));
    apiFetch<Payment[]>("/api/v1/billing/payments").then(setPayments).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const sum = L("сум", "soʻm", "UZS");
  const activeLots = summary?.lots.filter((l) => !l.expired && l.credits_left > 0) ?? [];

  return (
    <>
      <PageHeader title={L("Баланс", "Balans", "Balance")}>
        <Link href="/home" className="btn btn-primary">{L("Проверить работу", "Ishni tekshirish", "Check a paper")}</Link>
      </PageHeader>
      {error && <Notice kind="err">{error}</Notice>}

      <div className="px-4 md:px-6 py-6 grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)] gap-6 border-b">
        <div>
          <p className="text-xs text-gray-500">{L("Баланс", "Balans", "Balance")}</p>
          <p className="mt-1 text-[32px] leading-tight font-semibold tracking-tight">
            {summary
              ? L(
                  `${summary.balance % 10 === 1 && summary.balance % 100 !== 11 ? "Осталась" : "Осталось"} ${num(summary.balance)} ${ruChecks(summary.balance)}`,
                  `${num(summary.balance)} ta tekshiruv qoldi`,
                  `${num(summary.balance)} ${summary.balance === 1 ? "check" : "checks"} left`,
                )
              : "—"}
          </p>
          {summary && (
            <p className="mt-3 text-sm text-gray-600 max-w-sm">
              {L(
                `Работа до ${num(summary.limits.words_per_credit)} слов — 1 проверка, длиннее — ${summary.limits.max_credits_per_check}. Проверки действуют ${Math.round(summary.limits.credits_valid_days / 30)} месяцев с покупки.`,
                `${num(summary.limits.words_per_credit)} soʻzgacha ish — 1 tekshiruv, uzunrogʻi — ${summary.limits.max_credits_per_check}. Tekshiruvlar xariddan keyin ${Math.round(summary.limits.credits_valid_days / 30)} oy amal qiladi.`,
                `A paper up to ${num(summary.limits.words_per_credit)} words uses 1 check; longer papers use ${summary.limits.max_credits_per_check}. Checks stay valid for ${Math.round(summary.limits.credits_valid_days / 30)} months after purchase.`,
              )}
            </p>
          )}
          {activeLots.length > 0 && (
            <ul className="mt-4 space-y-1.5 text-sm text-gray-700">
              {activeLots.map((l) => {
                const until = date(l.expires_at, { day: "numeric", month: "short", year: "numeric" });
                const bought = date(l.created_at, { day: "numeric", month: "short" });
                return (
                  <li key={l.id}>
                    {l.source === "purchase"
                      ? L(
                          `Пакет ${l.credits_total} ${ruChecks(l.credits_total)} (куплен ${bought}) — осталось ${l.credits_left}, до ${until}`,
                          `${l.credits_total} tekshiruv paketi (${bought} da sotib olingan) — ${l.credits_left} ta qoldi, ${until} gacha`,
                          `Package of ${l.credits_total} (bought ${bought}) — ${l.credits_left} left, until ${until}`,
                        )
                      : L(
                          `Бонус ${l.credits_total} ${ruChecks(l.credits_total)} (${bought}) — осталось ${l.credits_left}, до ${until}`,
                          `Bonus ${l.credits_total} ta tekshiruv (${bought}) — ${l.credits_left} ta qoldi, ${until} gacha`,
                          `Bonus ${l.credits_total} (${bought}) — ${l.credits_left} left, until ${until}`,
                        )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        <div>
          <p className="text-xs font-medium text-gray-500 mb-2">{L("Купить проверки", "Tekshiruv sotib olish", "Buy checks")}</p>
          <p className="text-xs text-gray-500 mb-3">
            {L(
              "Пакеты 1 / 3 / 10. Онлайн-оплату подключим после регистрации ООО.",
              "Paketlar 1 / 3 / 10. Onlayn toʻlov MChJ roʻyxatdan oʻtgach ulanadi.",
              "Packages of 1 / 3 / 10. Online payment will be connected after the company is registered.",
            )}
          </p>
          <div className="grid sm:grid-cols-3 gap-2">
            {(summary?.packages ?? []).map((p) => {
              const open = summary?.payments_open !== false;
              const inner = (
                <>
                  <span className="block text-sm font-medium">{packageName(p.code, p.credits, L)}</span>
                  <span className="block mt-1 text-lg font-semibold tabular">
                    {formatSum(p.price, locale)} <span className="text-xs font-normal text-gray-500">{sum}</span>
                  </span>
                  {p.credits > 1 && (
                    <span className="block text-xs text-gray-500">
                      {formatSum(Math.round(p.price / p.credits), locale)} {sum} / {L("шт.", "dona", "each")}
                    </span>
                  )}
                  {!open && (
                    <span className="block mt-2 text-xs text-gray-500">{L("Оплата скоро", "Toʻlov tez orada", "Payment coming soon")}</span>
                  )}
                </>
              );
              return open ? (
                <Link
                  key={p.code}
                  href={`/account/buy?package=${p.code}`}
                  className="block border rounded-xl p-4 hover:border-blue-400 hover:bg-blue-50/40 transition-colors"
                >
                  {inner}
                </Link>
              ) : (
                <div key={p.code} className="block border rounded-xl p-4">
                  {inner}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <h2 className="section-title">{L("История платежей", "Toʻlovlar tarixi", "Payment history")}</h2>
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{L("Дата", "Sana", "Date")}</th>
              <th>{L("Пакет", "Paket", "Package")}</th>
              <th>{L("Сумма", "Summa", "Amount")}</th>
              <th>{L("Способ", "Usul", "Method")}</th>
              <th>{L("Статус", "Holat", "Status")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {payments.length === 0 ? (
              <tr>
                <td colSpan={6} className="table-empty">{L("Платежей пока нет", "Hozircha toʻlovlar yoʻq", "No payments yet")}</td>
              </tr>
            ) : (
              payments.map((p) => {
                const [tone, label] = paymentStatus(p.status, L);
                return (
                  <tr key={p.id}>
                    <td className="whitespace-nowrap">{dateTime(p.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
                    <td>{packageName(p.package_code, p.credits, L)}</td>
                    <td className="tabular whitespace-nowrap">{formatSum(p.amount, locale)} {sum}</td>
                    <td>{p.provider === "payme" ? "Payme" : "Click"}</td>
                    <td><Status tone={tone}>{label}</Status></td>
                    <td className="text-right">
                      {p.status === "paid" ? (
                        <Link href={`/account/payments/${p.id}`} className="link">{L("Чек", "Chek", "Receipt")}</Link>
                      ) : p.status === "pending" ? (
                        <Link href={`/pay/${p.id}`} className="link">{L("Оплатить", "Toʻlash", "Pay")}</Link>
                      ) : null}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
