"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { getUser } from "@/lib/auth";
import { getSummary, packageName, parseInsufficient, ruChecks, startCheckout, type BillingSummary } from "@/lib/billing";
import { useT } from "@/lib/i18n";
import { clearPendingDeep, formatSum, loadPendingDeep, pendingToFile, type PendingDeep } from "@/lib/public";
import { Icon } from "../../(app)/ui";
import { Card } from "../site";

function DeepReport() {
  const { L, num, locale } = useT();
  const router = useRouter();
  const go = useSearchParams().get("go") === "1";
  const started = useRef(false);
  const [pending, setPending] = useState<PendingDeep | null | undefined>(undefined);
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [code, setCode] = useState("single");
  const [provider, setProvider] = useState<"payme" | "click">("payme");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const p = loadPendingDeep();
    setPending(p);
    const user = getUser();
    if (!user) {
      router.replace(`/login?next=${encodeURIComponent("/deep?go=1")}`);
      return;
    }
    if (user.role === "superadmin" || user.role === "school_admin") {
      router.replace("/home");
      return;
    }
    getSummary().then(setSummary).catch(() => {});
  }, [router]);

  const words = pending?.text ? (pending.text.trim().match(/\S+/g) ?? []).length : null;
  const limits = summary?.limits;
  const need = words != null && limits ? (words > limits.words_per_credit ? limits.max_credits_per_check : 1) : 1;
  const weekLeft = summary?.teacher ? Math.max(0, summary.teacher.week_limit - summary.teacher.week_used) : 0;
  const enough = summary ? !!getUser()?.org_id || weekLeft > 0 || summary.balance >= need : false;
  const sum = L("сум", "soʻm", "UZS");

  async function run() {
    if (!pending) return;
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      if (pending.text) form.append("text_content", pending.text);
      else {
        const file = await pendingToFile(pending);
        if (!file) {
          setError(L("Файл слишком большой для переноса — загрузите его заново.", "Fayl koʻchirish uchun juda katta — uni qayta yuklang.", "The file is too large to carry over. Please upload it again."));
          setBusy(false);
          return;
        }
        form.append("file", file);
      }
      const res = await apiFetch<{ id: string }>("/api/v1/checks", { method: "POST", body: form });
      clearPendingDeep();
      router.push(`/checks/${res.id}`);
    } catch (e) {
      const ins = parseInsufficient(e);
      if (ins) {
        setSummary((s) => (s ? { ...s, balance: ins.have } : s));
        setError(L(`Нужно ${ins.need} ${ruChecks(ins.need)}, на балансе ${ins.have}.`, `${ins.need} ta tekshiruv kerak, balansda ${ins.have}.`, `You need ${ins.need} checks and have ${ins.have}.`));
      } else {
        setError(L("Не удалось запустить проверку.", "Tekshiruvni boshlab boʻlmadi.", "Couldn’t start the check."));
      }
      setBusy(false);
    }
  }

  useEffect(() => {
    if (go && pending && summary && enough && !started.current) {
      started.current = true;
      run();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [go, pending, summary, enough]);

  async function buy() {
    setBusy(true);
    try {
      await startCheckout(code, provider, "/deep?go=1");
    } catch {
      setError(L("Не удалось создать платёж.", "Toʻlovni yaratib boʻlmadi.", "Couldn’t create the payment."));
      setBusy(false);
    }
  }

  if (pending === undefined || !summary) {
    return <div className="max-w-2xl mx-auto px-4 py-16 text-sm text-gray-500">{L("Загрузка…", "Yuklanmoqda…", "Loading…")}</div>;
  }

  return (
    <div className="max-w-2xl mx-auto px-4 py-12 md:py-16">
      <h1 className="text-[28px] md:text-[36px] leading-tight font-semibold tracking-tight">{L("Полный отчёт", "Toʻliq hisobot", "Full report")}</h1>
      <p className="mt-3 text-base text-gray-600">
        {L(
          "ИИ-анализ по разделам работы и антиплагиат по интернету, научным и узбекским источникам. Работа не попадёт в базу сравнения.",
          "Ish boʻlimlari boʻyicha SI tahlili va internet, ilmiy va oʻzbek manbalari boʻyicha antiplagiat. Ish solishtirish bazasiga tushmaydi.",
          "AI analysis by section and a plagiarism check against the web, academic and Uzbek sources. Your paper won’t be added to the comparison database.",
        )}
      </p>

      <Card className="mt-8 p-5">
        {pending ? (
          <div className="flex items-start gap-3">
            <Icon name="doc" className="text-blue-600 mt-0.5" />
            <div className="min-w-0">
              <p className="text-sm font-medium truncate">{pending.fileName ?? L("Вставленный текст", "Joylashtirilgan matn", "Pasted text")}</p>
              <p className="text-xs text-gray-500">
                {words != null ? `${num(words)} ${L("слов", "soʻz", "words")} · ` : ""}
                {L(`спишется ${need} ${ruChecks(need)}`, `${need} ta tekshiruv sarflanadi`, `uses ${need} check${need > 1 ? "s" : ""}`)}
              </p>
            </div>
          </div>
        ) : (
          <p className="text-sm text-gray-600">
            {L("Работа для проверки не найдена.", "Tekshiriladigan ish topilmadi.", "No paper found to check.")}{" "}
            <Link href="/home" className="link">{L("Загрузить работу", "Ishni yuklash", "Upload a paper")}</Link>
          </p>
        )}
        <div className="mt-4 pt-4 border-t flex items-center justify-between text-sm">
          <span className="text-gray-600">{L("На балансе", "Balansda", "Your balance")}</span>
          <span className="font-semibold tabular">{num(summary.balance)} {L(ruChecks(summary.balance), "ta tekshiruv", "checks")}</span>
        </div>
      </Card>

      {enough ? (
        <button type="button" className="btn btn-primary h-11 px-6 mt-6" disabled={busy || !pending} onClick={run}>
          {busy ? L("Запускаем…", "Boshlanmoqda…", "Starting…") : L("Получить отчёт", "Hisobotni olish", "Get the report")}
        </button>
      ) : (
        <div className="mt-6 space-y-5">
          <fieldset>
            <legend className="field-label">{L("Выберите пакет", "Paketni tanlang", "Choose a package")}</legend>
            <div className="grid sm:grid-cols-3 gap-2">
              {summary.packages.map((p) => (
                <label key={p.code} className={`block rounded-[12px] p-4 cursor-pointer transition-colors ${code === p.code ? "bg-blue-50 ring-2 ring-blue-600" : "bg-gray-100 hover:bg-gray-200/70"}`}>
                  <input type="radio" name="pkg" className="sr-only" checked={code === p.code} onChange={() => setCode(p.code)} />
                  <span className="block text-sm font-medium">{packageName(p.code, p.credits, L)}</span>
                  <span className="block mt-1 text-lg font-semibold tabular">
                    {formatSum(p.price, locale)} <span className="text-xs font-normal text-gray-500">{sum}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="flex flex-wrap items-center gap-2">
            {(["payme", "click"] as const).map((pv) => (
              <label key={pv} className={`h-10 px-5 inline-flex items-center rounded-[12px] cursor-pointer font-semibold transition-colors ${provider === pv ? "bg-blue-50 ring-2 ring-blue-600" : "bg-gray-100 hover:bg-gray-200/70"}`}>
                <input type="radio" name="pv" className="sr-only" checked={provider === pv} onChange={() => setProvider(pv)} />
                <span className={pv === "payme" ? "text-[#33cccc]" : "text-[#0073ff]"}>{pv === "payme" ? "Payme" : "Click"}</span>
              </label>
            ))}
            <button type="button" className="btn btn-primary h-10 px-5" disabled={busy || summary.payments_open === false} onClick={buy}>
              {summary.payments_open === false
                ? L("Оплата скоро", "Toʻlov tez orada", "Payment coming soon")
                : L("Перейти к оплате", "Toʻlovga oʻtish", "Continue to payment")}
            </button>
          </div>
          <p className="text-xs text-gray-500">
            {summary.payments_open === false
              ? L("Онлайн-оплату подключим позже.", "Onlayn toʻlov keyinroq ulanadi.", "Online payment will be connected later.")
              : L("Оплату подключим после регистрации ООО. Сейчас тестовая касса, деньги не списываются.", "Toʻlov MChJ roʻyxatdan oʻtgach ulanadi. Hozir test kassasi, pul yechilmaydi.", "Payment will be connected after the company is registered. This is a test checkout; no money is charged.")}
          </p>
        </div>
      )}
      {error && <p role="alert" className="mt-4 text-sm text-red-700">{error}</p>}
    </div>
  );
}

export default function DeepReportPage() {
  return (
    <Suspense>
      <DeepReport />
    </Suspense>
  );
}
