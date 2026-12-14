"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch, ApiError } from "@/lib/api";
import { getUser, setAuth, type AuthUser } from "@/lib/auth";
import { LangSwitch, useT } from "@/lib/i18n";
import { deviceId } from "@/lib/public";
import { DEMO } from "@/lib/demo";
import { Icon, Logo, type IconName } from "../(app)/ui";

export type AccountType = "individual" | "teacher" | "org" | "developer";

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
}

export function homeFor(user: AuthUser) {
  if (user.role === "superadmin") return "/super";
  if (user.role === "school_admin") return "/admin";
  if (user.role === "teacher") return user.org_id || user.verification_status === "verified" ? "/home" : "/teacher";
  return "/home";
}

function safeNext(next: string | null) {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
}

type Action = (type: AccountType | null) => Promise<Session>;

export function AuthFlow({
  mode,
  initialType,
  next,
  invite,
}: {
  mode: "login" | "register";
  initialType?: AccountType | null;
  next?: string | null;
  invite?: string | null;
}) {
  const { L } = useT();
  const router = useRouter();
  const [type, setType] = useState<AccountType | null>(initialType ?? (invite ? "teacher" : null));
  const [step, setStep] = useState<"type" | "method">("method");
  const [emailNew, setEmailNew] = useState(mode === "register");
  const [method, setMethod] = useState<"phone" | "email">("phone");
  const [providers, setProviders] = useState<Providers | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<Action | null>(null);

  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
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

  const types: { key: AccountType; icon: IconName; title: string; text: string }[] = [
    {
      key: "individual",
      icon: "doc",
      title: L("Проверяю свою работу", "Oʻz ishimni tekshiraman", "I’m checking my own work"),
      text: L("Глубокий отчёт: ИИ по разделам и антиплагиат", "Chuqur hisobot: boʻlimlar boʻyicha SI va antiplagiat", "Full report: AI by section and plagiarism check"),
    },
    {
      key: "teacher",
      icon: "user",
      title: L("Я преподаватель", "Men oʻqituvchiman", "I’m a teacher"),
      text: L("10 бесплатных проверок в неделю после подтверждения", "Tasdiqlangandan soʻng haftasiga 10 ta bepul tekshiruv", "10 free checks a week once verified"),
    },
    {
      key: "org",
      icon: "school",
      title: L("Организация", "Tashkilot", "Organisation"),
      text: L("Вуз или школа: кабинет администратора и договор", "OTM yoki maktab: administrator kabineti va shartnoma", "University or school: admin dashboard and contract"),
    },
    {
      key: "developer",
      icon: "key",
      title: L("Разработчик API", "API dasturchisi", "API developer"),
      text: L("Тестовый ключ и 100 проверок бесплатно", "Test kaliti va 100 ta bepul tekshiruv", "A test key with 100 free checks"),
    },
  ];

  function profile(t: AccountType | null) {
    return {
      account_type: t ?? undefined,
      full_name: fullName.trim() || undefined,
      org_name: orgName.trim() || undefined,
      device_id: deviceId(),
      invite_code: invite || undefined,
    };
  }

  function finish(s: Session) {
    setAuth(s.access_token, s.refresh_token, s.user);
    const dest = safeNext(next ?? null);
    if (s.user.role === "teacher" && !s.user.org_id && s.user.verification_status !== "verified") {
      router.replace(dest ?? "/teacher");
      return;
    }
    router.replace(dest ?? homeFor(s.user));
  }

  function message(e: unknown) {
    const c = e instanceof ApiError ? e.message : "";
    const map: Record<string, string> = {
      invalid_phone: L("Проверьте номер телефона.", "Telefon raqamini tekshiring.", "Please check the phone number."),
      otp_wrong: L("Неверный код.", "Kod notoʻgʻri.", "That code is wrong."),
      otp_expired: L("Код устарел — запросите новый.", "Kod eskirgan — yangisini soʻrang.", "The code has expired. Request a new one."),
      otp_attempts: L("Слишком много попыток. Запросите новый код.", "Urinishlar juda koʻp. Yangi kod soʻrang.", "Too many attempts. Request a new code."),
      otp_too_many: L("Слишком много кодов. Подождите 10 минут.", "Kodlar juda koʻp. 10 daqiqa kuting.", "Too many codes. Please wait 10 minutes."),
      email_taken: L("Этот email уже зарегистрирован — войдите.", "Bu email roʻyxatdan oʻtgan — kiring.", "This email is already registered. Please sign in."),
      "Invalid email or password": L("Неверный email или пароль.", "Email yoki parol notoʻgʻri.", "Wrong email or password."),
      "Account is deactivated": L("Аккаунт отключён.", "Hisob oʻchirilgan.", "This account is disabled."),
      invite_invalid: L("Приглашение недействительно.", "Taklif yaroqsiz.", "This invitation isn’t valid."),
    };
    return map[c] ?? L("Не получилось. Попробуйте ещё раз.", "Boʻlmadi. Qayta urining.", "Something went wrong. Please try again.");
  }

  async function run(action: Action) {
    setError("");
    setBusy(true);
    try {
      finish(await action(type));
    } catch (e) {
      if (e instanceof ApiError && e.message === "need_account_type") {
        pending.current = action;
        setStep("type");
      } else {
        setError(message(e));
      }
    } finally {
      setBusy(false);
    }
  }

  async function chooseType(t: AccountType) {
    setType(t);
    if (pending.current) {
      const action = pending.current;
      pending.current = null;
      setBusy(true);
      setError("");
      try {
        finish(await action(t));
      } catch (e) {
        setError(message(e));
        setStep("method");
      } finally {
        setBusy(false);
      }
      return;
    }
    setStep("method");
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

  const verifyPhone: Action = (t) =>
    apiFetch<Session>("/api/v1/auth/otp/verify", { method: "POST", body: JSON.stringify({ phone, code, ...profile(t) }) });

  const emailAction: Action = async (t) => {
    if (emailNew) {
      return apiFetch<Session>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password, ...profile(t) }),
      });
    }
    const tokens = await apiFetch<{ access_token: string; refresh_token: string }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    const user = await apiFetch<AuthUser>("/api/v1/auth/me", { authToken: tokens.access_token });
    return { ...tokens, is_new: false, user };
  };

  const mockSocialAction: Action = (t) =>
    apiFetch<Session>("/api/v1/auth/mock-social", {
      method: "POST",
      body: JSON.stringify({
        provider: mockSocial,
        external_id: (mockEmail || mockName).trim().toLowerCase().replace(/\s+/g, "-").slice(0, 60),
        name: mockName.trim() || undefined,
        email: mockSocial === "google" ? mockEmail.trim() || undefined : undefined,
        ...profile(t),
      }),
    });

  // Настоящие виджеты Telegram / Google — если заданы ключи и мок выключен
  const tgBox = useRef<HTMLDivElement>(null);
  const googleBox = useRef<HTMLDivElement>(null);
  const realTelegram = !!providers && !providers.mock && !!providers.telegram_bot;
  const realGoogle = !!providers && !providers.mock && !!providers.google_client_id;

  useEffect(() => {
    if (!realTelegram || !tgBox.current || step !== "method") return;
    const w = window as unknown as { onTelegramAuth?: (u: Record<string, unknown>) => void };
    w.onTelegramAuth = (u) =>
      run((t) => apiFetch<Session>("/api/v1/auth/telegram", { method: "POST", body: JSON.stringify({ ...u, ...profile(t) }) }));
    const s = document.createElement("script");
    s.src = "https://telegram.org/js/telegram-widget.js?22";
    s.async = true;
    s.setAttribute("data-telegram-login", providers!.telegram_bot);
    s.setAttribute("data-size", "large");
    s.setAttribute("data-onauth", "onTelegramAuth(user)");
    tgBox.current.innerHTML = "";
    tgBox.current.appendChild(s);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [realTelegram, step]);

  useEffect(() => {
    if (!realGoogle || !googleBox.current || step !== "method") return;
    const render = () => {
      const g = (window as unknown as { google?: { accounts: { id: { initialize: (o: object) => void; renderButton: (el: HTMLElement, o: object) => void } } } }).google;
      if (!g) return;
      g.accounts.id.initialize({
        client_id: providers!.google_client_id,
        callback: (r: { credential: string }) =>
          run((t) => apiFetch<Session>("/api/v1/auth/google", { method: "POST", body: JSON.stringify({ credential: r.credential, ...profile(t) }) })),
      });
      g.accounts.id.renderButton(googleBox.current!, { theme: "outline", size: "large", width: 320 });
    };
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true;
    s.onload = render;
    document.head.appendChild(s);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [realGoogle, step]);

  const typeInfo = types.find((x) => x.key === type);
  const title =
    step === "type"
      ? L("Кто вы?", "Siz kimsiz?", "Who are you?")
      : method === "email" && emailNew
        ? L("Регистрация", "Roʻyxatdan oʻtish", "Create an account")
        : L("Вход в Markly", "Markly’ga kirish", "Sign in to Markly");
  const subtitle =
    step === "type"
      ? L("Один раз — чтобы открыть нужный кабинет.", "Bir marta — kerakli kabinetni ochish uchun.", "Just once, so we open the right dashboard.")
      : method === "phone"
        ? L("Нет аккаунта — создадим его после кода из SMS.", "Hisob yoʻq boʻlsa — SMS kodidan keyin yaratamiz.", "No account yet? We’ll create one after the SMS code.")
        : null;

  return (
    <div className="min-h-screen flex flex-col items-center px-4 py-10">
      <div className="w-full max-w-md flex items-center justify-between mb-8">
        <Link href="/" aria-label="Markly">
          <Logo className="h-8" />
        </Link>
        <LangSwitch />
      </div>
      <div className="w-full max-w-md bg-surface rounded-[20px] p-6 md:p-8">
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-gray-600">{subtitle}</p>}
        {invite && step === "method" && (
          <p className="mt-2 text-sm text-green-800 bg-green-50 rounded-[12px] px-3 py-2">
            {L(
              "Вас пригласил подтверждённый преподаватель — статус подтвердится сразу после регистрации.",
              "Sizni tasdiqlangan oʻqituvchi taklif qildi — maqomingiz roʻyxatdan oʻtgach darhol tasdiqlanadi.",
              "A verified teacher invited you, so your status is confirmed as soon as you sign up.",
            )}
          </p>
        )}

        {step === "type" ? (
          <div className="mt-5 grid gap-2">
            {types.map((x) => (
              <button
                key={x.key}
                type="button"
                disabled={busy}
                onClick={() => chooseType(x.key)}
                className={`flex items-start gap-3 text-left p-3.5 rounded-[12px] transition-colors ${
                  type === x.key ? "bg-blue-50 ring-2 ring-blue-600" : "bg-gray-100 hover:bg-gray-200/70"
                }`}
              >
                <Icon name={x.icon} className="text-blue-600 mt-0.5" />
                <span>
                  <span className="block text-sm font-medium">{x.title}</span>
                  <span className="block text-xs text-gray-500 mt-0.5">{x.text}</span>
                </span>
              </button>
            ))}
          </div>
        ) : (
          <div className="mt-5 space-y-5">
            {typeInfo && (
              <button type="button" onClick={() => setStep("type")} className="w-full flex items-center gap-2.5 text-left text-sm px-3 py-2 rounded-[12px] bg-gray-100 hover:bg-gray-200/70 transition-colors">
                <Icon name={typeInfo.icon} className="text-blue-600" />
                <span className="flex-1">{typeInfo.title}</span>
                <span className="link">{L("Изменить", "Oʻzgartirish", "Change")}</span>
              </button>
            )}
            {method === "email" && emailNew && (
              <div className="grid gap-3">
                <div>
                  <label className="field-label" htmlFor="full_name">{L("Имя и фамилия", "Ism va familiya", "Full name")}</label>
                  <input id="full_name" className="field" value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" />
                </div>
                {type === "org" && (
                  <div>
                    <label className="field-label" htmlFor="org">{L("Название организации", "Tashkilot nomi", "Organisation name")}</label>
                    <input id="org" className="field" value={orgName} onChange={(e) => setOrgName(e.target.value)} />
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-2 p-0.5 rounded-[10px] bg-gray-200 text-sm font-medium">
              {(["phone", "email"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  aria-pressed={method === m}
                  onClick={() => {
                    setMethod(m);
                    setError("");
                  }}
                  className={`h-8 rounded-lg ${method === m ? "bg-surface" : "text-gray-600"}`}
                >
                  {m === "phone" ? L("Телефон", "Telefon", "Phone") : "Email"}
                </button>
              ))}
            </div>

            {method === "phone" ? (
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
                        {L("Тестовый режим — SMS не отправляется. Код:", "Test rejimi — SMS yuborilmaydi. Kod:", "Test mode, no SMS is sent. Code:")}{" "}
                        <span className="font-mono text-gray-800">{codeSent.dev_code}</span>
                      </p>
                    )}
                  </div>
                )}
                <button type="submit" className="btn btn-primary h-10" disabled={busy || (!!codeSent && code.length < 4)}>
                  {!codeSent ? L("Получить код", "Kod olish", "Send code") : L("Продолжить", "Davom etish", "Continue")}
                </button>
              </form>
            ) : (
              <form
                className="grid gap-3"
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
                  <input
                    id="password"
                    className="field"
                    type="password"
                    autoComplete={emailNew ? "new-password" : "current-password"}
                    minLength={emailNew ? 8 : undefined}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  {emailNew && <p className="mt-1 text-xs text-gray-500">{L("Минимум 8 символов", "Kamida 8 ta belgi", "At least 8 characters")}</p>}
                </div>
                <button type="submit" className="btn btn-primary h-10" disabled={busy}>
                  {emailNew ? L("Создать аккаунт", "Hisob yaratish", "Create account") : L("Войти", "Kirish", "Sign in")}
                </button>
                <button type="button" onClick={() => { setEmailNew(!emailNew); setError(""); }} className="link text-sm justify-self-center">
                  {emailNew ? L("Уже есть аккаунт? Войти", "Hisobingiz bormi? Kirish", "Have an account? Sign in") : L("Нет аккаунта? Создать", "Hisobingiz yoʻqmi? Yaratish", "No account? Create one")}
                </button>
              </form>
            )}

            <div className="flex items-center gap-3 text-xs text-gray-500">
              <span className="h-px flex-1 bg-gray-200" />
              {L("или", "yoki", "or")}
              <span className="h-px flex-1 bg-gray-200" />
            </div>

            {realTelegram || realGoogle ? (
              <div className="grid gap-2 justify-items-center">
                {realTelegram && <div ref={tgBox} />}
                {realGoogle && <div ref={googleBox} />}
              </div>
            ) : mockSocial ? (
              <form
                className="grid gap-3 p-3 rounded-[12px] bg-gray-50"
                onSubmit={(e) => {
                  e.preventDefault();
                  run(mockSocialAction);
                }}
              >
                <p className="text-xs text-gray-500">
                  {mockSocial === "telegram" ? "Telegram" : "Google"} ·{" "}
                  {L("тестовый вход без ключей", "kalitlarsiz test kirish", "test sign-in, no keys")}
                </p>
                <input className="field" placeholder={L("Имя", "Ism", "Name")} value={mockName} onChange={(e) => setMockName(e.target.value)} required />
                {mockSocial === "google" && (
                  <input className="field" type="email" placeholder="you@gmail.com" value={mockEmail} onChange={(e) => setMockEmail(e.target.value)} required />
                )}
                <div className="flex gap-2">
                  <button type="submit" className="btn btn-primary" disabled={busy}>{L("Продолжить", "Davom etish", "Continue")}</button>
                  <button type="button" className="btn btn-secondary" onClick={() => setMockSocial(null)}>{L("Отмена", "Bekor qilish", "Cancel")}</button>
                </div>
              </form>
            ) : (
              <div className="grid grid-cols-2 gap-2">
                <button type="button" className="btn btn-secondary h-10" onClick={() => setMockSocial("telegram")}>
                  <svg viewBox="0 0 24 24" width={16} height={16} aria-hidden fill="#229ED9"><path d="M21.9 4.3 18.6 20c-.2 1.1-.9 1.4-1.8.9l-5-3.7-2.4 2.3c-.3.3-.5.5-1 .5l.4-5.1 9.3-8.4c.4-.4-.1-.6-.6-.2L6 13.5l-5-1.6c-1.1-.3-1.1-1.1.2-1.6L20.4 3c.9-.3 1.7.2 1.5 1.3Z"/></svg>
                  Telegram
                </button>
                <button type="button" className="btn btn-secondary h-10" onClick={() => setMockSocial("google")}>
                  <svg viewBox="0 0 24 24" width={16} height={16} aria-hidden><path fill="#4285F4" d="M22.5 12.3c0-.8-.1-1.5-.2-2.3H12v4.3h5.9a5 5 0 0 1-2.2 3.3v2.7h3.5c2.1-1.9 3.3-4.7 3.3-8Z"/><path fill="#34A853" d="M12 23c3 0 5.5-1 7.2-2.7l-3.5-2.7c-1 .7-2.2 1-3.7 1-2.9 0-5.3-1.9-6.2-4.5H2.2v2.8A11 11 0 0 0 12 23Z"/><path fill="#FBBC05" d="M5.8 14.1a6.6 6.6 0 0 1 0-4.2V7.1H2.2a11 11 0 0 0 0 9.8l3.6-2.8Z"/><path fill="#EA4335" d="M12 5.4c1.6 0 3 .6 4.2 1.6l3.1-3.1A11 11 0 0 0 2.2 7.1l3.6 2.8C6.7 7.3 9.1 5.4 12 5.4Z"/></svg>
                  Google
                </button>
              </div>
            )}
          </div>
        )}

        {error && (
          <p role="alert" className="mt-4 text-sm text-red-700 bg-red-50 rounded-[12px] px-3 py-2">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
