"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch, ApiError } from "@/lib/api";
import { getUser, type AuthUser } from "@/lib/auth";
import { getSummary, parseInsufficient, ruChecks, type BillingSummary } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { DEMO } from "@/lib/demo";
import { Icon, PageHeader, Ring } from "../ui";
import { BalancePanel } from "../balance";

const MAX_FILE_SIZE = 50 * 1024 * 1024;
const MIN_TEXT = 50;
const MAX_TEXT = 500_000;

type CheckRow = {
  id: string;
  status: string;
  work_title: string | null;
  filename: string;
  similarity_percent: number | null;
  ai_percent: number | null;
  created_at: string;
};

export default function CabinetHomePage() {
  const { L, t, num, date } = useT();
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);
  const [me, setMe] = useState<AuthUser | null>(null);
  const [billing, setBilling] = useState<BillingSummary | null>(null);
  const [recent, setRecent] = useState<CheckRow[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [textMode, setTextMode] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [checkId, setCheckId] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const u = getUser();
    setMe(u);
    if (u && u.role === "teacher" && u.org_id) {
      router.replace("/checks/new");
      return;
    }
    if (u && (u.role === "superadmin" || u.role === "school_admin")) {
      router.replace(u.role === "superadmin" ? "/super" : "/admin");
      return;
    }
    getSummary().then(setBilling).catch(() => {});
    apiFetch<CheckRow[]>("/api/v1/checks")
      .then((list) => setRecent(list.slice(0, 5)))
      .catch(() => {});
  }, [router]);

  useEffect(() => {
    if (!checkId) return;
    const timer = setInterval(async () => {
      try {
        const c = await apiFetch<{ status: string }>(`/api/v1/checks/${checkId}`);
        if (c.status === "done") router.replace(`/checks/${checkId}`);
        if (c.status === "failed") {
          setBusy(false);
          setCheckId(null);
          setError(L("Не удалось обработать работу", "Ishni qayta ishlab boʻlmadi", "Couldn’t process the paper"));
        }
      } catch {
        /* next tick */
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [checkId, router, L]);

  const draftLen = text.trim().length;
  const ready = file ? true : draftLen >= MIN_TEXT && draftLen <= MAX_TEXT;
  const unverified = me?.role === "teacher" && !me.org_id && me.verification_status !== "verified";

  function takeFile(f: File | undefined) {
    setError("");
    if (!f) return;
    if (!/\.(docx|pdf|txt)$/i.test(f.name)) {
      setError(L("Подходят только DOCX, PDF и TXT", "Faqat DOCX, PDF va TXT", "DOCX, PDF and TXT only"));
      return;
    }
    if (f.size === 0 || f.size > MAX_FILE_SIZE) {
      setError(L("Файл пустой или больше 50 МБ", "Fayl boʻsh yoki 50 MB dan katta", "File is empty or larger than 50 MB"));
      return;
    }
    setFile(f);
    setText("");
  }

  async function start() {
    if (!ready || busy) return;
    setBusy(true);
    setError("");
    const form = new FormData();
    if (file) form.append("file", file);
    else form.append("text_content", text.trim());
    form.append("work_title", file?.name.replace(/\.(docx|pdf|txt)$/i, "") || L("Вставленный текст", "Joylashtirilgan matn", "Pasted text"));
    form.append("save_to_repository", "false");
    form.append("exclude_quotes", "true");
    form.append("exclude_bibliography", "true");
    try {
      const res = await apiFetch<{ id: string }>("/api/v1/checks", { method: "POST", body: form });
      setCheckId(res.id);
      getSummary().then(setBilling).catch(() => {});
    } catch (err) {
      setBusy(false);
      const ins = parseInsufficient(err);
      if (ins) {
        setError(
          me?.role === "teacher"
            ? L("Бесплатные проверки на этой неделе закончились — докупите пакет", "Bu haftadagi bepul tekshiruvlar tugadi — paket sotib oling", "This week’s free checks are used up — buy a package")
            : L(`Не хватает проверок: нужно ${ins.need}, есть ${ins.have}`, `Tekshiruv yetarli emas: ${ins.need} kerak, ${ins.have} bor`, `Not enough checks: need ${ins.need}, have ${ins.have}`),
        );
        return;
      }
      if (err instanceof ApiError && err.message === "teacher_not_verified") {
        setError(L("Подтвердите статус преподавателя, чтобы проверять работы", "Ishlarni tekshirish uchun oʻqituvchi maqomini tasdiqlang", "Verify your teacher status to check papers"));
        return;
      }
      setError(err instanceof Error ? err.message : L("Не удалось загрузить", "Yuklab boʻlmadi", "Upload failed"));
    }
  }

  const balanceLabel = billing
    ? billing.teacher
      ? L(
          `На этой неделе ${num(Math.max(0, billing.teacher.week_limit - billing.teacher.week_used))} из ${num(billing.teacher.week_limit)} бесплатных`,
          `Shu hafta ${num(billing.teacher.week_limit)} tadan ${num(Math.max(0, billing.teacher.week_limit - billing.teacher.week_used))} tasi bepul`,
          `${num(Math.max(0, billing.teacher.week_limit - billing.teacher.week_used))} of ${num(billing.teacher.week_limit)} free this week`,
        )
      : L(
          `${num(billing.balance)} ${ruChecks(billing.balance)} на балансе`,
          `Balansda ${num(billing.balance)} ta tekshiruv`,
          `${num(billing.balance)} checks on your balance`,
        )
    : "—";

  return (
    <>
      <PageHeader title={L("Проверить работу", "Ishni tekshirish", "Check a paper")}>
        <Link href="/account" className="text-sm text-gray-600 hover:text-gray-900 tabular">
          {balanceLabel}
        </Link>
      </PageHeader>

      {unverified && (
        <div role="alert" className="mx-4 md:mx-6 my-4 px-4 py-3 rounded-lg bg-amber-50 text-sm text-amber-900">
          {L("Статус преподавателя ещё не одобрен. Пока можно проверять работы в обычном режиме.", "Oʻqituvchi maqomi hali tasdiqlanmagan. Hozircha ishlarni oddiy rejimda tekshirish mumkin.", "Your teacher status is not approved yet. You can still check papers in the regular mode.")}{" "}
          <Link href="/teacher" className="link">{t("Мой статус")}</Link>
          {". "}
          {L("После одобрения — 10 полных проверок в неделю.", "Tasdiqlangach — haftasiga 10 ta toʻliq tekshiruv.", "After approval — 10 full checks a week.")}
        </div>
      )}

      {me?.role === "user" && (
        <div className="mx-4 md:mx-6 mt-4 px-4 py-3 rounded-lg bg-blue-50 text-sm text-blue-900">
          {L("Вы преподаватель?", "Siz oʻqituvchimisiz?", "Are you a teacher?")}{" "}
          <Link href="/teacher" className="link">{L("Подтвердите статус", "Maqomingizni tasdiqlang", "Verify your status")}</Link>
          {L(" — 10 проверок в неделю бесплатно.", " — haftasiga 10 ta tekshiruv bepul.", " — 10 checks a week for free.")}
        </div>
      )}

      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_300px] lg:min-h-[calc(100vh-136px)]">
        <div className="p-4 md:p-8">
          <div className="max-w-2xl mx-auto">
            <div className="flex gap-0.5 bg-gray-100 rounded-lg p-0.5 w-fit">
              {[
                { label: L("Файл", "Fayl", "File"), value: false },
                { label: L("Вставить текст", "Matn joylash", "Paste text"), value: true },
              ].map((tab) => (
                <button
                  key={String(tab.value)}
                  type="button"
                  aria-pressed={textMode === tab.value}
                  onClick={() => setTextMode(tab.value)}
                  className={`px-3 h-7 rounded-md text-sm font-medium ${textMode === tab.value ? "bg-surface text-gray-900" : "text-gray-600"}`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <input
              ref={fileRef}
              type="file"
              accept=".docx,.pdf,.txt"
              className="hidden"
              onChange={(e) => {
                takeFile(e.target.files?.[0]);
                e.target.value = "";
              }}
            />

            {!textMode ? (
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  takeFile(e.dataTransfer.files[0]);
                }}
                className={`mt-4 rounded-xl text-center p-10 border border-dashed ${dragOver ? "border-blue-500 bg-blue-50" : "border-gray-300"}`}
              >
                <Icon name="doc" className="mx-auto text-gray-400" />
                <p className="mt-3 text-sm text-gray-700">
                  {file ? file.name : L("Перетащите файл или выберите на диске", "Faylni tashlang yoki diskdan tanlang", "Drop a file or choose one")}
                </p>
                <p className="mt-1 text-xs text-gray-500">DOCX, PDF, TXT · 50 МБ</p>
                <button type="button" className="btn btn-secondary mt-4" onClick={() => fileRef.current?.click()}>
                  {L("Выбрать файл", "Fayl tanlash", "Choose file")}
                </button>
                {file && (
                  <button type="button" className="block mx-auto mt-2 text-sm text-gray-500" onClick={() => setFile(null)}>
                    {L("Убрать", "Olib tashlash", "Remove")}
                  </button>
                )}
              </div>
            ) : (
              <textarea
                className="field mt-4 min-h-[220px]"
                value={text}
                onChange={(e) => {
                  setText(e.target.value);
                  setFile(null);
                }}
                placeholder={L("Вставьте текст работы", "Ish matnini joylashtiring", "Paste the paper text")}
              />
            )}

            {error && (
              <p role="alert" className="mt-3 text-sm text-red-700">
                {error}
                {error.includes("Не хватает") || error.includes("закончились") || error.includes("yetarli") ? (
                  <>
                    {" "}
                    <Link href="/account" className="link">{L("Баланс", "Balans", "Balance")}</Link>
                  </>
                ) : null}
              </p>
            )}

            <button type="button" className="btn btn-primary mt-5 h-11 px-6" disabled={!ready || busy} onClick={start}>
              {busy || checkId
                ? L("Проверяем… отчёт откроется сам", "Tekshirilmoqda… hisobot oʻzi ochiladi", "Checking… the report will open")
                : L("Проверить", "Tekshirish", "Check")}
            </button>
            {DEMO && <p className="mt-2 text-xs text-gray-500">{L("Демо-режим: файл не отправляется.", "Demo: fayl yuborilmaydi.", "Demo: the file is not sent.")}</p>}
            <p className="mt-3 text-xs text-gray-500">
              {L("Ваша работа не попадёт в базу сравнения.", "Ishingiz bazaga tushmaydi.", "Your paper is not added to the comparison database.")}
            </p>
          </div>

          <section className="max-w-2xl mx-auto mt-10">
            <div className="flex items-baseline justify-between mb-3">
              <h2 className="text-base font-semibold">{L("Последние проверки", "Soʻnggi tekshiruvlar", "Recent checks")}</h2>
              <Link href="/checks" className="link text-sm">{L("Вся история", "Butun tarix", "Full history")}</Link>
            </div>
            {recent.length === 0 ? (
              <p className="text-sm text-gray-500">{L("Пока нет проверок — загрузите работу выше.", "Hali tekshiruv yoʻq — yuqorida ish yuklang.", "No checks yet — upload a paper above.")}</p>
            ) : (
              <ul className="border rounded-xl divide-y">
                {recent.map((c) => (
                  <li key={c.id}>
                    <Link href={`/checks/${c.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-gray-50">
                      {c.similarity_percent != null && <Ring value={c.similarity_percent} />}
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm font-medium truncate">{c.work_title || c.filename}</span>
                        <span className="block text-xs text-gray-500">{date(c.created_at, { day: "numeric", month: "short" })}</span>
                      </span>
                      <span className="text-xs text-gray-600 tabular">
                        {c.status === "done" && c.similarity_percent != null ? `${Math.round(c.similarity_percent)}%` : c.status === "done" ? L("Готово", "Tayyor", "Done") : L("Идёт", "Jarayonda", "Running")}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <aside className="p-4 md:px-8 lg:p-6 border-t lg:border-t-0 lg:border-l">
          {billing ? <BalancePanel summary={billing} /> : <p className="text-sm text-gray-500">{L("Загрузка баланса…", "Balans yuklanmoqda…", "Loading balance…")}</p>}
          <p className="mt-4">
            <Link href="/account" className="btn btn-secondary w-full justify-center">{L("Баланс и пакеты", "Balans va paketlar", "Balance and packages")}</Link>
          </p>
        </aside>
      </div>
    </>
  );
}
