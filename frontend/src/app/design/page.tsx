"use client";

// Карта экранов для дизайнера: работает только в демо-режиме (npm run design).
import { DEMO } from "@/lib/demo";
import { DEMO_PRESETS } from "@/lib/demo-site";
import { LangSwitch } from "@/lib/i18n";
import { POSTS } from "@/lib/blog";
import { Logo } from "../(app)/ui";

type Screen = [path: string, label: string];

const PUBLIC: Screen[] = [
  ["/", "Главная — детектор ИИ"],
  ["/antiplagiat", "Антиплагиат (SEO-копия главной)"],
  ["/pricing", "Цены"],
  ["/teachers", "Для преподавателей"],
  ["/universities", "Для вузов и школ + форма заявки"],
  ["/api", "API"],
  ["/blog", "Блог — список"],
  [`/blog/${POSTS[0].slug}`, "Блог — статья"],
  ["/about", "О нас"],
  ["/contacts", "Контакты"],
  ["/privacy", "Конфиденциальность"],
  ["/terms", "Условия"],
];

const AUTH: Screen[] = [
  ["/login", "Вход"],
  ["/login", "Вход и регистрация (один экран)"],
  ["/login?next=%2Fteacher", "Вход → подтверждение преподавателя"],
  ["/register?invite=demo1", "Регистрация по приглашению коллеги"],
];

const BY_ROLE: Record<string, Screen[]> = {
  user: [
    ["/deep", "Глубокий отчёт (после демо)"],
    ["/account", "Баланс и оплаты"],
    ["/account/buy?package=pack3", "Покупка пакета"],
    ["/pay/pay-demo", "Тестовая касса Payme/Click"],
    ["/account/payments/pay-1", "Чек"],
    ["/check", "Проверить (две кнопки)"],
    ["/checks/new", "Несколько работ (с балансом)"],
    ["/checks", "История проверок"],
    ["/checks/demo-1", "Отчёт: ИИ по разделам, без подсветки"],
  ],
  developer: [
    ["/developer", "API-ключ"],
    ["/account", "Баланс и оплаты"],
  ],
  "teacher-new": [
    ["/teacher", "Мой статус — подтверждение"],
    ["/checks/new", "Новая проверка (просит подтвердить статус)"],
  ],
  "teacher-verified": [
    ["/teacher", "Мой статус — квота и приглашения"],
    ["/checks/new", "Новая проверка (недельная квота)"],
    ["/checks", "Мои проверки (очередь, ETA)"],
    ["/checks/demo-1", "Отчёт с подсветкой"],
    ["/groups", "Группы и студенты"],
  ],
  "teacher-org": [
    ["/checks/new", "Новая проверка"],
    ["/checks", "История проверок"],
    ["/checks/demo-1", "Отчёт"],
  ],
  "school-admin": [
    ["/admin", "Обзор школы"],
    ["/admin/teachers", "Учителя"],
    ["/admin/checks", "Все проверки"],
    ["/admin/repository", "Репозиторий"],
    ["/admin/api-keys", "API-ключи"],
    ["/settings", "Настройки"],
  ],
  superadmin: [
    ["/super/analytics", "Аналитика"],
    ["/super/verifications", "Подтверждение преподавателей"],
    ["/super/payments", "Платежи и продажи"],
    ["/super/leads", "Заявки"],
    ["/super", "Обзор"],
    ["/super/schools", "Школы и админы"],
  ],
};

function open(path: string, presetKey: string | null) {
  try {
    if (presetKey) {
      const preset = DEMO_PRESETS.find((p) => p.key === presetKey)!;
      localStorage.setItem("access_token", "demo-token");
      localStorage.setItem("user", JSON.stringify(preset.user));
    } else {
      localStorage.removeItem("user");
      localStorage.removeItem("access_token");
    }
    if (path === "/deep") {
      sessionStorage.setItem(
        "markly_pending_deep",
        JSON.stringify({ text: "Ushbu kurs ishida kichik va oʻrta biznes subyektlarida moliyaviy hisobot masalalari koʻrib chiqiladi. ".repeat(20), createdAt: Date.now() }),
      );
    }
  } catch {
    /* ignore */
  }
  window.location.href = path;
}

function Group({ title, screens, preset }: { title: string; screens: Screen[]; preset: string | null }) {
  return (
    <section className="bg-surface border rounded-2xl p-5">
      <h2 className="text-sm font-semibold mb-3">{title}</h2>
      <ul className="space-y-1">
        {screens.map(([path, label]) => (
          <li key={path}>
            <button type="button" onClick={() => open(path, preset)} className="w-full flex items-baseline justify-between gap-3 text-left px-2 py-1.5 -mx-2 rounded-lg hover:bg-gray-50">
              <span className="text-sm text-gray-900">{label}</span>
              <span className="text-xs font-mono text-gray-400 truncate">{path}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function DesignMapPage() {
  if (!DEMO) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 text-sm text-gray-600">
        Карта экранов доступна только в демо-режиме: <code className="ml-1">npm run design</code>
      </div>
    );
  }
  return (
    <div className="min-h-screen max-w-5xl mx-auto px-4 py-10">
      <div className="flex items-center justify-between mb-2">
        <Logo className="h-8" />
        <LangSwitch />
      </div>
      <h1 className="mt-6 text-[28px] font-semibold tracking-tight">Карта экранов</h1>
      <p className="mt-2 text-sm text-gray-600 max-w-2xl">
        Демо-режим: бэкенд не нужен, все данные примерные. Клик по экрану открывает его от нужной роли. Вернуться сюда — <code>/design</code>.
      </p>
      <div className="mt-8 grid md:grid-cols-2 gap-4">
        <Group title="Публичный сайт (без входа)" screens={PUBLIC} preset={null} />
        <Group title="Вход и регистрация" screens={AUTH} preset={null} />
        {DEMO_PRESETS.map((p) => (
          <Group key={p.key} title={p.label} screens={BY_ROLE[p.key] ?? []} preset={p.key} />
        ))}
      </div>
    </div>
  );
}
