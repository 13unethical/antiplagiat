"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { DICT } from "./dict";

export type Lang = "ru" | "uz" | "en";

export const LANGS: { key: Lang; short: string; name: string }[] = [
  { key: "ru", short: "Рус", name: "Русский" },
  { key: "uz", short: "Oʻzb", name: "Oʻzbekcha" },
  { key: "en", short: "Eng", name: "English" },
];

const LOCALES: Record<Lang, string> = { ru: "ru-RU", uz: "uz-Latn-UZ", en: "en-GB" };
const COL: Record<Exclude<Lang, "ru">, 0 | 1> = { uz: 0, en: 1 };

type Vars = Record<string, string | number>;

function fill(s: string, vars?: Vars) {
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m)) : s;
}

function pick(forms: string[], n: number, lang: Lang) {
  if (forms.length === 1) return forms[0];
  if (lang === "ru") {
    const a = Math.abs(n) % 100;
    const b = a % 10;
    if (a > 10 && a < 20) return forms[2] ?? forms[1];
    if (b === 1) return forms[0];
    if (b >= 2 && b <= 4) return forms[1];
    return forms[2] ?? forms[1];
  }
  return n === 1 ? forms[0] : forms[1] ?? forms[0];
}

function makeT(lang: Lang) {
  const tr = (ru: string) => (lang === "ru" ? ru : DICT[ru]?.[COL[lang]] ?? ru);
  const t = (ru: string, vars?: Vars) => fill(tr(ru), vars);
  // Формы через «|»: «работа|работы|работ». В словаре — формы для uz (одна) и en (две)
  const p = (n: number, ru: string) => pick(tr(ru).split("|"), n, lang);
  const locale = LOCALES[lang];
  const num = (n: number) => n.toLocaleString(locale);
  const pct = (n: number, digits = 1) =>
    n.toLocaleString(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  /** 0 → «0»; (0,1) → «<1»; ≥1 → обычное округление до целого (не ceil). */
  const pctHeadline = (n: number) => {
    if (!Number.isFinite(n) || n <= 0) return "0";
    if (n < 1) return "<1";
    return String(Math.round(n));
  };
  const date = (d: string | number | Date, opts?: Intl.DateTimeFormatOptions) =>
    new Date(d).toLocaleDateString(locale, opts);
  const dateTime = (d: string | number | Date, opts?: Intl.DateTimeFormatOptions) =>
    new Date(d).toLocaleString(locale, opts);
  const time = (d: string | number | Date) => new Date(d).toLocaleTimeString(locale);
  // Тексты публичного сайта — прямо в разметке: L(ru, uz, en)
  const L = (ru: string, uz: string, en: string) => (lang === "ru" ? ru : lang === "uz" ? uz : en);
  return { lang, t, p, num, pct, pctHeadline, date, dateTime, time, locale, L };
}

type I18n = ReturnType<typeof makeT> & { setLang: (l: Lang) => void };

const Ctx = createContext<I18n | null>(null);

export function LangProvider({ initial, children }: { initial: Lang; children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initial);

  const setLang = useCallback((l: Lang) => {
    document.cookie = `lang=${l}; path=/; max-age=31536000; samesite=lax`;
    document.documentElement.lang = l;
    setLangState(l);
  }, []);

  const value = useMemo(() => ({ ...makeT(lang), setLang }), [lang, setLang]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useT() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useT вне LangProvider");
  return v;
}

export function LangSwitch({ className = "" }: { className?: string }) {
  const { lang, setLang, t } = useT();
  return (
    <div
      role="radiogroup"
      aria-label={t("Язык интерфейса")}
      className={`grid grid-cols-3 p-0.5 rounded-[10px] bg-[#e7e7ea] text-xs font-medium ${className}`}
    >
      {LANGS.map((l) => (
        <button
          key={l.key}
          type="button"
          role="radio"
          aria-checked={lang === l.key}
          title={l.name}
          lang={l.key}
          onClick={() => setLang(l.key)}
          className={`h-7 px-2.5 rounded-lg transition-colors ${
            lang === l.key
              ? "bg-white text-gray-900 shadow-[0_1px_2px_rgba(24,24,27,0.08)]"
              : "text-gray-600 hover:text-gray-900"
          }`}
        >
          {l.short}
        </button>
      ))}
    </div>
  );
}
