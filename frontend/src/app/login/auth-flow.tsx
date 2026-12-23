"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch, ApiError } from "@/lib/api";
import { getUser, setAuth, type AuthUser } from "@/lib/auth";
import { LangSwitch, useT } from "@/lib/i18n";
import { deviceId } from "@/lib/public";
import { DEMO } from "@/lib/demo";
import { Logo } from "../(app)/ui";

interface Session {
  access_token: string;
  refresh_token: string;
  is_new: boolean;
  user: AuthUser;
}

interface Providers {
  mock: boolean;
  telegram_bot: string;
  google_client_id: string;
  sms: string;
  sms_ready?: boolean;
}

export function personalCabinet(user: AuthUser) {
  return user.role === "user" || (user.role === "teacher" && !user.org_id);
}

export function homeFor(user: AuthUser) {
  if (user.role === "superadmin") return "/super";
  if (user.role === "school_admin") return "/admin";
  if (user.role === "teacher" && user.org_id) return "/checks/new";
  return "/home";
}

function safeNext(next: string | null) {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
}

type Action = () => Promise<Session>;

const TG_ICON = (
  <svg viewBox="0 0 24 24" width={20} height={20} aria-hidden fill="currentColor">
    <path d="M21.9 4.3 18.6 20c-.2 1.1-.9 1.4-1.8.9l-5-3.7-2.4 2.3c-.3.3-.5.5-1 .5l.4-5.1 9.3-8.4c.4-.4-.1-.6-.6-.2L6 13.5l-5-1.6c-1.1-.3-1.1-1.1.2-1.6L20.4 3c.9-.3 1.7.2 1.5 1.3Z" />
  </svg>
);

const GOOGLE_ICON = (
  <svg viewBox="0 0 24 24" width={18} height={18} aria-hidden>
    <path fill="#4285F4" d="M22.5 12.3c0-.8-.1-1.5-.2-2.3H12v4.3h5.9a5 5 0 0 1-2.2 3.3v2.7h3.5c2.1-1.9 3.3-4.7 3.3-8Z" />
    <path fill="#34A853" d="M12 23c3 0 5.5-1 7.2-2.7l-3.5-2.7c-1 .7-2.2 1-3.7 1-2.9 0-5.3-1.9-6.2-4.5H2.2v2.8A11 11 0 0 0 12 23Z" />
    <path fill="#FBBC05" d="M5.8 14.1a6.6 6.6 0 0 1 0-4.2V7.1H2.2a11 11 0 0 0 0 9.8l3.6-2.8Z" />
    <path fill="#EA4335" d="M12 5.4c1.6 0 3 .6 4.2 1.6l3.1-3.1A11 11 0 0 0 2.2 7.1l3.6 2.8C6.7 7.3 9.1 5.4 12 5.4Z" />
  </svg>
);

/** Один экран: вход и регистрация — одно и то же. Роль не спрашиваем. */
export function AuthFlow({ next, invite }: { next?: string | null; invite?: string | null }) {
  const { L } = useT();
  const router = useRouter();
  const [showEmail, setShowEmail] = useState(false);
  const [providers, setProviders] = useState<Providers | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [phone, setPhone] = useState("+998 ");
  const [code, setCode] = useState("");
  const [codeSent, setCodeSent] = useState<{ dev_code?: string; exists: boolean } | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mockSocial, setMockSocial] = useState<"telegram" | "google" | null>(null);
  const [mockName, setMockName] = useState("");
  const [mockEmail, setMockEmail] = useState("");

  useEffect(() => {
    const u = getUser();
    // В демо-режиме getUser() всегда кто-то — страницы входа показываем как есть
    if (u && !DEMO) router.replace(safeNext(next ?? null) ?? homeFor(u));
    apiFetch<Providers>("/api/v1/auth/providers").then(setProviders).catch(() => setProviders(null));
  }, [router, next]);

  function profile() {
    return { device_id: deviceId(), invite_code: invite || undefined };
  }

  function finish(s: Session) {
    setAuth(s.access_token, s.refresh_token, s.user);
    router.replace(safeNext(next ?? null) ?? homeFor(s.user));
  }

  function message(e: unknown) {
    const c = e instanceof ApiError ? e.message : "";
    const map: Record<string, string> = {
      invalid_phone: L("Проверьте номер телефона.", "Telefon raqamini tekshiring.", "Please check the phone number."),
      otp_wrong: L("Неверный код.", "Kod notoʻgʻri.", "That code is wrong."),
      otp_expired: L("Код устарел — запросите новый.", "Kod eskirgan — yangisini soʻrang.", "The code has expired. Request a new one."),
      otp_attempts: L("Слишком много попыток. Запросите новый код.", "Urinishlar juda koʻp. Yangi kod soʻrang.", "Too many attempts. Request a new code."),
      otp_too_many: L("Слишком много кодов. Подождите 10 минут.", "Kodlar juda koʻp. 10 daqiqa kuting.", "Too many codes. Please wait 10 minutes."),
      email_taken: L("Неверный пароль для этого email.", "Bu email uchun parol notoʻgʻri.", "Wrong password for this email."),
      "Invalid email or password": L("Неверный email или пароль.", "Email yoki parol notoʻgʻri.", "Wrong email or password."),
      "Account is deactivated": L("Аккаунт отключён.", "Hisob oʻchirilgan.", "This account is disabled."),
      invite_invalid: L("Приглашение недействительно.", "Taklif yaroqsiz.", "This invitation isn’t valid."),
      sms_unavailable: L("SMS через Eskiz пока не подключено.", "Eskiz orqali SMS hali ulanmagan.", "Eskiz SMS is not connected yet."),
    };
    return map[c] ?? L("Не получилось. Попробуйте ещё раз.", "Boʻlmadi. Qayta urining.", "Something went wrong. Please try again.");
  }

  async function run(action: Action) {
    setError("");
    setBusy(true);
    try {
      finish(await action());
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  async function requestCode() {
    setError("");
    setBusy(true);
    try {
      const r = await apiFetch<{ dev_code?: string; exists: boolean }>("/api/v1/auth/otp/request", {
        method: "POST",
        body: JSON.stringify({ phone }),
      });
      setCodeSent(r);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  const verifyPhone: Action = () =>
    apiFetch<Session>("/api/v1/auth/otp/verify", { method: "POST", body: JSON.stringify({ phone, code, ...profile() }) });

  // Email: пробуем войти; если такого аккаунта нет — создаём
  const emailAction: Action = async () => {
    try {
      const tokens = await apiFetch<{ access_token: string; refresh_token: string }>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      const user = await apiFetch<AuthUser>("/api/v1/auth/me", { authToken: tokens.access_token });
      return { ...tokens, is_new: false, user };
    } catch (e) {
      if (!(e instanceof ApiError) || e.message !== "Invalid email or password") throw e;
      if (password.length < 8) throw new ApiError(400, "Invalid email or password");
      return apiFetch<Session>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password, ...profile() }),
      });
    }
  };

  const mockSocialAction: Action = () =>
    apiFetch<Session>("/api/v1/auth/mock-social", {
      method: "POST",
      body: JSON.stringify({
        provider: mockSocial,
        external_id: (mockEmail || mockName).trim().toLowerCase().replace(/\s+/g, "-").slice(0, 60),
        name: mockName.trim() || undefined,
        email: mockSocial === "google" ? mockEmail.trim() || undefined : undefined,
        ...profile(),
      }),
    });

  // Настоящие виджеты Telegram / Google — если заданы ключи и мок выключен
  const tgBox = useRef<HTMLDivElement>(null);
  const googleBox = useRef<HTMLDivElement>(null);
  const mockAuth = !!providers?.mock;
  const realTelegram = !!providers && !providers.mock && !!providers.telegram_bot;
  const realGoogle = !!providers && !providers.mock && !!providers.google_client_id;
  const smsReady = !!providers && (providers.mock || !!providers.sms_ready);
  const emailPrimary = !!providers && !mockAuth && !realTelegram && !realGoogle && !smsReady;

  useEffect(() => {
    if (emailPrimary) setShowEmail(true);
  }, [emailPrimary]);

  useEffect(() => {
    if (!realTelegram || !tgBox.current) return;
    const w = window as unknown as { onTelegramAuth?: (u: Record<string, unknown>) => void };
    w.onTelegramAuth = (u) =>
      run(() => apiFetch<Session>("/api/v1/auth/telegram", { method: "POST", body: JSON.stringify({ ...u, ...profile() }) }));
    const s = document.createElement("script");
    s.src = "https://telegram.org/js/telegram-widget.js?22";
    s.async = true;
    s.setAttribute("data-telegram-login", providers!.telegram_bot);
    s.setAttribute("data-size", "large");
    s.setAttribute("data-onauth", "onTelegramAuth(user)");
    tgBox.current.innerHTML = "";
    tgBox.current.appendChild(s);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [realTelegram]);

  useEffect(() => {
    if (!realGoogle || !googleBox.current) return;
    const render = () => {
      const g = (window as unknown as { google?: { accounts: { id: { initialize: (o: object) => void; renderButton: (el: HTMLElement, o: object) => void } } } }).google;
      if (!g) return;
      g.accounts.id.initialize({
        client_id: providers!.google_client_id,
        callback: (r: { credential: string }) =>
          run(() => apiFetch<Session>("/api/v1/auth/google", { method: "POST", body: JSON.stringify({ credential: r.credential, ...profile() }) })),
      });
      g.accounts.id.renderButton(googleBox.current!, { theme: "outline", size: "large", width: 320 });
    };
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true;
    s.onload = render;
    document.head.appendChild(s);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [realGoogle]);

  return (
    <div className="min-h-screen flex flex-col items-center px-4 py-8 md:py-10">
      <div className="w-full max-w-md flex items-center justify-between mb-6 md:mb-8">
        <Link href="/" aria-label="Markly">
          <Logo className="h-8" />
        </Link>
        <LangSwitch />
      </div>
      <div className="w-full max-w-md bg-surface rounded-[20px] p-6 md:p-8">
        <h1 className="text-2xl font-semibold tracking-tight">{L("Войти в Markly", "Markly’ga kirish", "Sign in to Markly")}</h1>
        <p className="mt-1 text-sm text-gray-600">
          {L("Нет аккаунта — создадим автоматически.", "Hisob yoʻq boʻlsa — avtomatik yaratamiz.", "No account yet? We’ll create one automatically.")}
        </p>
        {invite && (
          <p className="mt-3 text-sm text-green-800 bg-green-50 rounded-[12px] px-3 py-2">
            {L(
              "Вас пригласил подтверждённый преподаватель — статус подтвердится сразу после входа.",
              "Sizni tasdiqlangan oʻqituvchi taklif qildi — maqomingiz kirgach darhol tasdiqlanadi.",
              "A verified teacher invited you, so your status is confirmed as soon as you sign in.",
            )}
          </p>
        )}

        {(realTelegram || realGoogle || mockAuth) && (
        <div className="mt-6 grid gap-2.5">
          {realTelegram ? (
            <div ref={tgBox} className="flex justify-center" />
          ) : mockAuth ? (
            <button
              type="button"
              className="btn h-12 text-base font-semibold text-white bg-[#229ED9] hover:bg-[#1c8dc3] justify-center gap-2.5"
              onClick={() => setMockSocial(mockSocial === "telegram" ? null : "telegram")}
            >
              {TG_ICON}
              {L("Войти через Telegram", "Telegram orqali kirish", "Continue with Telegram")}
            </button>
          ) : null}
          {mockAuth && mockSocial === "telegram" && (
            <form
              className="grid gap-3 p-3 rounded-[12px] bg-gray-50"
              onSubmit={(e) => {
                e.preventDefault();
                run(mockSocialAction);
              }}
            >
              <p className="text-xs text-gray-500">Telegram · {L("тестовый вход без ключей", "kalitlarsiz test kirish", "test sign-in, no keys")}</p>
              <input className="field" placeholder={L("Имя", "Ism", "Name")} value={mockName} onChange={(e) => setMockName(e.target.value)} required autoFocus />
              <button type="submit" className="btn btn-primary" disabled={busy}>{L("Продолжить", "Davom etish", "Continue")}</button>
            </form>
          )}

          {realGoogle ? (
            <div ref={googleBox} className="flex justify-center" />
          ) : mockAuth ? (
            <button type="button" className="btn btn-secondary h-11 justify-center gap-2.5" onClick={() => setMockSocial(mockSocial === "google" ? null : "google")}>
              {GOOGLE_ICON}
              {L("Войти через Google", "Google orqali kirish", "Continue with Google")}
            </button>
          ) : null}
          {mockAuth && mockSocial === "google" && (
            <form
              className="grid gap-3 p-3 rounded-[12px] bg-gray-50"
              onSubmit={(e) => {
                e.preventDefault();
                run(mockSocialAction);
              }}
            >
              <p className="text-xs text-gray-500">Google · {L("тестовый вход без ключей", "kalitlarsiz test kirish", "test sign-in, no keys")}</p>
              <input className="field" placeholder={L("Имя", "Ism", "Name")} value={mockName} onChange={(e) => setMockName(e.target.value)} required autoFocus />
              <input className="field" type="email" placeholder="you@gmail.com" value={mockEmail} onChange={(e) => setMockEmail(e.target.value)} required />
              <button type="submit" className="btn btn-primary" disabled={busy}>{L("Продолжить", "Davom etish", "Continue")}</button>
            </form>
          )}
        </div>
        )}

        {smsReady && (
        <>
        <div className="my-5 flex items-center gap-3 text-xs text-gray-500">
          <span className="h-px flex-1 bg-gray-200" />
          {L("или SMS (Eskiz)", "yoki SMS (Eskiz)", "or SMS (Eskiz)")}
          <span className="h-px flex-1 bg-gray-200" />
        </div>

        <form
          className="grid gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!codeSent) requestCode();
            else run(verifyPhone);
          }}
        >
          <div>
            <label className="field-label" htmlFor="phone">{L("Номер телефона", "Telefon raqami", "Phone number")}</label>
            <input
              id="phone"
              className="field"
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              value={phone}
              onChange={(e) => {
                setPhone(e.target.value);
                setCodeSent(null);
              }}
            />
          </div>
          {codeSent && (
            <div>
              <label className="field-label" htmlFor="code">{L("Код из SMS", "SMS kodi", "Code from SMS")}</label>
              <input
                id="code"
                className="field tracking-[0.3em] tabular"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                autoFocus
              />
              {codeSent.dev_code && (
                <p className="mt-1.5 text-xs text-gray-500">
                  {L("Режим разработки: SMS не отправляется. Код для входа:", "Ishlab chiqish rejimi: SMS yuborilmaydi. Kirish kodi:", "Development mode: no SMS is sent. Sign-in code:")}{" "}
                  <span className="font-mono text-gray-800">{codeSent.dev_code}</span>
                </p>
              )}
            </div>
          )}
          <button type="submit" className="btn btn-primary h-11" disabled={busy || (!!codeSent && code.length < 4)}>
            {!codeSent ? L("Получить код", "Kod olish", "Send code") : L("Войти", "Kirish", "Sign in")}
          </button>
        </form>
        </>
        )}

        <div className="mt-5 text-center">
          {!showEmail ? (
            <button type="button" className="link text-sm" onClick={() => setShowEmail(true)}>
              {L("Другой способ — email и пароль", "Boshqa usul — email va parol", "Another way — email and password")}
            </button>
          ) : (
            <form
              className="grid gap-3 text-left"
              onSubmit={(e) => {
                e.preventDefault();
                run(emailAction);
              }}
            >
              <div>
                <label className="field-label" htmlFor="email">Email</label>
                <input id="email" className="field" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
              <div>
                <label className="field-label" htmlFor="password">{L("Пароль", "Parol", "Password")}</label>
                <input id="password" className="field" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
                <p className="mt-1 text-xs text-gray-500">
                  {L("Нет аккаунта — создадим (пароль от 8 символов).", "Hisob yoʻq boʻlsa — yaratamiz (parol 8 belgidan).", "No account yet? We’ll create one (8+ characters).")}
                </p>
              </div>
              <button type="submit" className="btn btn-secondary h-11" disabled={busy}>
                {L("Войти", "Kirish", "Sign in")}
              </button>
            </form>
          )}
        </div>

        {error && (
          <p role="alert" className="mt-4 text-sm text-red-700 bg-red-50 rounded-[12px] px-3 py-2">
            {error}
          </p>
        )}

        <p className="mt-5 text-xs text-gray-500 text-center">
          {L("Входя, вы принимаете ", "Kirish orqali siz ", "By signing in you accept the ")}
          <Link href="/terms" className="link">{L("оферту", "oferta", "terms")}</Link>
          {L(" и ", " va ", " and ")}
          <Link href="/privacy" className="link">{L("политику конфиденциальности", "maxfiylik siyosatini", "privacy policy")}</Link>
          {L(".", " qabul qilasiz.", ".")}
        </p>
      </div>
    </div>
  );
}
