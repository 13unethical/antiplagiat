"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { useT } from "@/lib/i18n";
import { Notice, PageHeader, Status, Tabs } from "../../ui";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface Row {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  status: "none" | "pending" | "verified" | "rejected";
  method: string | null;
  verification_email: string | null;
  note: string | null;
  has_document: boolean;
  submitted_at: string | null;
  verified_at: string | null;
  created_at: string;
}

type Filter = "pending" | "verified" | "rejected" | "all";

export default function VerificationsPage() {
  const { L, dateTime } = useT();
  const [filter, setFilter] = useState<Filter>("pending");
  const [rows, setRows] = useState<Row[]>([]);
  const [open, setOpen] = useState<Row | null>(null);
  const [docUrl, setDocUrl] = useState<{ url: string; type: string } | null>(null);
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setRows(await apiFetch<Row[]>(`/api/v1/admin/verifications?status=${filter}`));
  }

  useEffect(() => {
    load().catch(() => setMsg({ kind: "err", text: L("Не удалось загрузить", "Yuklab boʻlmadi", "Couldn’t load") }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);

  async function openRow(r: Row) {
    setOpen(r);
    setReason("");
    if (docUrl) URL.revokeObjectURL(docUrl.url);
    setDocUrl(null);
    if (!r.has_document) return;
    if (DEMO) {
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400"><rect width="640" height="400" rx="16" fill="#f2f3fc" stroke="#5460cc" stroke-width="4"/><text x="40" y="80" font-family="sans-serif" font-size="24" fill="#17181b">Служебное удостоверение</text><text x="40" y="130" font-family="sans-serif" font-size="18" fill="#4b4d54">${r.full_name}</text><text x="40" y="170" font-family="sans-serif" font-size="16" fill="#62646c">демо-документ</text></svg>`;
      setDocUrl({ url: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`, type: "image/svg+xml" });
      return;
    }
    const res = await fetch(`${BASE_URL}/api/v1/admin/verifications/${r.id}/document`, {
      headers: { Authorization: `Bearer ${localStorage.getItem("access_token")}` },
    });
    if (res.ok) {
      const blob = await res.blob();
      setDocUrl({ url: URL.createObjectURL(blob), type: blob.type });
    }
  }

  async function decide(approve: boolean) {
    if (!open) return;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/admin/verifications/${open.id}/${approve ? "approve" : "reject"}`, {
        method: "POST",
        body: approve ? undefined : JSON.stringify({ reason }),
      });
      setMsg({
        kind: "ok",
        text: approve
          ? L(`${open.full_name}: подтверждён, письмо отправлено`, `${open.full_name}: tasdiqlandi, xat yuborildi`, `${open.full_name} approved; email sent`)
          : L(`${open.full_name}: отклонён, письмо отправлено`, `${open.full_name}: rad etildi, xat yuborildi`, `${open.full_name} rejected; email sent`),
      });
      setOpen(null);
      await load();
    } catch {
      setMsg({ kind: "err", text: L("Не удалось сохранить решение", "Qarorni saqlab boʻlmadi", "Couldn’t save the decision") });
    } finally {
      setBusy(false);
    }
  }

  const tone = { pending: "amber", verified: "green", rejected: "red", none: "gray" } as const;
  const label = (s: Row["status"]) =>
    ({
      pending: L("На проверке", "Tekshiruvda", "Pending"),
      verified: L("Подтверждён", "Tasdiqlangan", "Verified"),
      rejected: L("Отклонён", "Rad etilgan", "Rejected"),
      none: L("Не подтверждён", "Tasdiqlanmagan", "Not verified"),
    })[s];
  const method = (m: string | null) =>
    m === "email" ? L("почта вуза", "OTM pochtasi", "university email")
    : m === "invite" ? L("приглашение", "taklif", "invitation")
    : m === "document" ? L("документ", "hujjat", "document")
    : m === "admin" ? L("вручную", "qoʻlda", "manual") : "—";

  return (
    <>
      <PageHeader title={L("Подтверждение преподавателей", "Oʻqituvchilarni tasdiqlash", "Teacher verification")} />
      <Tabs<Filter>
        value={filter}
        onChange={setFilter}
        options={[
          ["pending", L("Очередь", "Navbat", "Queue")],
          ["verified", L("Подтверждённые", "Tasdiqlanganlar", "Verified")],
          ["rejected", L("Отклонённые", "Rad etilganlar", "Rejected")],
          ["all", L("Все", "Barchasi", "All")],
        ]}
      />
      {msg && <Notice kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      <div className={open ? "lg:grid lg:grid-cols-[minmax(0,1fr)_400px]" : ""}>
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>{L("Преподаватель", "Oʻqituvchi", "Teacher")}</th>
                <th>{L("Контакт", "Aloqa", "Contact")}</th>
                <th>{L("Способ", "Usul", "Method")}</th>
                <th>{L("Отправлен", "Yuborilgan", "Submitted")}</th>
                <th>{L("Статус", "Holat", "Status")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr><td colSpan={5} className="table-empty">{L("Пусто", "Boʻsh", "Nothing here")}</td></tr>
              ) : (
                rows.map((r) => (
                  <tr key={r.id} onClick={() => openRow(r)} className={`cursor-pointer ${open?.id === r.id ? "bg-blue-50" : ""}`}>
                    <td className="font-medium">{r.full_name}</td>
                    <td className="text-gray-600">{r.email ?? r.phone ?? "—"}</td>
                    <td>{method(r.method)}</td>
                    <td className="whitespace-nowrap">{r.submitted_at ? dateTime(r.submitted_at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—"}</td>
                    <td><Status tone={tone[r.status]}>{label(r.status)}</Status></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {open && (
          <aside className="border-t lg:border-t-0 lg:border-l px-4 md:px-6 py-5 space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-base font-semibold">{open.full_name}</p>
                <p className="text-sm text-gray-500">{[open.email, open.phone].filter(Boolean).join(" · ")}</p>
              </div>
              <button type="button" className="link" onClick={() => setOpen(null)}>{L("Закрыть", "Yopish", "Close")}</button>
            </div>
            {open.note && (
              <p className="text-sm bg-gray-50 rounded-lg px-3 py-2">
                <span className="text-xs text-gray-500 block">{open.status === "rejected" ? L("Причина отказа", "Rad etish sababi", "Rejection reason") : L("Комментарий", "Izoh", "Comment")}</span>
                {open.note}
              </p>
            )}
            {open.has_document ? (
              docUrl ? (
                docUrl.type.startsWith("image/") ? (
                  <a href={docUrl.url} target="_blank" rel="noreferrer">
                    <img src={docUrl.url} alt={L("Документ преподавателя", "Oʻqituvchi hujjati", "Teacher’s document")} className="w-full rounded-lg border" />
                  </a>
                ) : (
                  <a href={docUrl.url} target="_blank" rel="noreferrer" className="btn btn-secondary">{L("Открыть документ (PDF)", "Hujjatni ochish (PDF)", "Open document (PDF)")}</a>
                )
              ) : (
                <p className="text-sm text-gray-500">{L("Загрузка документа…", "Hujjat yuklanmoqda…", "Loading document…")}</p>
              )
            ) : (
              <p className="text-sm text-gray-500">
                {open.method === "email" && open.verification_email
                  ? L(`Почта вуза: ${open.verification_email}`, `OTM pochtasi: ${open.verification_email}`, `University email: ${open.verification_email}`)
                  : L("Документа нет", "Hujjat yoʻq", "No document")}
              </p>
            )}
            {open.status !== "verified" && (
              <div className="space-y-2 pt-2 border-t">
                <button type="button" className="btn btn-primary w-full h-9" disabled={busy} onClick={() => decide(true)}>
                  {L("Подтвердить", "Tasdiqlash", "Approve")}
                </button>
                <textarea
                  className="field min-h-20"
                  placeholder={L("Причина отказа — уйдёт пользователю в письме", "Rad etish sababi — foydalanuvchiga xatda yuboriladi", "Rejection reason, sent to the user by email")}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
                <button type="button" className="btn btn-secondary w-full h-9 !text-red-700" disabled={busy || !reason.trim()} onClick={() => decide(false)}>
                  {L("Отклонить", "Rad etish", "Reject")}
                </button>
              </div>
            )}
          </aside>
        )}
      </div>
    </>
  );
}
