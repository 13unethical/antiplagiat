import { apiFetch, ApiError } from "./api";
import type { Limits, Package } from "./public";

export interface Lot {
  id: string;
  source: "purchase" | "bonus";
  credits_total: number;
  credits_left: number;
  created_at: string;
  expires_at: string;
  expired: boolean;
}

export interface TeacherUsage {
  verification_status: string;
  week_used: number;
  week_limit: number;
  week_resets_at: string;
}

export interface BillingSummary {
  balance: number;
  lots: Lot[];
  packages: Package[];
  limits: Limits;
  payments_mode: "mock" | "live";
  payments_open?: boolean;
  teacher?: TeacherUsage;
}

export interface Payment {
  id: string;
  package_code: string;
  credits: number;
  amount: number;
  currency: string;
  provider: "payme" | "click";
  status: "pending" | "paid" | "failed" | "cancelled";
  receipt_no: string | null;
  created_at: string;
  paid_at: string | null;
  payer?: string | null;
  payments_mode?: "mock" | "live";
}

export const getSummary = () => apiFetch<BillingSummary>("/api/v1/billing/summary");

export async function startCheckout(packageCode: string, provider: "payme" | "click", next?: string) {
  const p = await apiFetch<Payment & { checkout_url: string }>("/api/v1/billing/checkout", {
    method: "POST",
    body: JSON.stringify({ package_code: packageCode, provider }),
  });
  let url = p.checkout_url;
  if (next && url.includes("/pay/")) url += `?next=${encodeURIComponent(next)}`;
  window.location.href = url;
}

/** 402 insufficient_credits:need:have → {need, have} */
export function parseInsufficient(e: unknown): { need: number; have: number } | null {
  if (!(e instanceof ApiError) || !e.message.startsWith("insufficient_credits")) return null;
  const [, need, have] = e.message.split(":");
  return { need: Number(need) || 1, have: Number(have) || 0 };
}

export function packageName(code: string, credits: number, L: (ru: string, uz: string, en: string) => string) {
  return L(`${credits} ${ruChecks(credits)}`, `${credits} ta tekshiruv`, credits === 1 ? "1 check" : `${credits} checks`);
}

export function ruChecks(n: number) {
  const a = n % 100;
  const b = n % 10;
  if (a > 10 && a < 20) return "проверок";
  if (b === 1) return "проверка";
  if (b >= 2 && b <= 4) return "проверки";
  return "проверок";
}

export function paymentStatus(
  status: Payment["status"],
  L: (ru: string, uz: string, en: string) => string,
): ["green" | "amber" | "gray" | "red", string] {
  switch (status) {
    case "paid":
      return ["green", L("Оплачен", "Toʻlangan", "Paid")];
    case "pending":
      return ["amber", L("Ожидает оплаты", "Toʻlov kutilmoqda", "Awaiting payment")];
    case "cancelled":
      return ["gray", L("Отменён", "Bekor qilingan", "Cancelled")];
    default:
      return ["red", L("Ошибка", "Xatolik", "Failed")];
  }
}
