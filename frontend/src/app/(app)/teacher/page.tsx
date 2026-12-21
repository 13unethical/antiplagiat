"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiFetch, ApiError } from "@/lib/api";
import { getUser, refreshMe, type AuthUser } from "@/lib/auth";
import type { TeacherUsage } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { Notice, PageHeader, Status } from "../ui";

interface TeacherStatus {
  verification: {
    status: "none" | "pending" | "verified" | "rejected";
    method: string | null;
    email: string | null;
    note: string | null;
    submitted_at: string | null;
    verified_at: string | null;
  };
  usage: TeacherUsage;
  domains: string[];
  invites_limit: number;
  invites: { id: string; email: string | null; url: string; used: boolean; used_by_name: string | null; created_at: string }[];
}

export default function TeacherPage() {
  const { L, num, date } = useT();
  const [data, setData] = useState<TeacherStatus | null>(null);
  const [me, setMe] = useState<AuthUser | null>(null);
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");

  const [uniEmail, setUniEmail] = useState("");
  const [codeInfo, setCodeInfo] = useState<{ dev_code?: string } | null>(null);
  const [code, setCode] = useState("");
  const [docNote, setDocNote] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    const s = await apiFetch<TeacherStatus>("/api/v1/teacher/status");
    setData(s);
    // Обновим сохранённого пользователя — от статуса зависит меню и доступ к проверкам
    const u = getUser();
    if (u && u.verification_status !== s.verification.status) {
      const next = { ...u, verification_status: s.verification.status };
      localStorage.setItem("user", JSON.stringify(next));
      setMe(next);
      refreshMe().then((m) => m && setMe(m));
    }
  }

  useEffect(() => {
    setMe(getUser());
    load().catch(() => setError(L("Не удалось загрузить статус", "Maqomni yuklab boʻlmadi", "Couldn’t load your status")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function errText(e: unknown) {
    const c = e instanceof ApiError ? e.message : "";
    const map: Record<string, string> = {
      domain_not_allowed: L("Этот домен не в списке вузов. Подтвердите статус документом.", "Bu domen OTMlar roʻyxatida yoʻq. Maqomni hujjat bilan tasdiqlang.", "This domain isn’t on our university list. Please verify with a document instead."),
      otp_wrong: L("Неверный код.", "Kod notoʻgʻri.", "That code is wrong."),
      otp_expired: L("Код устарел — запросите новый.", "Kod eskirgan — yangisini soʻrang.", "The code has expired. Request a new one."),
      unsupported_file: L("Нужен JPG, PNG или PDF.", "JPG, PNG yoki PDF kerak.", "Please use JPG, PNG or PDF."),
      file_too_large: L("Файл слишком большой.", "Fayl juda katta.", "The file is too large."),
      invites_limit: L("Лимит приглашений исчерпан.", "Takliflar limiti tugadi.", "You’ve used all your invitations."),
    };
    return map[c] ?? L("Не получилось. Попробуйте ещё раз.", "Boʻlmadi. Qayta urining.", "Something went wrong. Please try again.");
  }

  async function act(fn: () => Promise<unknown>, success?: string) {
    setBusy(true);
    setError("");
    setOk("");
    try {
      await fn();
      if (success) setOk(success);
      await load();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  }

  const v = data?.verification;
  const statusView: Record<string, ["green" | "amber" | "red" | "gray", string]> = {
    verified: ["green", L("Подтверждён", "Tasdiqlangan", "Verified")],
    pending: ["amber", L("На проверке", "Tekshiruvda", "Under review")],
    rejected: ["red", L("Отклонён", "Rad etilgan", "Rejected")],
    none: ["gray", L("Не подтверждён", "Tasdiqlanmagan", "Not verified")],
  };
  const invitesLeft = data ? data.invites_limit - data.invites.length : 0;

  return (
    <>
      <PageHeader title={L("Мой статус", "Mening maqomim", "My status")}>
        {v?.status === "verified" && (
          <Link href="/home" className="btn btn-primary">{L("Проверить работу", "Ishni tekshirish", "Check a paper")}</Link>
        )}
      </PageHeader>
      {error && <Notice kind="err" onClose={() => setError("")}>{error}</Notice>}
      {ok && <Notice kind="ok" onClose={() => setOk("")}>{ok}</Notice>}

      {data && v && (
        <>
          <div className="px-4 md:px-6 py-6 border-b grid md:grid-cols-2 gap-6">
            <div>
              <p className="text-xs text-gray-500">{L("Статус преподавателя", "Oʻqituvchi maqomi", "Teacher status")}</p>
              <div className="mt-2">
                <Status tone={statusView[v.status][0]}>
                  <span className="text-base font-semibold">{statusView[v.status][1]}</span>
                </Status>
              </div>
              <p className="mt-2 text-sm text-gray-600">
                {v.status === "verified"
                  ? (v.method === "email"
                      ? L(`Через почту ${v.email}`, `${v.email} pochtasi orqali`, `Via ${v.email}`)
                      : v.method === "invite"
                        ? L("По приглашению коллеги", "Hamkasb taklifi bilan", "By a colleague’s invitation")
                        : L("По документу", "Hujjat orqali", "By document")) +
                    (v.verified_at ? ` · ${date(v.verified_at, { day: "numeric", month: "long", year: "numeric" })}` : "")
                  : v.status === "pending"
                    ? L("Заявка на проверке, обычно отвечаем в течение рабочего дня. До одобрения доступен обычный режим.", "Ariza tekshiruvda, odatda ish kuni davomida javob beramiz. Tasdiqlanguncha oddiy rejim ishlaydi.", "Your request is under review; we usually reply within one business day. Until then the regular mode stays available.")
                    : v.status === "rejected"
                      ? L(`Причина: ${v.note ?? "—"}. Попробуйте ещё раз.`, `Sabab: ${v.note ?? "—"}. Qayta urinib koʻring.`, `Reason: ${v.note ?? "—"}. Please try again.`)
                      : L("Загрузите справку с работы или подтвердите почту вуза. До одобрения — обычный бесплатный режим.", "Ish joyidan maʼlumotnoma yuklang yoki OTM pochtasini tasdiqlang. Tasdiqlanguncha — oddiy bepul rejim.", "Upload a work certificate or confirm a university email. Until approval you stay in the regular free mode.")}
              </p>
            </div>
            <div>
              <div className="flex items-baseline justify-between text-sm tabular">
                <span className="text-gray-600">{L("Бесплатных проверок на этой неделе", "Shu haftadagi bepul tekshiruvlar", "Free checks this week")}</span>
                <span className="font-semibold">
                  {num(data.usage.week_used)} <span className="font-normal text-gray-500">/ {num(data.usage.week_limit)}</span>
                </span>
              </div>
              <div className="mt-2 h-1.5 rounded-full bg-gray-200 overflow-hidden">
                <div
                  className={`h-full rounded-full ${data.usage.week_used >= data.usage.week_limit ? "bg-red-600" : "bg-blue-600"}`}
                  style={{ width: `${Math.min(100, (data.usage.week_used / Math.max(1, data.usage.week_limit)) * 100)}%` }}
                />
              </div>
              <p className="mt-2 text-xs text-gray-500">
                {data.usage.week_used >= data.usage.week_limit
                  ? L("Бесплатные проверки на этой неделе закончились. Можно докупить пакет — купленные проверки спишутся после бесплатных.", "Bu haftalik bepul tekshiruvlar tugadi. Paket sotib olishingiz mumkin — sotib olinganlari bepullaridan keyin sarflanadi.", "You’ve used this week’s free checks. You can buy a package; purchased checks are used after the free ones.")
                  : L("Обновится", "Yangilanadi", "Resets on")}{" "}
                {data.usage.week_used < data.usage.week_limit && date(data.usage.week_resets_at, { weekday: "long", day: "numeric", month: "long" })}
                {" "}
                <Link href="/account/buy" className="link">{L("Купить проверки", "Tekshiruv sotib olish", "Buy checks")}</Link>
              </p>
            </div>
          </div>

          {v.status !== "verified" && (
            <div className="grid lg:grid-cols-2 border-b">
              <div className="px-4 md:px-6 py-6 lg:border-r space-y-3">
                <h2 className="text-base font-semibold">{L("Корпоративная почта вуза", "OTM korporativ pochtasi", "University email")}</h2>
                <p className="text-sm text-gray-600">
                  {L("Отправим код на рабочую почту. После кода заявку одобрит администратор. Подходят домены:", "Ish pochtangizga kod yuboramiz. Koddan keyin arizani administrator tasdiqlaydi. Mos domenlar:", "We’ll send a code to your work email. After the code, an administrator reviews the request. Accepted domains:")}{" "}
                  <span className="text-gray-500">{data.domains.slice(0, 8).join(", ")}{data.domains.length > 8 ? "…" : ""}</span>
                </p>
                <form
                  className="flex flex-wrap gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!codeInfo)
                      act(async () => setCodeInfo(await apiFetch("/api/v1/teacher/verify/email/request", { method: "POST", body: JSON.stringify({ email: uniEmail }) })));
                    else
                      act(
                        () => apiFetch("/api/v1/teacher/verify/email/confirm", { method: "POST", body: JSON.stringify({ email: uniEmail, code }) }),
                        L("Заявка отправлена на проверку.", "Ariza tekshiruvga yuborildi.", "Request sent for review."),
                      );
                  }}
                >
                  <input
                    className="field !w-auto flex-1 min-w-[220px]"
                    type="email"
                    placeholder="ism@nuu.uz"
                    value={uniEmail}
                    onChange={(e) => {
                      setUniEmail(e.target.value);
                      setCodeInfo(null);
                    }}
                    required
                  />
                  {codeInfo && (
                    <input className="field !w-28 tabular tracking-widest" inputMode="numeric" maxLength={6} placeholder="000000" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
                  )}
                  <button type="submit" className="btn btn-primary" disabled={busy}>
                    {codeInfo ? L("Подтвердить", "Tasdiqlash", "Confirm") : L("Получить код", "Kod olish", "Send code")}
                  </button>
                </form>
                {codeInfo?.dev_code && (
                  <p className="text-xs text-gray-500">
                    {L("Тестовый режим — письмо не отправляется. Код:", "Test rejimi — xat yuborilmaydi. Kod:", "Test mode, no email is sent. Code:")}{" "}
                    <span className="font-mono text-gray-800">{codeInfo.dev_code}</span>
                  </p>
                )}
              </div>
              <div className="px-4 md:px-6 py-6 space-y-3">
                <h2 className="text-base font-semibold">{L("Справка с работы", "Ish joyidan maʼlumotnoma", "Work certificate")}</h2>
                <p className="text-sm text-gray-600">
                  {L(
                    "Справка с места работы или служебное удостоверение. Документ хранится только у нас, его видит администратор. Ещё вариант — приглашение подтверждённого коллеги.",
                    "Ish joyidan maʼlumotnoma yoki xizmat guvohnomasi. Hujjat faqat bizda saqlanadi, uni administrator koʻradi. Yana bir yoʻl — tasdiqlangan hamkasb taklifi.",
                    "A certificate from your employer or a staff ID. The file stays with us and only an administrator can open it. Or ask a verified colleague for an invitation.",
                  )}
                </p>
                {v.status === "pending" ? (
                  <p className="text-sm text-amber-800 bg-amber-50 rounded-lg px-3 py-2">
                    {L("Заявка на проверке.", "Ariza tekshiruvda.", "Your request is under review.")}
                  </p>
                ) : (
                  <form
                    className="space-y-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const f = fileRef.current?.files?.[0];
                      if (!f) return;
                      const form = new FormData();
                      form.append("file", f);
                      if (docNote.trim()) form.append("note", docNote.trim());
                      act(
                        () => apiFetch("/api/v1/teacher/verify/document", { method: "POST", body: form }),
                        L("Документ отправлен на проверку.", "Hujjat tekshiruvga yuborildi.", "Document sent for review."),
                      );
                    }}
                  >
                    <input ref={fileRef} type="file" accept=".jpg,.jpeg,.png,.pdf,.heic,.webp" className="block text-sm" required />
                    <input
                      className="field"
                      placeholder={L("Вуз / школа, должность (необязательно)", "OTM / maktab, lavozim (ixtiyoriy)", "Institution and position (optional)")}
                      value={docNote}
                      onChange={(e) => setDocNote(e.target.value)}
                    />
                    <button type="submit" className="btn btn-secondary" disabled={busy}>{L("Отправить на проверку", "Tekshiruvga yuborish", "Send for review")}</button>
                  </form>
                )}
              </div>
            </div>
          )}

          <h2 className="section-title">
            {L("Пригласить коллег", "Hamkasblarni taklif qilish", "Invite colleagues")}
            <span className="text-xs font-normal text-gray-500">
              {L(`осталось ${invitesLeft} из ${data.invites_limit}`, `${data.invites_limit} tadan ${invitesLeft} ta qoldi`, `${invitesLeft} of ${data.invites_limit} left`)}
            </span>
          </h2>
          {v.status === "verified" ? (
            <div className="px-4 md:px-6 py-5 space-y-4">
              <p className="text-sm text-gray-600 max-w-2xl">
                {L(
                  "Коллега по вашей ссылке получит подтверждённый статус сразу после регистрации.",
                  "Havolangiz orqali hamkasbingiz roʻyxatdan oʻtgach darhol tasdiqlangan maqomga ega boʻladi.",
                  "A colleague who signs up with your link is verified straight away.",
                )}
              </p>
              <form
                className="flex flex-wrap gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  act(async () => {
                    await apiFetch("/api/v1/teacher/invites", { method: "POST", body: JSON.stringify({ email: inviteEmail.trim() || null }) });
                    setInviteEmail("");
                  }, L("Приглашение создано.", "Taklif yaratildi.", "Invitation created."));
                }}
              >
                <input
                  className="field !w-auto flex-1 min-w-[220px] max-w-sm"
                  type="email"
                  placeholder={L("Email коллеги (необязательно)", "Hamkasb emaili (ixtiyoriy)", "Colleague’s email (optional)")}
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                />
                <button type="submit" className="btn btn-primary" disabled={busy || invitesLeft <= 0}>{L("Создать ссылку", "Havola yaratish", "Create link")}</button>
              </form>
            </div>
          ) : (
            <p className="px-4 md:px-6 py-5 text-sm text-gray-500">
              {L("Приглашать коллег можно после подтверждения статуса.", "Maqom tasdiqlangandan keyin hamkasblarni taklif qilish mumkin.", "You can invite colleagues once you’re verified.")}
            </p>
          )}
          {data.invites.length > 0 && (
            <div className="overflow-x-auto border-t">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>{L("Ссылка", "Havola", "Link")}</th>
                    <th>Email</th>
                    <th>{L("Статус", "Holat", "Status")}</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {data.invites.map((i) => (
                    <tr key={i.id}>
                      <td className="font-mono text-xs max-w-[280px] truncate">{i.url}</td>
                      <td>{i.email ?? "—"}</td>
                      <td>
                        {i.used ? (
                          <Status tone="green">{i.used_by_name ?? L("Принято", "Qabul qilindi", "Accepted")}</Status>
                        ) : (
                          <Status tone="gray">{L("Не использовано", "Ishlatilmagan", "Not used yet")}</Status>
                        )}
                      </td>
                      <td className="text-right">
                        {!i.used && (
                          <button type="button" className="link" onClick={() => navigator.clipboard?.writeText(i.url).then(() => setOk(L("Ссылка скопирована", "Havola nusxalandi", "Link copied")))}>
                            {L("Копировать", "Nusxalash", "Copy")}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      {me && me.role !== "teacher" && me.role !== "user" && <Notice kind="err">{L("Страница только для преподавателей", "Sahifa faqat oʻqituvchilar uchun", "This page is for teachers only")}</Notice>}
    </>
  );
}
