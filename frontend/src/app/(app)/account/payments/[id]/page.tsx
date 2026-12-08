"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { packageName, paymentStatus, type Payment } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { formatSum } from "@/lib/public";
import { Logo, Notice, PageHeader, Status } from "../../../ui";

export default function ReceiptPage({ params }: { params: { id: string } }) {
  const { L, dateTime, locale } = useT();
  const [p, setP] = useState<Payment | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    apiFetch<Payment>(`/api/v1/billing/payments/${params.id}`).then(setP).catch(() => setError(true));
  }, [params.id]);

  const sum = L("сум", "soʻm", "UZS");
  const rows: [string, React.ReactNode][] = p
    ? [
        [L("Номер чека", "Chek raqami", "Receipt no."), p.receipt_no ?? "—"],
        [L("Дата оплаты", "Toʻlov sanasi", "Paid on"), p.paid_at ? dateTime(p.paid_at) : "—"],
        [L("Плательщик", "Toʻlovchi", "Payer"), p.payer ?? "—"],
        [L("Услуга", "Xizmat", "Service"), `Markly — ${packageName(p.package_code, p.credits, L)}`],
        [L("Способ оплаты", "Toʻlov usuli", "Payment method"), p.provider === "payme" ? "Payme" : "Click"],
        [L("Сумма", "Summa", "Amount"), <b key="a" className="tabular">{formatSum(p.amount, locale)} {sum}</b>],
      ]
    : [];

  return (
    <>
      <PageHeader title={L("Чек", "Chek", "Receipt")}>
        <button type="button" className="btn btn-secondary" onClick={() => window.print()}>{L("Печать", "Chop etish", "Print")}</button>
      </PageHeader>
      {error && <Notice kind="err">{L("Платёж не найден", "Toʻlov topilmadi", "Payment not found")}</Notice>}
      {p && (
        <div className="px-4 md:px-6 py-6">
          <div className="max-w-md border rounded-2xl p-6 bg-surface print:border-0">
            <div className="flex items-center justify-between">
              <Logo className="h-6" />
              {(() => {
                const [tone, label] = paymentStatus(p.status, L);
                return <Status tone={tone}>{label}</Status>;
              })()}
            </div>
            <dl className="mt-6 divide-y">
              {rows.map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4 py-2.5 text-sm">
                  <dt className="text-gray-500">{k}</dt>
                  <dd className="text-right">{v}</dd>
                </div>
              ))}
            </dl>
            {p.payments_mode === "mock" && (
              <p className="mt-4 text-xs text-gray-500">{L("Тестовый платёж — не является фискальным чеком.", "Test toʻlovi — fiskal chek emas.", "Test payment, not a fiscal receipt.")}</p>
            )}
          </div>
          <Link href="/account" className="link inline-block mt-4 print:hidden">← {L("Баланс и оплаты", "Balans va toʻlovlar", "Balance and payments")}</Link>
        </div>
      )}
    </>
  );
}
