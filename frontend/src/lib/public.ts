// Публичный сайт: устройство, капча, демо-проверка ИИ, заявки
import { ApiError, apiFetch } from "./api";
import { DEMO, demoData } from "./demo";

// Базовый URL API: из окружения; в продакшен-сборке без переменной — боевой домен
export const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || (process.env.NODE_ENV === "production" ? "https://api.markly.study" : "http://localhost:8000");

export function deviceId(): string {
  try {
    let id = localStorage.getItem("markly_device");
    if (!id) {
      id = crypto.randomUUID().replace(/-/g, "");
      localStorage.setItem("markly_device", id);
    }
    return id;
  } catch {
    return "nostorage-" + Math.random().toString(36).slice(2, 12);
  }
}

export interface PublicConfig {
  demo: { max_words: number; daily_limit: number };
  captcha: { provider: "mock" | "turnstile"; site_key: string; ready?: boolean };
  packages?: Package[];
  limits?: Limits;
  dev?: boolean;
  payments_open?: boolean;
}

export interface Package {
  code: string;
  credits: number;
  price: number;
}

export interface Limits {
  words_per_credit: number;
  max_credits_per_check: number;
  credits_valid_days: number;
  teacher_free_weekly: number;
  teacher_invites_limit: number;
  api_test_free_checks: number;
}

/** Прайс API (черновик из business_model): услуги и комбо. */
export type ApiServiceCode = "ai" | "bypass" | "plagiarism" | "pdf";
export type ApiBundleCode = "essay" | "antiplagiat" | "full";

export interface ApiService {
  code: ApiServiceCode;
  price: number;
  /** Доп. к другой услуге (PDF к отчёту). */
  addon?: boolean;
  mode: "sync" | "async" | "file";
}

export interface ApiBundle {
  code: ApiBundleCode;
  price: number;
  services: ApiServiceCode[];
  featured?: boolean;
}

export const API_WORD_LIMITS = { fast: 5000, plagiarism: 25000 } as const;

export const API_SERVICES: ApiService[] = [
  { code: "ai", price: 50, mode: "sync" },
  { code: "bypass", price: 20, mode: "sync" },
  { code: "plagiarism", price: 4930, mode: "async" },
  { code: "pdf", price: 5, addon: true, mode: "file" },
];

export const API_BUNDLES: ApiBundle[] = [
  { code: "essay", price: 70, services: ["ai", "bypass"] },
  { code: "antiplagiat", price: 4950, services: ["plagiarism", "bypass"] },
  { code: "full", price: 5000, services: ["ai", "bypass", "plagiarism"], featured: true },
];

/** Оценка объёма для калькулятора на /api (запросов в месяц). */
export const API_VOLUME_OPTIONS = [100, 500, 1000, 5000, 10000] as const;

const SERVICE_PRICE = Object.fromEntries(API_SERVICES.map((s) => [s.code, s.price])) as Record<
  ApiServiceCode,
  number
>;

/** Цена запроса: комбо, если набор совпал; иначе сумма услуг. */
export function priceForServices(codes: ApiServiceCode[]): number {
  const set = new Set(codes);
  const sorted = [...set].sort();
  for (const b of API_BUNDLES) {
    const bs = [...b.services].sort();
    if (bs.length === sorted.length && bs.every((c, i) => c === sorted[i])) return b.price;
  }
  return sorted.reduce((n, c) => n + SERVICE_PRICE[c], 0);
}

export function matchBundle(codes: ApiServiceCode[]): ApiBundle | null {
  const sorted = [...new Set(codes)].sort();
  return (
    API_BUNDLES.find((b) => {
      const bs = [...b.services].sort();
      return bs.length === sorted.length && bs.every((c, i) => c === sorted[i]);
    }) ?? null
  );
}

export const DEFAULT_CONFIG: PublicConfig = {
  demo: { max_words: 3000, daily_limit: 5 },
  captcha: { provider: "turnstile", site_key: "", ready: false },
  packages: [
    { code: "single", credits: 1, price: 20000 },
    { code: "pack3", credits: 3, price: 50000 },
    { code: "pack10", credits: 10, price: 140000 },
  ],
  limits: {
    words_per_credit: 25000,
    max_credits_per_check: 2,
    credits_valid_days: 365,
    teacher_free_weekly: 10,
    teacher_invites_limit: 10,
    api_test_free_checks: 100,
  },
  dev: false,
  payments_open: false,
};

export async function getPublicConfig(): Promise<PublicConfig> {
  if (DEMO) return { ...DEFAULT_CONFIG, ...(demoData("/api/v1/public/config") as PublicConfig) };
  try {
    const res = await fetch(`${BASE_URL}/api/v1/public/config`);
    if (!res.ok) return DEFAULT_CONFIG;
    const data = await res.json();
    return { ...DEFAULT_CONFIG, ...data };
  } catch {
    return DEFAULT_CONFIG;
  }
}

export interface DemoResult {
  id?: string;
  status?: "pending" | "processing" | "done" | "failed";
  beta?: boolean;
  ai_percent: number;
  language: string;
  total_words: number;
  analyzed_words: number;
  truncated: boolean;
  remaining: number;
  /** Проверенный (нормализованный) текст — для подсветки ИИ. */
  text?: string;
  /** Диапазоны [start, end) в `text`, похожие на ИИ. */
  ai_spans?: [number, number][];
  highlight?: boolean;
}

async function readError(res: Response): Promise<never> {
  let detail = `HTTP ${res.status}`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") detail = body.detail;
  } catch {
    /* ignore */
  }
  throw new ApiError(res.status, detail);
}

export async function demoQuota(): Promise<{ limit: number; remaining: number } | null> {
  if (DEMO) return demoData("/api/v1/public/demo/quota") as { limit: number; remaining: number };
  try {
    const res = await fetch(`${BASE_URL}/api/v1/public/demo/quota?device_id=${deviceId()}`);
    return res.ok ? res.json() : null;
  } catch {
    return null;
  }
}

export async function runDemo(input: { text?: string; file?: File | null; captcha: string; page: string }): Promise<DemoResult> {
  if (DEMO) {
    await new Promise((r) => setTimeout(r, 700));
    return demoData("/api/v1/public/demo", "POST") as DemoResult;
  }
  const fd = new FormData();
  fd.append("device_id", deviceId());
  fd.append("captcha_token", input.captcha);
  fd.append("page", input.page);
  if (input.file) fd.append("file", input.file);
  else fd.append("text", input.text ?? "");
  const res = await fetch(`${BASE_URL}/api/v1/public/demo`, { method: "POST", body: fd });
  if (!res.ok) return readError(res);
  const posted = (await res.json()) as DemoResult;
  if (posted.status === "done" || typeof posted.ai_percent === "number") return posted;
  if (!posted.id) throw new ApiError(500, "demo_failed");
  for (let i = 0; i < 120; i++) {
    await new Promise((r) => setTimeout(r, 1000));
    const poll = await fetch(`${BASE_URL}/api/v1/public/demo/${posted.id}?device_id=${deviceId()}`);
    if (!poll.ok) return readError(poll);
    const body = (await poll.json()) as DemoResult;
    if (body.status === "done") return { ...posted, ...body, remaining: posted.remaining };
    if (body.status === "failed") throw new ApiError(500, "demo_failed");
  }
  throw new ApiError(504, "demo_timeout");
}

// Быстрая проверка ИИ в кабинете (вошедшие): без капчи и устройства, кредиты не списываются
export interface QuickQuota {
  limit: number;
  remaining: number;
  max_words: number;
  highlight: boolean;
  tier: "user" | "teacher" | "guest";
}

export async function quickQuota(): Promise<QuickQuota | null> {
  if (DEMO) return { limit: 20, remaining: 20, max_words: 2000, highlight: true, tier: "teacher" };
  try {
    return await apiFetch<QuickQuota>("/api/v1/quick/ai/quota");
  } catch {
    return null;
  }
}

export async function runQuickAi(input: { text?: string; file?: File | null }): Promise<DemoResult> {
  if (DEMO) {
    await new Promise((r) => setTimeout(r, 700));
    const text = (input.text ?? "").trim();
    const base = demoData("/api/v1/public/demo", "POST") as DemoResult;
    return text ? { ...base, text, ai_spans: [[0, Math.min(text.length, 120)]], highlight: true } : base;
  }
  const fd = new FormData();
  if (input.file) fd.append("file", input.file);
  else fd.append("text", input.text ?? "");
  return apiFetch<DemoResult>("/api/v1/quick/ai", { method: "POST", body: fd });
}

export async function sendLead(data: Record<string, string | number | null>): Promise<void> {
  if (DEMO) return;
  const res = await fetch(`${BASE_URL}/api/v1/public/leads`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) return readError(res);
}

// Текст/файл для полного отчёта переживает переход на вход и оплату
const PENDING_KEY = "markly_pending_deep";

export interface PendingDeep {
  text?: string;
  fileName?: string;
  fileData?: string; // data URL
  createdAt: number;
}

export async function savePendingDeep(text: string, file: File | null): Promise<void> {
  const item: PendingDeep = { createdAt: Date.now() };
  if (file) {
    item.fileName = file.name;
    if (file.size <= 4 * 1024 * 1024) {
      item.fileData = await new Promise<string>((resolve, reject) => {
        const r = new FileReader();
        r.onload = () => resolve(String(r.result));
        r.onerror = () => reject(r.error);
        r.readAsDataURL(file);
      });
    }
  } else {
    item.text = text;
  }
  try {
    sessionStorage.setItem(PENDING_KEY, JSON.stringify(item));
  } catch {
    /* слишком большой файл — попросим загрузить заново */
  }
}

export function loadPendingDeep(): PendingDeep | null {
  try {
    const raw = sessionStorage.getItem(PENDING_KEY);
    if (!raw) return null;
    const item = JSON.parse(raw) as PendingDeep;
    if (Date.now() - item.createdAt > 6 * 3600 * 1000) return null;
    return item;
  } catch {
    return null;
  }
}

export function clearPendingDeep() {
  try {
    sessionStorage.removeItem(PENDING_KEY);
  } catch {
    /* ignore */
  }
}

export async function pendingToFile(p: PendingDeep): Promise<File | null> {
  if (!p.fileData || !p.fileName) return null;
  const blob = await (await fetch(p.fileData)).blob();
  return new File([blob], p.fileName, { type: blob.type });
}

export function formatSum(n: number, locale: string) {
  return n.toLocaleString(locale.startsWith("uz") ? "ru-RU" : locale).replace(/,/g, " ");
}

export function langLabel(code: string, L: (ru: string, uz: string, en: string) => string) {
  switch (code) {
    case "uz-Latn":
      return L("узбекский (латиница)", "oʻzbek (lotin)", "Uzbek (Latin)");
    case "uz-Cyrl":
      return L("узбекский (кириллица)", "oʻzbek (kirill)", "Uzbek (Cyrillic)");
    case "ru":
      return L("русский", "rus", "Russian");
    case "en":
      return L("английский", "ingliz", "English");
    case "mixed":
      return L("смешанный", "aralash", "mixed");
    default:
      return L("не определён", "aniqlanmadi", "unknown");
  }
}
