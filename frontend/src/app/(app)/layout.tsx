"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter, usePathname } from "next/navigation";
import Link from "next/link";
import { getUser, clearAuth, refreshMe } from "@/lib/auth";
import { getSummary, type BillingSummary } from "@/lib/billing";
import { DEMO } from "@/lib/demo";
import { DEMO_PRESETS } from "@/lib/demo-site";
import { LangSwitch, useT } from "@/lib/i18n";
import type { AuthUser } from "@/lib/auth";
import { Icon, Logo, type IconName } from "./ui";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function stopImpersonation() {
  const originalToken = localStorage.getItem("impersonation_original_token");
  const originalUser = localStorage.getItem("impersonation_original_user");
  if (originalToken) localStorage.setItem("access_token", originalToken);
  if (originalUser) localStorage.setItem("user", originalUser);
  localStorage.removeItem("impersonation_original_token");
  localStorage.removeItem("impersonation_original_user");
  localStorage.removeItem("impersonation_target_name");
  localStorage.removeItem("impersonation_target_email");
  window.location.href = "/super/schools";
}

function ImpersonationBanner() {
  // Плашку убрали: возврат к суперадмину — в переключателе ролей сайдбара.
  return null;
}

interface PickerUser { id: string; email: string; full_name: string; role: string; status: string; }

const ROLES: { key: AuthUser["role"]; label: string; icon: IconName; home: string }[] = [
  { key: "superadmin", label: "Суперадмин", icon: "shield", home: "/super" },
  { key: "school_admin", label: "Администратор", icon: "grid", home: "/admin" },
  { key: "teacher", label: "Учитель", icon: "user", home: "/home" },
];

function AccountMenu({ user }: { user: AuthUser }) {
  const { t } = useT();
  const router = useRouter();
  const pathname = usePathname();
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [pickerRole, setPickerRole] = useState<AuthUser["role"] | null>(null);
  const [pickerUsers, setPickerUsers] = useState<PickerUser[]>([]);
  const [loading, setLoading] = useState(false);
  const [isImpersonating, setIsImpersonating] = useState(false);

  useEffect(() => setOpen(false), [pathname]);

  useEffect(() => {
    if (!open) {
      setPickerRole(null);
      return;
    }
    setIsImpersonating(!!localStorage.getItem("impersonation_original_token"));
    function onPointer(e: PointerEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key !== "Escape") return;
      setOpen(false);
      triggerRef.current?.focus();
    }
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const canSwitch = DEMO || user.role === "superadmin";

  async function switchRole(role: AuthUser["role"]) {
    if (role === user.role) return;

    if (DEMO) {
      localStorage.setItem("user", JSON.stringify({ ...user, role }));
      window.location.href = ROLES.find((r) => r.key === role)!.home;
      return;
    }

    if (pickerRole === role) { setPickerRole(null); return; }

    setPickerRole(role);
    setLoading(true);
    setPickerUsers([]);
    try {
      const token = localStorage.getItem("access_token");
      const res = await fetch(`${BASE_URL}/api/v1/admin/users`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const all: PickerUser[] = await res.json();
        setPickerUsers(all.filter((u) => u.role === role && u.status === "active"));
      }
    } catch {
    } finally {
      setLoading(false);
    }
  }

  async function impersonate(target: PickerUser) {
    try {
      const token = localStorage.getItem("access_token");
      const res = await fetch(`${BASE_URL}/api/v1/admin/impersonate/${target.id}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) return;
      const data = await res.json();

      const currentToken = localStorage.getItem("access_token");
      const currentUser = localStorage.getItem("user");
      if (currentToken) localStorage.setItem("impersonation_original_token", currentToken);
      if (currentUser) localStorage.setItem("impersonation_original_user", currentUser);
      localStorage.setItem("impersonation_target_name", data.target_name);
      localStorage.setItem("impersonation_target_email", data.target_email);
      localStorage.setItem("access_token", data.access_token);

      const meRes = await fetch(`${BASE_URL}/api/v1/auth/me`, {
        headers: { Authorization: `Bearer ${data.access_token}` },
      });
      if (meRes.ok) localStorage.setItem("user", JSON.stringify(await meRes.json()));

      window.location.href = target.role === "teacher" ? "/checks" : "/admin";
    } catch {}
  }

  const row = "w-full flex items-center gap-2.5 min-h-9 px-2.5 rounded-[10px] text-sm text-left text-gray-800 hover:bg-gray-100 transition-colors";

  return (
    <div ref={rootRef} className="relative p-2">
      {open && (
        <div className="absolute inset-x-2 bottom-full max-h-[70dvh] overflow-y-auto p-1.5 bg-surface rounded-2xl shadow-[0_0_0_1px_rgba(24,24,27,0.05),0_2px_4px_rgba(24,24,27,0.03),0_8px_16px_rgba(24,24,27,0.04),0_24px_48px_rgba(24,24,27,0.08)]">
          <Link href="/settings" onClick={() => setOpen(false)} className={row}>
            <Icon name="settings" className="text-gray-500" />
            {t("Настройки")}
          </Link>
          <Link href="/" className={row}>
            <Icon name="home" className="text-gray-500" />
            {t("На сайт")}
          </Link>
          {DEMO && (
            <Link href="/design" className={row}>
              <Icon name="grid" className="text-gray-500" />
              {t("Карта экранов")}
            </Link>
          )}

          {isImpersonating && (
            <button type="button" onClick={stopImpersonation} className={row}>
              <Icon name="shield" className="text-gray-500" />
              {t("Вернуться к суперадмину")}
            </button>
          )}

          {DEMO && (
            <div className="my-1 py-1 border-y">
              <p className="px-2.5 py-1 text-xs text-gray-500">{t("Войти как")}</p>
              {DEMO_PRESETS.map((p) => (
                <button
                  key={p.key}
                  type="button"
                  onClick={() => {
                    if (p.user.id === user.id) return;
                    localStorage.setItem("access_token", "demo-token");
                    localStorage.setItem("user", JSON.stringify(p.user));
                    window.location.href = p.home;
                  }}
                  aria-current={p.user.id === user.id ? "true" : undefined}
                  className={`${row} ${p.user.id === user.id ? "font-medium" : ""}`}
                >
                  <span className="flex-1">{t(p.label)}</span>
                  {p.user.id === user.id && <Icon name="check" className="text-green-600" />}
                </button>
              ))}
            </div>
          )}

          {!DEMO && canSwitch && !isImpersonating && (
            <div className="my-1 py-1 border-y">
              <p className="px-2.5 py-1 text-xs text-gray-500">{t("Войти как")}</p>
              {ROLES.map((r) => (
                <div key={r.key}>
                  <button
                    type="button"
                    onClick={() => switchRole(r.key)}
                    aria-current={r.key === user.role ? "true" : undefined}
                    aria-expanded={!DEMO && r.key !== user.role ? pickerRole === r.key : undefined}
                    className={`${row} ${r.key === user.role ? "font-medium" : ""}`}
                  >
                    <Icon name={r.icon} className="text-gray-500" />
                    <span className="flex-1">{t(r.label)}</span>
                    {r.key === user.role && <Icon name="check" className="text-green-600" />}
                    {!DEMO && r.key !== user.role && (
                      <Icon name="chevron" className={`text-gray-400 ${pickerRole === r.key ? "rotate-180" : ""}`} />
                    )}
                  </button>
                  {pickerRole === r.key && (
                    <div className="max-h-48 overflow-y-auto pl-6">
                      {loading ? (
                        <p className="text-xs text-gray-500 px-2.5 py-2">{t("Загрузка...")}</p>
                      ) : pickerUsers.length === 0 ? (
                        <p className="text-xs text-gray-500 px-2.5 py-2">{t("Нет активных пользователей")}</p>
                      ) : (
                        pickerUsers.map((u) => (
                          <button
                            key={u.id}
                            type="button"
                            onClick={() => impersonate(u)}
                            className="w-full text-left px-2.5 py-1.5 rounded-lg hover:bg-gray-100 text-xs transition-colors"
                          >
                            <p className="text-gray-800 font-medium truncate">{u.full_name || u.email}</p>
                            <p className="text-gray-500 truncate">{u.email}</p>
                          </button>
                        ))
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          <button
            type="button"
            onClick={() => { clearAuth(); router.replace("/login"); }}
            className={`${row} !text-red-700`}
          >
            <Icon name="logout" />
            {t("Выйти")}
          </button>
        </div>
      )}

      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className={`w-full flex items-center gap-2.5 p-2 mt-1 rounded-xl text-left transition-colors ${open ? "bg-gray-200" : "hover:bg-gray-200/60"}`}
      >
        <span className="w-8 h-8 rounded-full bg-blue-100 text-blue-800 text-xs font-semibold flex items-center justify-center shrink-0">
          {(user.full_name || user.email || user.phone || "?").slice(0, 1).toUpperCase()}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium truncate">{user.full_name || user.email || user.phone}</span>
          <span className="block text-xs text-gray-500">{roleLine(user, t)}</span>
        </span>
        <Icon name="updown" className="text-gray-500" />
      </button>
      <button
        type="button"
        onClick={() => { clearAuth(); router.replace("/login"); }}
        className="mt-1 w-full flex items-center gap-2.5 h-9 px-3 rounded-xl text-sm text-gray-600 hover:bg-gray-200/60 hover:text-red-700 transition-colors"
      >
        <Icon name="logout" />
        {t("Выйти / сменить аккаунт")}
      </button>
    </div>
  );
}

type NavItem = { href: string; label: string; icon: IconName; soon?: boolean };

const NAV: Record<AuthUser["role"], NavItem[]> = {
  user: [
    { href: "/check", label: "Проверить", icon: "plus" },
    { href: "/checks", label: "Мои проверки", icon: "clock" },
    { href: "/account", label: "Баланс", icon: "plans" },
    { href: "/settings", label: "Профиль", icon: "user" },
  ],
  teacher: [
    { href: "/check", label: "Проверить", icon: "plus" },
    { href: "/checks", label: "Мои проверки", icon: "clock" },
    { href: "/groups", label: "Группы", icon: "users" },
    { href: "/settings", label: "Профиль", icon: "user" },
  ],
  school_admin: [
    { href: "/check", label: "Проверить", icon: "plus" },
    { href: "/admin/teachers", label: "Преподаватели", icon: "users" },
    { href: "/admin", label: "Статистика", icon: "grid" },
    { href: "/admin/checks", label: "Все проверки", icon: "clock" },
    { href: "/admin/repository", label: "Репозиторий работ", icon: "library" },
    { href: "/admin/archive", label: "Архив работ вуза", icon: "library" },
    { href: "/admin/invoices", label: "Счета", icon: "plans" },
    { href: "/settings", label: "Настройки", icon: "settings" },
  ],
  superadmin: [
    { href: "/super", label: "Обзор", icon: "grid" },
    { href: "/super/analytics", label: "Аналитика", icon: "activity" },
    { href: "/super/verifications", label: "Подтверждение преподавателей", icon: "shield" },
    { href: "/super/payments", label: "Платежи и продажи", icon: "plans" },
    { href: "/super/leads", label: "Заявки", icon: "question" },
    { href: "/super/schools", label: "Школы и админы", icon: "school" },
    { href: "/super/corpus", label: "Корпус антиплагиата", icon: "library" },
    { href: "/super/archive", label: "Архив работ вуза", icon: "library" },
    { href: "/super/plans", label: "Тарифы и лимиты", icon: "plans" },
    { href: "/super/costs", label: "Расходы", icon: "plans" },
    { href: "/super/flagged", label: "Попытки обхода", icon: "flag" },
    { href: "/super/disputes", label: "Спорные результаты", icon: "question" },
    { href: "/super/models", label: "Модели детектора", icon: "cpu" },
    { href: "/super/audit", label: "Аудит действий", icon: "audit" },
    { href: "/super/api-log", label: "API и журнал запросов", icon: "server" },
    { href: "/super/status", label: "Состояние системы", icon: "activity" },
    { href: "/super/index", label: "Собственный индекс", icon: "server" },
  ],
};

// Преподаватель без вуза (Free Teacher)
const NAV_FREE_TEACHER: NavItem[] = [
  { href: "/check", label: "Проверить", icon: "plus" },
  { href: "/checks", label: "Мои проверки", icon: "clock" },
  { href: "/groups", label: "Группы", icon: "users" },
  { href: "/teacher", label: "Коллеги", icon: "shield" },
  { href: "/account", label: "Баланс", icon: "plans" },
  { href: "/settings", label: "Профиль", icon: "user" },
];

function roleLine(user: AuthUser, t: (s: string) => string) {
  if (user.role === "superadmin") return t("Суперадмин");
  if (user.role === "school_admin") return `${t("Админ")}: ${user.org_name ?? t("организация")}`;
  if (user.role === "teacher") {
    return user.org_id && user.org_name ? `${t("Преподаватель")}: ${user.org_name}` : user.verification_status === "verified" ? `${t("Преподаватель")} ✓` : t("Преподаватель");
  }
  return t("Пользователь");
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { t } = useT();
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [summary, setSummary] = useState<BillingSummary | null>(null);

  useEffect(() => setMenuOpen(false), [pathname]);

  useEffect(() => {
    const u = getUser();
    if (!u) {
      router.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
      return;
    }
    setUser(u);
    refreshMe().then((me) => me && setUser(me));
  }, [router]);

  useEffect(() => {
    if (!user || user.role === "superadmin") return;
    getSummary().then(setSummary).catch(() => {});
  }, [user?.id, pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!user) return null;

  let nav: NavItem[] =
    user.role === "teacher" && !user.org_id ? NAV_FREE_TEACHER : NAV[user.role] ?? [];
  if (user.role === "teacher" && user.org_id) nav = [...nav.slice(0, -1), { href: "/account", label: "Баланс", icon: "plans" as IconName }, nav[nav.length - 1]];
  if (user.has_api_key && user.role !== "superadmin") {
    const href = user.role === "school_admin" ? "/admin/api-keys" : "/developer";
    if (!nav.some((n) => n.href === href)) nav = [...nav.slice(0, -1), { href, label: "API", icon: "key" as IconName }, nav[nav.length - 1]];
  }

  function isActive(href: string) {
    if (href === "/checks") return pathname === "/checks";
    if (href === "/admin") return pathname === "/admin";
    if (href === "/super") return pathname === "/super";
    return pathname.startsWith(href);
  }

  return (
    <div className="min-h-screen bg-canvas">
      <ImpersonationBanner />
      <header className="md:hidden fixed top-0 inset-x-0 h-14 z-20 bg-canvas border-b flex items-center justify-between px-4">
        <Link href="/" aria-label="Markly">
          <Logo />
        </Link>
        <button
          type="button"
          onClick={() => setMenuOpen(!menuOpen)}
          aria-expanded={menuOpen}
          aria-label={menuOpen ? t("Закрыть меню") : t("Меню")}
          className="p-3 -mr-3 text-gray-700"
        >
          <Icon name={menuOpen ? "close" : "menu"} />
        </button>
      </header>
      {menuOpen && <div className="md:hidden fixed inset-0 z-[9] bg-black/30" onClick={() => setMenuOpen(false)} />}

      <aside
        className={`w-60 bg-canvas flex-col fixed top-0 left-0 h-dvh z-10 pt-14 md:pt-0 md:flex border-r md:border-r-0 ${
          menuOpen ? "flex" : "hidden"
        }`}
      >
        <Link href="/" aria-label="Markly" className="hidden md:flex items-center gap-2 h-14 px-4">
          <Logo />
        </Link>

        <nav className="flex-1 px-2 py-2 md:pt-0 space-y-0.5 overflow-y-auto">
          {nav.map((item) =>
            item.soon ? (
              <span
                key={item.href}
                className="flex items-center gap-2.5 h-8 px-2 text-sm text-gray-400 cursor-not-allowed select-none"
              >
                <Icon name={item.icon} />
                {t(item.label)}
              </span>
            ) : (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isActive(item.href) ? "page" : undefined}
                className={`flex items-center gap-2.5 h-8 px-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive(item.href)
                    ? "bg-gray-200 text-gray-900"
                    : "text-gray-600 hover:bg-gray-200/60 hover:text-gray-900"
                }`}
              >
                <Icon name={item.icon} className={isActive(item.href) ? "text-gray-800" : "text-gray-500"} />
                {t(item.label)}
              </Link>
            )
          )}
        </nav>

        {summary?.teacher && user.role === "teacher" && !user.org_id && (
          <Link href="/teacher" className="mx-2 mb-1 block rounded-xl bg-gray-100 hover:bg-gray-200/70 px-3 py-2 text-xs">
            <span className="flex items-center justify-between gap-2">
              <span className="font-medium text-gray-800">
                {t("Осталось")} {Math.max(0, summary.teacher.week_limit - summary.teacher.week_used)} {t("из")} {summary.teacher.week_limit} {t("на неделе")}
              </span>
              {user.verification_status === "verified" ? (
                <span className="text-green-700 font-medium">✓</span>
              ) : (
                <span className="text-amber-700">{t("не подтверждён")}</span>
              )}
            </span>
          </Link>
        )}
        <div className="px-4 pt-2">
          <LangSwitch className="w-full" up />
        </div>
        <AccountMenu user={user} />
      </aside>

      <div className="md:ml-60 pt-14 md:pt-6 min-h-screen flex">
        <main className="flex-1 min-w-0 bg-surface md:rounded-tl-[16px]">{children}</main>
      </div>
    </div>
  );
}
