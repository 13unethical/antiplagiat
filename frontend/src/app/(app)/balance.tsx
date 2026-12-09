"use client";

import Link from "next/link";
import type { BillingSummary } from "@/lib/billing";
import { ruChecks } from "@/lib/billing";
import { useT } from "@/lib/i18n";

/** Баланс проверок / недельная квота преподавателя — сайдбар новой проверки. */
export function BalancePanel({ summary }: { summary: BillingSummary }) {
  const { L, num, date } = useT();
  const tq = summary.teacher;
  return (
    <div className="border-t pt-5 space-y-4">
      {tq && (
        <div>
          <div className="flex items-baseline justify-between text-sm tabular">
            <span className="text-gray-600">{L("Бесплатно на этой неделе", "Shu hafta bepul", "Free this week")}</span>
            <span className="font-medium">
              {num(tq.week_used)} <span className="text-gray-500 font-normal">/ {num(tq.week_limit)}</span>
            </span>
          </div>
          <div className="mt-2 h-1 rounded-full bg-gray-200 overflow-hidden">
            <div
              className={`h-full rounded-full ${tq.week_used >= tq.week_limit ? "bg-red-600" : "bg-blue-600"}`}
              style={{ width: `${Math.min(100, (tq.week_used / Math.max(1, tq.week_limit)) * 100)}%` }}
            />
          </div>
          <p className="mt-2 text-xs text-gray-500">
            {L("Обновится", "Yangilanadi", "Resets on")} {date(tq.week_resets_at, { weekday: "long", day: "numeric", month: "long" })}
          </p>
        </div>
      )}
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-gray-600">{L("Купленные проверки", "Sotib olingan tekshiruvlar", "Purchased checks")}</span>
        <span className="font-medium tabular">
          {num(summary.balance)} {L(ruChecks(summary.balance), "ta", "")}
        </span>
      </div>
      <p className="text-xs text-gray-500">
        {L(
          `До ${num(summary.limits.words_per_credit)} слов — 1 проверка, больше — ${summary.limits.max_credits_per_check}.`,
          `${num(summary.limits.words_per_credit)} soʻzgacha — 1 tekshiruv, koʻproq — ${summary.limits.max_credits_per_check}.`,
          `Up to ${num(summary.limits.words_per_credit)} words uses 1 check; more uses ${summary.limits.max_credits_per_check}.`,
        )}{" "}
        <Link href="/account/buy" className="link">{L("Купить", "Sotib olish", "Buy")}</Link>
      </p>
    </div>
  );
}
