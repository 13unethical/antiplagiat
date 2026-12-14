// Демо-данные публичного сайта, аккаунтов, оплаты, преподавателя и суперадмин-продаж.
// Подключаются в demoData() (lib/demo.ts) при NEXT_PUBLIC_DEMO=1 — бэкенд не нужен.
import type { AuthUser } from "./auth";
import { ApiError } from "./api";

const ago = (days: number, hours = 0) => new Date(Date.now() - (days * 24 + hours) * 3600_000).toISOString();
const ahead = (days: number) => new Date(Date.now() + days * 24 * 3600_000).toISOString();

function currentUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem("user");
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

/** Пользователи-пресеты для страницы /design: один клик — смотреть экраны от этой роли. */
export const DEMO_PRESETS: { key: string; label: string; home: string; user: AuthUser }[] = [
  {
    key: "user",
    label: "Пользователь (самопроверка)",
    home: "/account",
    user: { id: "demo-user", email: "student@example.uz", phone: "+998901112233", full_name: "Дилноза Рахимова", role: "user", account_type: "individual", verification_status: "none", org_id: null, status: "active" },
  },
  {
    key: "developer",
    label: "Разработчик API",
    home: "/developer",
    user: { id: "demo-dev", email: "dev@example.uz", full_name: "Тимур Ахмедов", role: "user", account_type: "developer", verification_status: "none", org_id: null, status: "active" },
  },
  {
    key: "teacher-new",
    label: "Преподаватель — не подтверждён",
    home: "/teacher",
    user: { id: "demo-t-new", email: null, phone: "+998935550001", full_name: "Азиз Турсунов", role: "teacher", account_type: "teacher", verification_status: "none", org_id: null, status: "active" },
  },
  {
    key: "teacher-verified",
    label: "Преподаватель — подтверждён (Free Teacher)",
    home: "/teacher",
    user: { id: "demo-t-ok", email: "karimov@nuu.uz", full_name: "Анвар Каримов", role: "teacher", account_type: "teacher", verification_status: "verified", org_id: null, status: "active" },
  },
  {
    key: "teacher-org",
    label: "Учитель школы (из вуза/школы)",
    home: "/checks/new",
    user: { id: "demo-teacher", email: "demo@antiplagiat.uz", full_name: "Демо Учитель", role: "teacher", account_type: "staff", verification_status: "none", org_id: "demo-org", status: "active" },
  },
  {
    key: "school-admin",
    label: "Администратор вуза/школы",
    home: "/admin",
    user: { id: "demo-admin", email: "director@school.uz", full_name: "Дилшод Рахимов", role: "school_admin", account_type: "staff", verification_status: "none", org_id: "demo-org", status: "active" },
  },
  {
    key: "superadmin",
    label: "Суперадмин",
    home: "/super/analytics",
    user: { id: "demo-super", email: "admin@antiplagiat.uz", full_name: "Super Admin", role: "superadmin", account_type: "staff", verification_status: "none", org_id: null, status: "active" },
  },
];

const packages = [
  { code: "single", credits: 1, price: 20000 },
  { code: "pack3", credits: 3, price: 50000 },
  { code: "pack10", credits: 10, price: 140000 },
];

const limits = {
  words_per_credit: 25000,
  max_credits_per_check: 2,
  credits_valid_days: 365,
  teacher_free_weekly: 10,
  teacher_invites_limit: 10,
  api_test_free_checks: 100,
  api_price_per_check: 3000,
};

const payments = [
  { id: "pay-1", package_code: "pack3", credits: 3, amount: 50000, currency: "UZS", provider: "payme", status: "paid", receipt_no: "MK-20261205-A1B2C3D4", created_at: ago(4), paid_at: ago(4) },
  { id: "pay-2", package_code: "single", credits: 1, amount: 20000, currency: "UZS", provider: "click", status: "paid", receipt_no: "MK-20261201-E5F6A7B8", created_at: ago(8), paid_at: ago(8) },
  { id: "pay-3", package_code: "pack10", credits: 10, amount: 140000, currency: "UZS", provider: "payme", status: "pending", receipt_no: null, created_at: ago(0, 2), paid_at: null },
];

const aiSections = [
  { kind: "front", n: null, title: "", words: 310, ai_percent: 4.0 },
  { kind: "intro", n: null, title: "KIRISH", words: 820, ai_percent: 12.5 },
  { kind: "chapter", n: 1, title: "1-BOB. Nazariy asoslar", words: 2410, ai_percent: 8.2 },
  { kind: "chapter", n: 2, title: "2-BOB. Amaliy tahlil", words: 2630, ai_percent: 46.1 },
  { kind: "conclusion", n: null, title: "XULOSA", words: 540, ai_percent: 61.0 },
  { kind: "refs", n: null, title: "FOYDALANILGAN ADABIYOTLAR", words: 380, ai_percent: null },
];

const verifications = [
  { id: "v1", full_name: "Шахноза Юлдашева", email: "sh.yuldasheva@gmail.com", phone: "+998901234567", status: "pending", method: "document", verification_email: null, note: "ТГПУ, старший преподаватель", has_document: true, submitted_at: ago(0, 3), verified_at: null, created_at: ago(1) },
  { id: "v2", full_name: "Бобур Исмоилов", email: null, phone: "+998935551122", status: "pending", method: "document", verification_email: null, note: "Школа №110, учитель литературы", has_document: true, submitted_at: ago(0, 20), verified_at: null, created_at: ago(2) },
  { id: "v3", full_name: "Анвар Каримов", email: "karimov@nuu.uz", phone: null, status: "verified", method: "email", verification_email: "karimov@nuu.uz", note: null, has_document: false, submitted_at: null, verified_at: ago(5), created_at: ago(5) },
  { id: "v4", full_name: "Гульнора Азимова", email: "g.azimova@mail.ru", phone: null, status: "rejected", method: "document", verification_email: null, note: "Фото нечитаемо — пришлите скан справки", has_document: true, submitted_at: ago(3), verified_at: null, created_at: ago(4) },
];

const leads = [
  { id: "l1", kind: "university", org_name: "Самаркандский госуниверситет", contact_name: "Алишер Каримов", phone: "+998901234567", email: "it@samdu.uz", message: "≈120 преподавателей, ~8000 работ в год", status: "new", note: "", has_account: false, created_at: ago(0, 5) },
  { id: "l2", kind: "school", org_name: "Школа №110", contact_name: "Нодира Юсупова", phone: "+998935554433", email: "", message: "Хотим попробовать на 9–11 классах", status: "in_progress", note: "", has_account: true, created_at: ago(2) },
  { id: "l3", kind: "api", org_name: "EduTech", contact_name: "Тимур Ахмедов", phone: "+998977778899", email: "dev@edutech.uz", message: "Интеграция с LMS", status: "new", note: "", has_account: true, created_at: ago(1) },
  { id: "l4", kind: "contact", org_name: "", contact_name: "Сардор", phone: "", email: "sardor@example.uz", message: "Есть ли скидки для лицеев?", status: "new", note: "", has_account: false, created_at: ago(3) },
];

function teacherStatus() {
  const u = currentUser();
  const verified = u?.verification_status === "verified";
  return {
    verification: {
      status: u?.verification_status ?? "none",
      method: verified ? "email" : null,
      email: verified ? u?.email : null,
      note: null,
      submitted_at: null,
      verified_at: verified ? ago(5) : null,
    },
    usage: { verification_status: u?.verification_status ?? "none", week_used: verified ? 3 : 0, week_limit: 10, week_resets_at: ahead(4) },
    domains: ["edu.uz", "nuu.uz", "tdtu.uz", "tsue.uz", "tsul.uz", "tdpu.uz", "tuit.uz", "uzswlu.uz", "samdu.uz"],
    invites_limit: 10,
    invites: verified
      ? [
          { id: "i1", email: "colleague@nuu.uz", url: "http://localhost:3000/register?invite=demo1", used: true, used_by_name: "Малика Хасанова", created_at: ago(3) },
          { id: "i2", email: null, url: "http://localhost:3000/register?invite=demo2", used: false, used_by_name: null, created_at: ago(1) },
        ]
      : [],
  };
}

function session(accountType: string | undefined) {
  const preset =
    accountType === "teacher" ? DEMO_PRESETS[2] : accountType === "developer" ? DEMO_PRESETS[1] : DEMO_PRESETS[0];
  return { access_token: "demo-token", refresh_token: "demo-refresh", is_new: true, user: preset.user };
}

/** undefined — путь не наш, пусть отвечает основной demoData. */
export function demoSite(p: string, method: string, payload: Record<string, unknown>, query: URLSearchParams): unknown {
  // Публичный сайт
  if (p === "/api/v1/public/config") return { demo: { max_words: 1000, daily_limit: 3 }, captcha: { provider: "mock", site_key: "" }, packages, limits };
  if (p === "/api/v1/public/demo/quota") return { limit: 3, remaining: 3 };
  if (p === "/api/v1/public/demo") {
    const text =
      "Kichik va o‘rta biznes mamlakat iqtisodiyotining asosiy harakatlantiruvchi kuchi hisoblanadi. " +
      "Ular bandlikni oshiradi, innovatsiyalarni rag‘batlantiradi va eksport salohiyatini kengaytiradi. " +
      "Davlat dasturlari orqali imtiyozli kreditlar beriladi. Natijada tadbirkorlik muhiti yaxshilanadi.";
    return {
      ai_percent: 37.4,
      language: "uz-Latn",
      total_words: 1200,
      analyzed_words: 1000,
      truncated: true,
      remaining: 2,
      text,
      ai_spans: [[0, 118], [200, text.length]] as [number, number][],
    };
  }
  if (p === "/api/v1/public/leads") return { id: "lead-demo" };

  // Вход и регистрация
  if (p === "/api/v1/auth/providers") return { mock: true, telegram_bot: "", google_client_id: "", sms: "mock" };
  if (p === "/api/v1/auth/otp/request") return { phone: payload.phone, ttl: 300, exists: false, dev_code: "123456" };
  if (["/api/v1/auth/otp/verify", "/api/v1/auth/register", "/api/v1/auth/mock-social", "/api/v1/auth/telegram", "/api/v1/auth/google"].includes(p)) {
    // Как на бэкенде: новый человек без типа аккаунта — сначала «Кто вы?»
    if (!payload.account_type && !payload.invite_code) throw new ApiError(400, "need_account_type");
    return session(payload.account_type as string | undefined);
  }

  // Баланс и оплата
  if (p === "/api/v1/billing/summary") {
    const u = currentUser();
    const out: Record<string, unknown> = {
      balance: 4,
      lots: [
        { id: "lot1", source: "purchase", credits_total: 3, credits_left: 2, expires_at: ahead(361), expired: false },
        { id: "lot2", source: "bonus", credits_total: 2, credits_left: 2, expires_at: ahead(357), expired: false },
      ],
      packages,
      limits,
      payments_mode: "mock",
    };
    if (u?.role === "teacher" && !u.org_id) out.teacher = teacherStatus().usage;
    return out;
  }
  if (p === "/api/v1/billing/payments") return payments;
  if (p === "/api/v1/billing/checkout") {
    const pkg = packages.find((x) => x.code === payload.package_code) ?? packages[0];
    return { id: "pay-demo", package_code: pkg.code, credits: pkg.credits, amount: pkg.price, currency: "UZS", provider: payload.provider ?? "payme", status: "pending", receipt_no: null, created_at: new Date().toISOString(), paid_at: null, checkout_url: "/pay/pay-demo" };
  }
  if (/^\/api\/v1\/billing\/payments\/[^/]+\/(mock-pay|cancel)$/.test(p))
    return { ...payments[0], id: p.split("/")[5], status: p.endsWith("cancel") ? "cancelled" : "paid" };
  if (/^\/api\/v1\/billing\/payments\/[^/]+$/.test(p)) {
    const id = p.split("/").pop()!;
    const found = payments.find((x) => x.id === id);
    return found
      ? { ...found, payer: "Дилноза Рахимова", payments_mode: "mock" }
      : { id, package_code: "single", credits: 1, amount: 20000, currency: "UZS", provider: "payme", status: "pending", receipt_no: null, created_at: new Date().toISOString(), paid_at: null, payer: "Дилноза Рахимова", payments_mode: "mock" };
  }

  // Преподаватель
  if (p === "/api/v1/teacher/status") return teacherStatus();
  if (p === "/api/v1/teacher/verify/email/request") return { sent: true, dev_code: "123456" };
  if (p === "/api/v1/teacher/verify/email/confirm") return { status: "verified" };
  if (p === "/api/v1/teacher/verify/document") return { status: "pending" };
  if (p === "/api/v1/teacher/invites" && method === "POST") return { id: "i3", url: "http://localhost:3000/register?invite=demo3", email: payload.email ?? null };

  // Разработчик API
  if (p === "/api/v1/developer/api-key" && method === "GET")
    return {
      request: { status: "done", note: "", created_at: ago(6) },
      keys: [{ id: "k1", prefix: "mk_test_Dt8xQ", active: true, free_checks_left: 87, created_at: ago(5), last_used_at: ago(0, 1) }],
      test_checks: 100,
      price_per_check: 3000,
    };
  if (p === "/api/v1/developer/api-key" && method === "POST") return { key: "mk_test_demo_key_not_real", prefix: "mk_test_demo_", free_checks_left: 87 };
  if (p === "/api/v1/developer/api-key/request") return { status: "new" };

  // Суперадмин: продажи
  if (p === "/api/v1/admin/verifications") {
    const status = query.get("status") ?? "pending";
    return verifications.filter((v) => status === "all" || v.status === status);
  }
  if (/^\/api\/v1\/admin\/verifications\/[^/]+\/(approve|reject)$/.test(p)) return { status: p.endsWith("approve") ? "verified" : "rejected" };
  if (p === "/api/v1/admin/payments")
    return {
      days: Number(query.get("days") ?? 30),
      totals: { paid_count: 41, revenue: 1_270_000 },
      by_package: [
        { package_code: "single", count: 22, revenue: 440000 },
        { package_code: "pack3", count: 13, revenue: 650000 },
        { package_code: "pack10", count: 6, revenue: 840000 },
      ],
      by_provider: [
        { provider: "payme", count: 27, revenue: 830000 },
        { provider: "click", count: 14, revenue: 440000 },
      ],
      items: payments.map((x, i) => ({ ...x, user: ["Дилноза Рахимова", "Жасур Норматов", "Камила Ахмедова"][i], user_contact: ["+998901112233", "jasur@mail.uz", "+998977001122"][i], mode: "mock" })),
    };
  if (p === "/api/v1/admin/leads") {
    const kind = query.get("kind");
    const items = leads.filter((l) => !kind || (kind === "org" ? l.kind === "university" || l.kind === "school" : l.kind === kind));
    return { new_counts: { university: 1, api: 1, contact: 1 }, items };
  }
  if (/^\/api\/v1\/admin\/leads\/[^/]+$/.test(p)) return { id: p.split("/").pop(), status: payload.status ?? "new", note: "" };
  if (p === "/api/v1/admin/analytics")
    return {
      days: Number(query.get("days") ?? 30),
      demo: {
        checks: 1840,
        devices: 1215,
        by_day: Array.from({ length: 14 }, (_, i) => ({ date: ago(13 - i).slice(0, 10), count: 80 + Math.round(60 * Math.sin(i / 2) + i * 4) })),
        by_language: [
          { language: "uz-Latn", count: 1012 },
          { language: "ru", count: 590 },
          { language: "uz-Cyrl", count: 148 },
          { language: "en", count: 90 },
        ],
      },
      registrations: { individual: 214, teacher: 96, org: 7, developer: 11 },
      teachers: { verified_total: 71, verified_in_period: 38, pending: 2, by_method: { email: 41, invite: 19, document: 11 } },
      purchases: [
        { package_code: "single", count: 22, revenue: 440000 },
        { package_code: "pack3", count: 13, revenue: 650000 },
        { package_code: "pack10", count: 6, revenue: 840000 },
      ],
      conversion: { demo_devices: 1215, registered_devices: 183, paid_devices: 39, demo_to_registration: 15.1, demo_to_payment: 3.2 },
      teacher_retention: { week2: { cohort: 54, retained: 31, rate: 57.4 }, week4: { cohort: 32, retained: 14, rate: 43.8 } },
    };

  return undefined;
}

/** Доп. поля отчёта: самопроверка видит ИИ только по разделам. */
export function demoReportExtras() {
  const u = currentUser();
  return { ai_sections: aiSections, ai_highlight_allowed: u?.role !== "user", origin: u?.role === "user" ? "self" : "teacher" };
}
