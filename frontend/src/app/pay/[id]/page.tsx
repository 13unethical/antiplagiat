"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { getUser } from "@/lib/auth";
import { packageName, type Payment } from "@/lib/billing";
import { LangSwitch, useT } from "@/lib/i18n";
import { formatSum } from "@/lib/public";
import { Logo } from "../../(app)/ui";

// Тестовая касса (PAYMENTS_MODE=mock): имитирует страницу Payme / Click.
function MockCheckout({ id }: { id: string }) {
  const { L, locale } = useT();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const [p, setP] = useState<Payment | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!getUser()) {
      router.replace(`/login?next=${encodeURIComponent(`/pay/${id}`)}`);
      return;
    }
    apiFetch<Payment>(`/api/v1/billing/payments/${id}`).then(setP).catch(() => setError(L("Платёж не найден", "Toʻlov topilmadi", "Payment not found")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, router]);

  const done = (dest: string) => router.replace(next && next.startsWith("/") ? next : dest);

  async function pay() {
    setBusy(true);
    try {
      await apiFetch(`/api/v1/billing/payments/${id}/mock-pay`, { method: "POST" });
      done(`/account/payments/${id}`);
    } catch {
      setError(L("Оплата не прошла", "Toʻlov amalga oshmadi", "The payment didn’t go through"));
      setBusy(false);
    }
  }

  async function cancel() {
    setBusy(true);
    await apiFetch(`/api/v1/billing/payments/${id}/cancel`, { method: "POST" }).catch(() => {});
    router.replace("/account");
  }

  const brand = p?.provider === "click" ? { name: "Click", color: "#0073ff" } : { name: "Payme", color: "#33cccc" };

  return (
    <div className="min-h-screen flex flex-col items-center px-4 py-10">
      <div className="w-full max-w-sm flex items-center justify-between mb-8">
        <Logo className="h-7" />
        <LangSwitch />
      </div>
      <div className="w-full max-w-sm bg-surface border rounded-2xl shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b flex items-center justify-between">
          <span className="text-lg font-semibold" style={{ color: brand.color }}>{brand.name}</span>
          <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 ">
            {L("тестовая оплата", "test toʻlovi", "test payment")}
          </span>
        </div>
        {p ? (
          <div className="p-6 space-y-5">
            <div>
              <p className="text-xs text-gray-500">{L("К оплате", "Toʻlov uchun", "Amount due")}</p>
              <p className="text-[32px] leading-tight font-semibold tracking-tight tabular">
                {formatSum(p.amount, locale)} <span className="text-base font-medium text-gray-500">{L("сум", "soʻm", "UZS")}</span>
              </p>
              <p className="text-sm text-gray-600">Markly — {packageName(p.package_code, p.credits, L)}</p>
            </div>
            {p.status === "pending" ? (
              <>
                <p className="text-sm text-gray-600">
                  {L(
                    "Оплату подключим после регистрации ООО. Это тестовая касса: карты не запрашиваются, деньги не списываются.",
                    "Toʻlov MChJ roʻyxatdan oʻtgach ulanadi. Bu test kassasi: kartalar soʻralmaydi, pul yechilmaydi.",
                    "Payment will be connected after the company is registered. This is a test checkout: no card is requested and no money is charged.",
                  )}
                </p>
                <div className="grid gap-2">
                  <button type="button" className="btn btn-primary h-10" onClick={pay} disabled={busy}>
                    {L("Оплатить", "Toʻlash", "Pay")}
                  </button>
                  <button type="button" className="btn btn-secondary h-10" onClick={cancel} disabled={busy}>
                    {L("Отменить", "Bekor qilish", "Cancel")}
                  </button>
                </div>
              </>
            ) : (
              <button type="button" className="btn btn-secondary h-10 w-full" onClick={() => done("/account")}>
                {p.status === "paid" ? L("Уже оплачено — продолжить", "Allaqachon toʻlangan — davom etish", "Already paid, continue") : L("Платёж закрыт", "Toʻlov yopilgan", "Payment closed")}
              </button>
            )}
          </div>
        ) : (
          <p className="p-6 text-sm text-gray-500">{error || L("Загрузка…", "Yuklanmoqda…", "Loading…")}</p>
        )}
        {error && p && <p role="alert" className="px-6 pb-6 text-sm text-red-700">{error}</p>}
      </div>
    </div>
  );
}

export default function PayPage({ params }: { params: { id: string } }) {
  return (
    <Suspense>
      <MockCheckout id={params.id} />
    </Suspense>
  );
}
