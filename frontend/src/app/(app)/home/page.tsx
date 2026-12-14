"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { getUser } from "@/lib/auth";
import { getSummary, type BillingSummary } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { PageHeader, Ring } from "../ui";
import { QuickAiCheck } from "../quick-ai";

interface RecentCheck {
  id: string;
  filename: string;
  work_title: string | null;
  status: "pending" | "processing" | "done" | "failed";
  similarity_percent: number | null;
  ai_percent: number | null;
  created_at: string;
}

interface MyStats {
  checks_this_month: number;
  quota_limit: number | null;
  personal_quota: number | null;
}

export default function HomePage() {
  const { L, num, date, pctHeadline } = useT();
  const user = getUser();
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [stats, setStats] = useState<MyStats | null>(null);
  const [recent, setRecent] = useState<RecentCheck[]>([]);

  useEffect(() => {
    getSummary().then(setSummary).catch(() => {});
    if (user?.role === "teacher") apiFetch<MyStats>("/api/v1/auth/me/stats").then(setStats).catch(() => {});
    apiFetch<RecentCheck[]>("/api/v1/checks")
      .then((c) => setRecent(c.slice(0, 5)))
      .catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const items: { label: string; value: React.ReactNode; note?: React.ReactNode }[] = [];
  if (summary?.teacher) {
    items.push({
      label: L("Бесплатно на этой неделе", "Shu hafta bepul", "Free this week"),
      value: `${summary.teacher.week_used} / ${summary.teacher.week_limit}`,
      note: L("обновляется в понедельник", "dushanba kuni yangilanadi", "resets on Monday"),
    });
  }
  if (stats && !summary?.teacher) {
    items.push({
      label: L("Проверок в этом месяце", "Bu oydagi tekshiruvlar", "Checks this month"),
      value: stats.quota_limit ? `${stats.checks_this_month} / ${stats.quota_limit}` : stats.checks_this_month,
    });
  }
  if (summary && !user?.org_id) {
    items.push({
      label: L("Баланс проверок", "Tekshiruvlar balansi", "Check balance"),
      value: num(summary.balance),
      note: <Link href="/account" className="link">{L("Пополнить", "Toʻldirish", "Top up")}</Link>,
    });
  }

  return (
    <>
      <PageHeader title={L("Главная", "Bosh sahifa", "Home")}>
        <Link href="/checks/new" className="btn btn-primary">
          {L("Новая проверка", "Yangi tekshiruv", "New check")}
        </Link>
      </PageHeader>

      {items.length > 0 && (
        <dl className="flex flex-col sm:flex-row border-b tabular divide-y sm:divide-y-0 sm:divide-x">
          {items.map((it) => (
            <div key={it.label} className="flex-1 bg-surface px-4 md:px-6 py-4">
              <dt className="text-xs text-gray-500">{it.label}</dt>
              <dd className="mt-1.5 text-2xl font-semibold tracking-tight">{it.value}</dd>
              {it.note && <dd className="mt-0.5 text-xs text-gray-500">{it.note}</dd>}
            </div>
          ))}
        </dl>
      )}

      {user && !user.org_id && user.verification_status !== "verified" && (user.role === "user" || user.role === "teacher") && (
        <div className="mx-4 md:mx-6 mt-6 rounded-[16px] bg-blue-50 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-blue-900">
            {user.verification_status === "pending" ? (
              <span className="font-medium">{L("Документ на проверке — ответим в течение 1–2 дней.", "Hujjat tekshirilmoqda — 1–2 kun ichida javob beramiz.", "Your document is under review. We’ll reply within 1–2 days.")}</span>
            ) : (
              <>
                <span className="font-medium">{L("Вы преподаватель?", "Siz oʻqituvchimisiz?", "Are you a teacher?")}</span>{" "}
                {L("Получите 10 бесплатных проверок в неделю.", "Haftasiga 10 ta bepul tekshiruv oling.", "Get 10 free checks a week.")}
              </>
            )}
          </p>
          <Link href="/teacher" className="btn btn-primary h-9 px-4">
            {user.verification_status === "pending" ? L("Статус заявки", "Ariza holati", "Request status") : L("Подтвердить статус", "Maqomni tasdiqlash", "Verify status")}
          </Link>
        </div>
      )}

      <div className="px-4 md:px-6 py-6 border-b grid gap-3 max-w-4xl">
        <div>
          <h2 className="text-base font-semibold">{L("Быстрая проверка ИИ", "Tezkor SI tekshiruvi", "Quick AI check")}</h2>
          <p className="text-sm text-gray-600 mt-0.5">
            {L(
              "Вставьте текст — сразу увидите процент ИИ и подсветку. Кредиты не списываются.",
              "Matnni joylashtiring — SI foizi va belgilangan joylar darhol koʻrinadi. Kreditlar yechilmaydi.",
              "Paste text to see the AI percentage and highlights instantly. No credits are spent.",
            )}
          </p>
        </div>
        <QuickAiCheck />
      </div>

      <div className="px-4 md:px-6 py-6">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-base font-semibold">{L("Последние проверки", "Soʻnggi tekshiruvlar", "Recent checks")}</h2>
          <Link href="/checks" className="link text-sm">{L("Вся история", "Butun tarix", "Full history")}</Link>
        </div>
        {recent.length === 0 ? (
          <p className="text-sm text-gray-500">
            {L("Пока нет проверок.", "Hozircha tekshiruvlar yoʻq.", "No checks yet.")}{" "}
            <Link href="/checks/new" className="link">{L("Создать первую", "Birinchisini yaratish", "Create the first one")}</Link>
          </p>
        ) : (
          <ul className="border rounded-xl divide-y">
            {recent.map((c) => (
              <li key={c.id}>
                <Link href={`/checks/${c.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-gray-50 text-sm">
                  <span className="flex-1 min-w-0 truncate">{c.work_title || c.filename}</span>
                  <span className="text-xs text-gray-500 tabular shrink-0">{date(c.created_at)}</span>
                  {c.status === "done" ? (
                    <span className="flex items-center gap-3 tabular shrink-0">
                      <span className="flex items-center gap-1.5">
                        <Ring value={c.similarity_percent ?? 0} />
                        {pctHeadline(c.similarity_percent ?? 0)}%
                      </span>
                      <span className="text-gray-500 w-14 text-right">
                        {L("ИИ", "SI", "AI")} {c.ai_percent != null ? `${pctHeadline(c.ai_percent)}%` : "—"}
                      </span>
                    </span>
                  ) : (
                    <span className="text-xs text-gray-500 shrink-0">
                      {c.status === "failed" ? L("Ошибка", "Xato", "Failed") : L("Обработка…", "Jarayonda…", "Processing…")}
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
