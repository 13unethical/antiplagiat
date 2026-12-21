"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { getSummary, packageName, startCheckout, type BillingSummary } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { formatSum } from "@/lib/public";
import { Notice, PageHeader } from "../../ui";

function Buy() {
  const { L, locale } = useT();
  const params = useSearchParams();
  const next = params.get("next") ?? undefined;
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [code, setCode] = useState(params.get("package") ?? "single");
  const paymentsOpen = summary?.payments_open !== false;
  const payNote = paymentsOpen
    ? L(
        "Оплату подключим после регистрации ООО. Сейчас касса тестовая — деньги не списываются.",
        "Toʻlov MChJ roʻyxatdan oʻtgach ulanadi. Hozir test kassasi — pul yechilmaydi.",
        "Payment will be connected after the company is registered. This checkout is a test — no money is charged.",
      )
    : L("Онлайн-оплату подключим позже.", "Onlayn toʻlov keyinroq ulanadi.", "Online payment will be connected later.");
  const [provider, setProvider] = useState<"payme" | "click">("payme");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getSummary().then(setSummary).catch(() => {});
  }, []);

  const sum = L("сум", "soʻm", "UZS");
  const pkg = summary?.packages.find((p) => p.code === code);

  async function pay() {
    setBusy(true);
    setError("");
    try {
      await startCheckout(code, provider, next);
    } catch {
      setError(L("Не удалось создать платёж", "Toʻlovni yaratib boʻlmadi", "Couldn’t create the payment"));
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={L("Покупка проверок", "Tekshiruv sotib olish", "Buy checks")} />
      {error && <Notice kind="err">{error}</Notice>}
      <div className="px-4 md:px-6 py-6 max-w-2xl space-y-6">
        <fieldset>
          <legend className="field-label">{L("Пакет", "Paket", "Package")}</legend>
          <div className="grid sm:grid-cols-3 gap-2">
            {(summary?.packages ?? []).map((p) => (
              <label
                key={p.code}
                className={`block border rounded-xl p-4 cursor-pointer transition-colors ${code === p.code ? "border-transparent bg-blue-100" : "hover:border-gray-300"}`}
              >
                <input type="radio" name="pkg" className="sr-only" checked={code === p.code} onChange={() => setCode(p.code)} />
                <span className="block text-sm font-medium">{packageName(p.code, p.credits, L)}</span>
                <span className="block mt-1 text-lg font-semibold tabular">
                  {formatSum(p.price, locale)} <span className="text-xs font-normal text-gray-500">{sum}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="field-label">{L("Способ оплаты", "Toʻlov usuli", "Payment method")}</legend>
          <div className="grid grid-cols-2 gap-2 max-w-sm">
            {(["payme", "click"] as const).map((pv) => (
              <label
                key={pv}
                className={`h-12 flex items-center justify-center border rounded-xl cursor-pointer text-base font-semibold transition-colors ${
                  provider === pv ? "border-transparent bg-blue-100" : "hover:border-gray-300"
                }`}
              >
                <input type="radio" name="provider" className="sr-only" checked={provider === pv} onChange={() => setProvider(pv)} />
                <span className={pv === "payme" ? "text-[#33cccc]" : "text-[#0073ff]"}>{pv === "payme" ? "Payme" : "Click"}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="flex flex-wrap items-center gap-4 pt-2">
          <button type="button" className="btn btn-primary h-10 px-5" onClick={pay} disabled={busy || !pkg || !paymentsOpen}>
            {!paymentsOpen
              ? L("Оплата скоро", "Toʻlov tez orada", "Payment coming soon")
              : pkg
                ? L(`Оплатить ${formatSum(pkg.price, locale)} сум`, `${formatSum(pkg.price, locale)} soʻm toʻlash`, `Pay ${formatSum(pkg.price, locale)} UZS`)
                : L("Оплатить", "Toʻlash", "Pay")}
          </button>
          <span className="text-xs text-gray-500">{payNote}</span>
        </div>
      </div>
    </>
  );
}

export default function BuyPage() {
  return (
    <Suspense>
      <Buy />
    </Suspense>
  );
}
