"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { packageName } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { formatSum, langLabel } from "@/lib/public";
import { Notice, PageHeader, Stats } from "../../ui";

interface Retention {
  cohort: number;
  retained: number;
  rate: number | null;
}

interface Analytics {
  days: number;
  demo: { checks: number; devices: number; by_day: { date: string; count: number }[]; by_language: { language: string; count: number }[] };
  registrations: Record<string, number>;
  teachers: { verified_total: number; verified_in_period: number; pending: number; by_method: Record<string, number> };
  purchases: { package_code: string; count: number; revenue: number }[];
  conversion: {
    demo_devices: number;
    registered_devices: number;
    paid_devices: number;
    demo_to_registration: number | null;
    demo_to_payment: number | null;
  };
  teacher_retention: { week2: Retention; week4: Retention };
}

function Bar({ label, value, max, note }: { label: string; value: number; max: number; note?: string }) {
  return (
    <li className="grid grid-cols-[minmax(0,160px)_1fr_auto] items-center gap-3 text-sm">
      <span className="truncate text-gray-700">{label}</span>
      <span className="h-2 rounded-full bg-gray-100 overflow-hidden">
        <span className="block h-full bg-blue-500 rounded-full" style={{ width: `${max ? Math.max(2, (value / max) * 100) : 0}%` }} />
      </span>
      <span className="tabular text-right text-gray-900">{note ?? value}</span>
    </li>
  );
}

export default function AnalyticsPage() {
  const { L, num, locale, date } = useT();
  const [days, setDays] = useState(30);
  const [a, setA] = useState<Analytics | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    apiFetch<Analytics>(`/api/v1/admin/analytics?days=${days}`).then(setA).catch(() => setError(true));
  }, [days]);

  const pct = (v: number | null) => (v == null ? "—" : `${v.toLocaleString(locale)}%`);
  const typeLabel: Record<string, string> = {
    individual: L("Самопроверка", "Oʻzini tekshirish", "Self-check"),
    teacher: L("Преподаватели", "Oʻqituvchilar", "Teachers"),
    org: L("Организации", "Tashkilotlar", "Organisations"),
    developer: L("Разработчики API", "API dasturchilari", "API developers"),
  };
  const regTotal = a ? Object.values(a.registrations).reduce((s, n) => s + n, 0) : 0;

  return (
    <>
      <PageHeader title={L("Аналитика", "Analitika", "Analytics")}>
        <select className="field !w-auto" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label={L("Период", "Davr", "Period")}>
          {[7, 30, 90, 365].map((d) => (
            <option key={d} value={d}>{L(`${d} дней`, `${d} kun`, `${d} days`)}</option>
          ))}
        </select>
      </PageHeader>
      {error && <Notice kind="err">{L("Не удалось загрузить", "Yuklab boʻlmadi", "Couldn’t load")}</Notice>}
      {a && (
        <>
          <Stats
            items={[
              { label: L("Демо-проверки", "Demo tekshiruvlar", "Demo checks"), value: num(a.demo.checks), note: L(`${num(a.demo.devices)} устройств`, `${num(a.demo.devices)} qurilma`, `${num(a.demo.devices)} devices`) },
              { label: L("Регистрации", "Roʻyxatdan oʻtishlar", "Sign-ups"), value: num(regTotal) },
              { label: L("Подтверждённые преподаватели", "Tasdiqlangan oʻqituvchilar", "Verified teachers"), value: num(a.teachers.verified_total), note: L(`+${a.teachers.verified_in_period} за период · ${a.teachers.pending} ждут`, `davrda +${a.teachers.verified_in_period} · ${a.teachers.pending} kutmoqda`, `+${a.teachers.verified_in_period} this period · ${a.teachers.pending} pending`) },
              { label: L("Конверсия демо → оплата", "Demo → toʻlov konversiyasi", "Demo → payment"), value: pct(a.conversion.demo_to_payment), note: L(`→ регистрация ${pct(a.conversion.demo_to_registration)}`, `→ roʻyxatdan oʻtish ${pct(a.conversion.demo_to_registration)}`, `→ sign-up ${pct(a.conversion.demo_to_registration)}`) },
            ]}
          />
          <div className="grid lg:grid-cols-2 border-b">
            <section className="px-4 md:px-6 py-5 lg:border-r border-b">
              <h2 className="text-sm font-semibold mb-4">{L("Демо-проверки по дням", "Kunlar boʻyicha demo tekshiruvlar", "Demo checks by day")}</h2>
              {a.demo.by_day.length === 0 ? (
                <p className="text-sm text-gray-500">{L("Нет данных", "Maʼlumot yoʻq", "No data")}</p>
              ) : (
                <ul className="space-y-2">
                  {a.demo.by_day.slice(-14).map((d) => (
                    <Bar key={d.date} label={date(d.date, { day: "numeric", month: "short" })} value={d.count} max={Math.max(...a.demo.by_day.map((x) => x.count))} />
                  ))}
                </ul>
              )}
            </section>
            <section className="px-4 md:px-6 py-5 border-b">
              <h2 className="text-sm font-semibold mb-4">{L("Регистрации по типам", "Turlar boʻyicha roʻyxatdan oʻtish", "Sign-ups by type")}</h2>
              <ul className="space-y-2">
                {Object.keys(typeLabel).map((k) => (
                  <Bar key={k} label={typeLabel[k]} value={a.registrations[k] ?? 0} max={Math.max(1, ...Object.values(a.registrations))} />
                ))}
              </ul>
              <h2 className="text-sm font-semibold mt-6 mb-4">{L("Язык демо-текстов", "Demo matnlar tili", "Demo text language")}</h2>
              <ul className="space-y-2">
                {a.demo.by_language.map((l) => (
                  <Bar key={l.language} label={langLabel(l.language, L)} value={l.count} max={Math.max(...a.demo.by_language.map((x) => x.count))} />
                ))}
              </ul>
            </section>
            <section className="px-4 md:px-6 py-5 lg:border-r">
              <h2 className="text-sm font-semibold mb-4">{L("Покупки по пакетам", "Paketlar boʻyicha xaridlar", "Purchases by package")}</h2>
              {a.purchases.length === 0 ? (
                <p className="text-sm text-gray-500">{L("Покупок нет", "Xaridlar yoʻq", "No purchases")}</p>
              ) : (
                <ul className="space-y-2">
                  {a.purchases.map((p) => (
                    <Bar
                      key={p.package_code}
                      label={packageName(p.package_code, p.package_code === "single" ? 1 : p.package_code === "pack10" ? 10 : 100, L)}
                      value={p.count}
                      max={Math.max(...a.purchases.map((x) => x.count))}
                      note={`${num(p.count)} · ${formatSum(p.revenue, locale)} ${L("сум", "soʻm", "UZS")}`}
                    />
                  ))}
                </ul>
              )}
            </section>
            <section className="px-4 md:px-6 py-5">
              <h2 className="text-sm font-semibold mb-4">{L("Удержание преподавателей", "Oʻqituvchilarni ushlab qolish", "Teacher retention")}</h2>
              <dl className="grid grid-cols-2 gap-4">
                {(["week2", "week4"] as const).map((w) => {
                  const r = a.teacher_retention[w];
                  return (
                    <div key={w} className="border rounded-xl p-4">
                      <dt className="text-xs text-gray-500">{w === "week2" ? L("2-я неделя", "2-hafta", "Week 2") : L("4-я неделя", "4-hafta", "Week 4")}</dt>
                      <dd className="mt-1 text-2xl font-semibold tabular">{pct(r.rate)}</dd>
                      <dd className="text-xs text-gray-500">{L(`${r.retained} из ${r.cohort}`, `${r.cohort} tadan ${r.retained}`, `${r.retained} of ${r.cohort}`)}</dd>
                    </div>
                  );
                })}
              </dl>
              <p className="mt-3 text-xs text-gray-500">
                {L(
                  "Доля преподавателей, сделавших хотя бы одну проверку на 2-й (дни 7–13) и 4-й (дни 21–27) неделе после регистрации.",
                  "Roʻyxatdan oʻtgandan keyin 2-hafta (7–13 kun) va 4-hafta (21–27 kun) davomida kamida bitta tekshiruv qilgan oʻqituvchilar ulushi.",
                  "Share of teachers who ran at least one check in week 2 (days 7–13) and week 4 (days 21–27) after signing up.",
                )}
              </p>
            </section>
          </div>
        </>
      )}
    </>
  );
}
