"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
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

// Браузеры не знают узбекских месяцев («M12 2»), а Node знает — пишем сами, чтобы совпадало везде
const UZ_MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"];
const UZ_MONTHS_SHORT = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];
const UZ_WEEKDAYS = ["yakshanba", "dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba"];

function uzDate(d: string | number | Date, opts: Intl.DateTimeFormatOptions | undefined, withTime: boolean) {
  const dt = new Date(d);
  if (!opts || opts.month === undefined || opts.month === "numeric" || opts.month === "2-digit")
    return withTime ? dt.toLocaleString("ru-RU", opts) : dt.toLocaleDateString("ru-RU", opts);
  const month = (opts.month === "long" ? UZ_MONTHS : UZ_MONTHS_SHORT)[dt.getMonth()];
  let out = opts.day ? `${dt.getDate()}-${month}` : month;
  if (opts.year) out += ` ${dt.getFullYear()}`;
  if (opts.weekday) out = `${UZ_WEEKDAYS[dt.getDay()]}, ${out}`;
  if (opts.hour) out += `, ${dt.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}`;
  return out;
}

function makeT(lang: Lang) {
  const tr = (ru: string) => (lang === "ru" ? ru : DICT[ru]?.[COL[lang]] ?? ru);
  const t = (ru: string, vars?: Vars) => fill(tr(ru), vars);
  // Формы через «|»: «работа|работы|работ». В словаре — формы для uz (одна) и en (две)
  const p = (n: number, ru: string) => pick(tr(ru).split("|"), n, lang);
  const locale = LOCALES[lang];
  // В браузерах нет данных для uz-UZ (выходит «25,000»), а на сервере есть — числа как в ru: «25 000», «3,5»
  const numLocale = lang === "uz" ? "ru-RU" : locale;
  const num = (n: number) => n.toLocaleString(numLocale);
  const pct = (n: number, digits = 1) =>
    n.toLocaleString(numLocale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  /** 0 → «0»; (0,1) → «<1»; ≥1 → обычное округление до целого (не ceil). */
  const pctHeadline = (n: number) => {
    if (!Number.isFinite(n) || n <= 0) return "0";
    if (n < 1) return "<1";
    return String(Math.round(n));
  };
  const date = (d: string | number | Date, opts?: Intl.DateTimeFormatOptions) =>
    lang === "uz" ? uzDate(d, opts, false) : new Date(d).toLocaleDateString(locale, opts);
  const dateTime = (d: string | number | Date, opts?: Intl.DateTimeFormatOptions) =>
    lang === "uz" ? uzDate(d, opts, true) : new Date(d).toLocaleString(locale, opts);
  const time = (d: string | number | Date) => new Date(d).toLocaleTimeString(numLocale);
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

export function LangSwitch({ className = "", up = false, dark = false }: { className?: string; up?: boolean; dark?: boolean }) {
  const { lang, setLang, t } = useT();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const current = LANGS.find((l) => l.key === lang)!;

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const pos = /\b(fixed|absolute)\b/.test(className) ? "" : "relative";
  return (
    <div ref={root} className={`${pos} ${className}`}>
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={t("Язык интерфейса")}
        onClick={() => setOpen(!open)}
        className={`w-full h-9 pl-3 pr-2.5 inline-flex items-center gap-1.5 rounded-[12px] text-sm font-medium transition-colors ${dark ? `text-white/85 hover:text-white hover:bg-white/10 ${open ? "bg-white/15 text-white" : ""}` : `text-gray-700 hover:text-gray-900 hover:bg-gray-200/60 ${open ? "bg-gray-200 text-gray-900" : ""}`}`}
      >
        <svg viewBox="0 0 24 24" width={16} height={16} aria-hidden className={`shrink-0 ${dark ? "text-white/60" : "text-gray-500"}`} fill="none" stroke="currentColor" strokeWidth={1.5}>
          <circle cx="12" cy="12" r="9" />
          <path d="M3 12h18M12 3c2.5 2.6 3.75 5.6 3.75 9S14.5 18.4 12 21M12 3C9.5 5.6 8.25 8.6 8.25 12S9.5 18.4 12 21" />
        </svg>
        <span className="flex-1 text-left" lang={current.key}>{current.short}</span>
        <svg viewBox="0 0 24 24" width={14} height={14} aria-hidden className={`shrink-0 transition-transform ${dark ? "text-white/60" : "text-gray-500"} ${open ? "rotate-180" : ""}`} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
      {open && (
        <ul
          role="listbox"
          aria-label={t("Язык интерфейса")}
          className={`absolute right-0 z-40 min-w-[160px] w-full p-1 bg-surface rounded-xl border shadow-[0_8px_24px_rgba(24,24,27,0.12)] ${up ? "bottom-full mb-1" : "top-full mt-1"}`}
        >
          {LANGS.map((l) => (
            <li key={l.key}>
              <button
                type="button"
                role="option"
                aria-selected={lang === l.key}
                lang={l.key}
                onClick={() => {
                  setLang(l.key);
                  setOpen(false);
                }}
                className={`w-full h-8 px-2.5 flex items-center gap-2 rounded-lg text-sm text-left hover:bg-gray-100 ${lang === l.key ? "font-medium text-gray-900" : "text-gray-700"}`}
              >
                <span className="flex-1">{l.name}</span>
                {lang === l.key && (
                  <svg viewBox="0 0 24 24" width={16} height={16} aria-hidden className="text-blue-600" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
                    <path d="m5 12 5 5 9-10" />
                  </svg>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
