"use client";

import { useEffect, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { BASE_URL } from "@/lib/public";
import { Notice, PageHeader, Status } from "../ui";

const API_BASE = BASE_URL;

interface KeyStatus {
  request: { status: "new" | "in_progress" | "done" | "rejected"; note: string; created_at: string } | null;
  keys: { id: string; prefix: string; active: boolean; free_checks_left: number; created_at: string; last_used_at: string | null }[];
  test_checks: number;
  api_balance_sum: number;
}

export default function DeveloperPage() {
  const { L, num, date } = useT();
  const [s, setS] = useState<KeyStatus | null>(null);
  const [company, setCompany] = useState("");
  const [inn, setInn] = useState("");
  const [message, setMessage] = useState("");
  const [newKey, setNewKey] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => apiFetch<KeyStatus>("/api/v1/developer/api-key").then(setS);

  useEffect(() => {
    load().catch(() => setError(L("Не удалось загрузить", "Yuklab boʻlmadi", "Couldn’t load")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function request(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch("/api/v1/developer/api-key/request", { method: "POST", body: JSON.stringify({ company, inn, message }) });
      await load();
    } catch (err) {
      setError(
        err instanceof ApiError && err.message === "request_exists"
          ? L("Заявка уже отправлена", "Ariza allaqachon yuborilgan", "Request already sent")
          : err instanceof ApiError && err.message === "inn_required"
            ? L("Укажите ИНН организации — 9 цифр", "Tashkilot STIRini kiriting — 9 ta raqam", "Enter your organization’s tax ID (INN) — 9 digits")
            : L("Не удалось отправить", "Yuborib boʻlmadi", "Couldn’t send"),
      );
    } finally {
      setBusy(false);
    }
  }

  async function issue() {
    setBusy(true);
    try {
      const r = await apiFetch<{ key: string }>("/api/v1/developer/api-key", { method: "POST" });
      setNewKey(r.key);
      await load();
    } catch {
      setError(L("Не удалось выпустить ключ", "Kalitni chiqarib boʻlmadi", "Couldn’t issue the key"));
    } finally {
      setBusy(false);
    }
  }

  const req = s?.request;
  const active = s?.keys.find((k) => k.active);

  return (
    <>
      <PageHeader title={L("API-ключ", "API kaliti", "API key")}>
        <a href={`${API_BASE}/docs`} target="_blank" rel="noreferrer" className="btn btn-secondary">{L("Документация", "Hujjatlar", "Docs")}</a>
      </PageHeader>
      {error && <Notice kind="err" onClose={() => setError("")}>{error}</Notice>}
      {newKey && (
        <div className="mx-4 md:mx-6 my-4 p-4 rounded-lg border border-green-200 bg-green-50 space-y-2">
          <p className="text-sm font-medium text-green-900">{L("Сохраните ключ — он показывается один раз", "Kalitni saqlang — u bir marta koʻrsatiladi", "Save this key now; it’s shown only once")}</p>
          <code className="block text-sm font-mono break-all bg-surface border rounded px-3 py-2">{newKey}</code>
          <button type="button" className="link" onClick={() => navigator.clipboard?.writeText(newKey)}>{L("Копировать", "Nusxalash", "Copy")}</button>
        </div>
      )}
      {s && (
        <div className="px-4 md:px-6 py-6 max-w-3xl space-y-6">
          <p className="text-sm text-gray-600">
            {L(
              `Тестовый ключ — ${s.test_checks} запросов бесплатно. Дальше — по прайсу услуг и комбо (ИИ, антиплагиат, PDF…). Работы через API не попадают в базу сравнения.`,
              `Test kaliti — ${s.test_checks} ta soʻrov bepul. Keyin — xizmatlar va kombo narxi boʻyicha (SI, antiplagiat, PDF…). API orqali ishlar solishtirish bazasiga tushmaydi.`,
              `A test key includes ${s.test_checks} free requests. After that you’re billed per service or bundle (AI, plagiarism, PDF…). Papers sent through the API aren’t added to the comparison database.`,
            )}{" "}
            <a href="/api#pricing" className="link">
              {L("Смотреть прайс →", "Narxlarni koʻrish →", "See pricing →")}
            </a>
          </p>

          {active ? (
            <div className="border rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="font-mono text-sm">{active.prefix}…</p>
                <p className="text-xs text-gray-500 mt-1">
                  {L("Создан", "Yaratilgan", "Created")} {date(active.created_at, { day: "numeric", month: "long" })}
                  {active.last_used_at ? ` · ${L("последний запрос", "oxirgi soʻrov", "last used")} ${date(active.last_used_at, { day: "numeric", month: "long" })}` : ""}
                </p>
              </div>
              <div className="text-right">
                <p className="text-2xl font-semibold tabular">{num(active.free_checks_left)}</p>
                <p className="text-xs text-gray-500">{L("тестовых проверок осталось", "test tekshiruvlari qoldi", "test checks left")}</p>
              </div>
              <button type="button" className="btn btn-secondary" disabled={busy} onClick={issue}>{L("Перевыпустить", "Qayta chiqarish", "Rotate key")}</button>
              <div className="w-full border-t pt-3 text-sm flex flex-wrap items-center justify-between gap-2">
                <span className="text-gray-600">{L("Баланс API", "API balansi", "API balance")}</span>
                <span className="font-semibold tabular">{num(s.api_balance_sum)} {L("сум", "soʻm", "UZS")}</span>
                <span className="text-xs text-gray-500 w-full">{L("Пополнение — по счёту, напишите нам в Telegram или на почту.", "Toʻldirish — hisob-faktura boʻyicha, Telegram yoki pochta orqali yozing.", "Top-ups are by invoice — message us on Telegram or email.")}</span>
              </div>
            </div>
          ) : req?.status === "done" ? (
            <div className="border rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
              <Status tone="green">{L("Заявка одобрена", "Ariza tasdiqlandi", "Request approved")}</Status>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={issue}>{L("Выпустить ключ", "Kalit chiqarish", "Issue key")}</button>
            </div>
          ) : req && req.status !== "rejected" ? (
            <div className="border rounded-xl p-5">
              <Status tone="amber">{L("Заявка на рассмотрении", "Ariza koʻrib chiqilmoqda", "Request under review")}</Status>
              <p className="mt-2 text-sm text-gray-600">{L("Обычно одобряем в течение рабочего дня.", "Odatda ish kuni davomida tasdiqlaymiz.", "We usually approve requests within one business day.")}</p>
            </div>
          ) : (
            <form onSubmit={request} className="border rounded-xl p-5 space-y-3">
              {req?.status === "rejected" && (
                <p className="text-sm text-red-700">{L("Предыдущая заявка отклонена.", "Oldingi ariza rad etildi.", "Your previous request was declined.")} {req.note}</p>
              )}
              <div>
                <label className="field-label" htmlFor="company">{L("Компания / проект", "Kompaniya / loyiha", "Company or project")}</label>
                <input id="company" className="field" value={company} onChange={(e) => setCompany(e.target.value)} required />
              </div>
              <div>
                <label className="field-label" htmlFor="inn">{L("ИНН организации (9 цифр)", "Tashkilot STIRi (9 ta raqam)", "Organization tax ID (INN, 9 digits)")}</label>
                <input id="inn" className="field" inputMode="numeric" pattern="[0-9 ]{9,11}" maxLength={11} value={inn} onChange={(e) => setInn(e.target.value)} required />
                <p className="text-xs text-gray-500 mt-1">{L("API-ключи выдаём только юридическим лицам и ИП — физлицам доступна проверка в кабинете.", "API kalitlarini faqat yuridik shaxslar va YaTTlarga beramiz — jismoniy shaxslar kabinetdan foydalanadi.", "API keys are issued to registered businesses only; individuals can use the web cabinet.")}</p>
              </div>
              <div>
                <label className="field-label" htmlFor="msg">{L("Как будете использовать API", "API dan qanday foydalanasiz", "How you’ll use the API")}</label>
                <textarea id="msg" className="field min-h-20" value={message} onChange={(e) => setMessage(e.target.value)} />
              </div>
              <button type="submit" className="btn btn-primary" disabled={busy}>{L("Получить тестовый ключ", "Test kalitini olish", "Get a test key")}</button>
            </form>
          )}
        </div>
      )}
    </>
  );
}
