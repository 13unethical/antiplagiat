"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { Notice, PageHeader, Status, Tabs } from "../../ui";

interface Lead {
  id: string;
  kind: "university" | "school" | "business" | "api" | "contact";
  telegram: string;
  inn: string;
  user_id: string | null;
  teachers_count: number | null;
  students_count: number | null;
  works_per_month: number | null;
  org_name: string;
  contact_name: string;
  phone: string;
  email: string;
  message: string;
  status: "new" | "in_progress" | "done" | "rejected";
  note: string;
  has_account: boolean;
  created_at: string;
}

type Kind = "org" | "api" | "contact";

export default function LeadsPage() {
  const { L, dateTime } = useT();
  const [kind, setKind] = useState<Kind>("org");
  const [items, setItems] = useState<Lead[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  async function load() {
    const r = await apiFetch<{ items: Lead[]; new_counts: Record<string, number> }>(`/api/v1/admin/leads?kind=${kind}`);
    setItems(r.items);
    setCounts(r.new_counts);
  }

  useEffect(() => {
    load().catch(() => setMsg({ kind: "err", text: L("Не удалось загрузить", "Yuklab boʻlmadi", "Couldn’t load") }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind]);

  async function setStatus(l: Lead, status: Lead["status"]) {
    try {
      await apiFetch(`/api/v1/admin/leads/${l.id}`, { method: "PATCH", body: JSON.stringify({ status }) });
      if (l.kind === "api" && status === "done") {
        setMsg({ kind: "ok", text: L("Ключ одобрен — разработчик выпустит его в кабинете", "Kalit tasdiqlandi — dasturchi uni kabinetda chiqaradi", "Key approved; the developer can now issue it from their dashboard") });
      }
      await load();
    } catch {
      setMsg({ kind: "err", text: L("Не удалось сохранить", "Saqlab boʻlmadi", "Couldn’t save") });
    }
  }

  async function topup(l: Lead) {
    const raw = window.prompt(L("Сумма пополнения API-баланса, сум", "API balansini toʻldirish summasi, soʻm", "API balance top-up, UZS"), "100000");
    const amount = Number((raw ?? "").replace(/\s/g, ""));
    if (!l.user_id || !raw || !Number.isFinite(amount) || amount === 0) return;
    try {
      const r = await apiFetch<{ api_balance_sum: number }>(`/api/v1/admin/developers/${l.user_id}/api-balance`, {
        method: "POST",
        body: JSON.stringify({ amount_sum: Math.round(amount), note: "invoice" }),
      });
      setMsg({ kind: "ok", text: `${L("Баланс", "Balans", "Balance")}: ${r.api_balance_sum.toLocaleString("ru-RU")} ${L("сум", "soʻm", "UZS")}` });
    } catch {
      setMsg({ kind: "err", text: L("Не удалось пополнить", "Toʻldirib boʻlmadi", "Couldn’t top up") });
    }
  }

  const tone = { new: "blue", in_progress: "amber", done: "green", rejected: "gray" } as const;
  const statusLabel = (s: Lead["status"]) =>
    ({
      new: L("Новая", "Yangi", "New"),
      in_progress: L("В работе", "Jarayonda", "In progress"),
      done: kind === "api" ? L("Одобрена", "Tasdiqlangan", "Approved") : L("Закрыта", "Yopilgan", "Closed"),
      rejected: L("Отклонена", "Rad etilgan", "Rejected"),
    })[s];
  const orgNew = (counts.university ?? 0) + (counts.school ?? 0) + (counts.business ?? 0);
  const badge = (n: number) => (n ? ` · ${n}` : "");

  return (
    <>
      <PageHeader title={L("Заявки", "Arizalar", "Requests")} />
      <Tabs<Kind>
        value={kind}
        onChange={setKind}
        options={[
          ["org", L("Вузы и школы", "OTM va maktablar", "Universities and schools") + badge(orgNew)],
          ["api", L("API-ключи", "API kalitlari", "API keys") + badge(counts.api ?? 0)],
          ["contact", L("Контакты", "Aloqa", "Contact form") + badge(counts.contact ?? 0)],
        ]}
      />
      {msg && <Notice kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      <div className="overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>{L("Дата", "Sana", "Date")}</th>
              <th>{kind === "api" ? L("Компания", "Kompaniya", "Company") : L("Организация", "Tashkilot", "Organisation")}</th>
              <th>{L("Контакт", "Aloqa", "Contact")}</th>
              <th>{L("Сообщение", "Xabar", "Message")}</th>
              <th>{L("Статус", "Holat", "Status")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr><td colSpan={6} className="table-empty">{L("Заявок нет", "Arizalar yoʻq", "No requests")}</td></tr>
            ) : (
              items.map((l) => (
                <tr key={l.id}>
                  <td className="whitespace-nowrap">{dateTime(l.created_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
                  <td>
                    <span className="block font-medium">{l.org_name || "—"}</span>
                    {l.inn && <span className="block text-xs text-gray-500">{L("ИНН", "STIR", "INN")} {l.inn}</span>}
                    {kind === "org" && (
                      <span className="block text-xs text-gray-500">
                        {l.kind === "school" ? L("Школа", "Maktab", "School") : l.kind === "business" ? L("Бизнес", "Biznes", "Business") : L("Вуз", "OTM", "University")}
                        {l.has_account ? ` · ${L("зарегистрирован", "roʻyxatdan oʻtgan", "has an account")}` : ""}
                      </span>
                    )}
                  </td>
                  <td>
                    <span className="block">{l.contact_name}</span>
                    <span className="block text-xs text-gray-500">{[l.phone, l.telegram ? `@${l.telegram}` : "", l.email].filter(Boolean).join(" · ")}</span>
                  </td>
                  <td className="max-w-[320px] text-gray-600">
                    {[
                      l.teachers_count != null ? `${L("преп.", "oʻq.", "teachers")}: ${l.teachers_count}` : "",
                      l.students_count != null ? `${L("студ./учен.", "talaba/oʻq.", "students")}: ${l.students_count}` : "",
                      l.works_per_month != null ? `${L("работ/мес", "ish/oy", "papers/mo")}: ${l.works_per_month}` : "",
                    ].filter(Boolean).join(" · ") && (
                      <span className="block text-xs text-gray-500 mb-0.5">
                        {[
                          l.teachers_count != null ? `${L("преп.", "oʻq.", "teachers")}: ${l.teachers_count}` : "",
                          l.students_count != null ? `${L("студ./учен.", "talaba/oʻq.", "students")}: ${l.students_count}` : "",
                          l.works_per_month != null ? `${L("работ/мес", "ish/oy", "papers/mo")}: ${l.works_per_month}` : "",
                        ].filter(Boolean).join(" · ")}
                      </span>
                    )}
                    {l.message || "—"}
                  </td>
                  <td><Status tone={tone[l.status]}>{statusLabel(l.status)}</Status></td>
                  <td className="text-right whitespace-nowrap space-x-3">
                    {l.status === "new" && (
                      <button type="button" className="link" onClick={() => setStatus(l, "in_progress")}>{L("В работу", "Ishga", "Start")}</button>
                    )}
                    {l.status !== "done" && (
                      <button type="button" className="link" onClick={() => setStatus(l, "done")}>
                        {kind === "api" ? L("Одобрить ключ", "Kalitni tasdiqlash", "Approve key") : L("Закрыть", "Yopish", "Close")}
                      </button>
                    )}
                    {kind === "api" && l.status === "done" && l.user_id && (
                      <button type="button" className="link" onClick={() => topup(l)}>{L("Пополнить баланс", "Balansni toʻldirish", "Top up balance")}</button>
                    )}
                    {l.status !== "rejected" && l.status !== "done" && (
                      <button type="button" className="link-danger" onClick={() => setStatus(l, "rejected")}>{L("Отклонить", "Rad etish", "Reject")}</button>
                    )}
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
