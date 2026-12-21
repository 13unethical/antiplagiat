"use client";

// Карта экранов: работает только в демо-режиме (npm run design).
// Слева — от чьего лица смотреть, справа — экраны этой роли. Новый экран добавляйте в SECTIONS.
import { useEffect, useMemo, useRef, useState } from "react";
import { DEMO } from "@/lib/demo";
import { DEMO_PRESETS } from "@/lib/demo-site";
import { LangSwitch, useT } from "@/lib/i18n";
import { POSTS } from "@/lib/blog";
import { Icon, Logo } from "../(app)/ui";

type Text = [ru: string, uz: string, en: string];
type Screen = { path: string; title: Text; note?: Text };
type Group = { title?: Text; screens: Screen[] };
/** preset: null — экран открывается без входа */
type Section = { key: string; preset: string | null; title?: Text; hint?: Text; groups: Group[] };

const s = (path: string, title: Text, note?: Text): Screen => ({ path, title, note });

const HISTORY: Text = ["История проверок", "Tekshiruvlar tarixi", "Check history"];
const NEW_CHECK: Text = ["Новая проверка", "Yangi tekshiruv", "New check"];
const REPORT: Text = ["Отчёт о проверке", "Tekshiruv hisoboti", "Check report"];
const BALANCE: Text = ["Баланс", "Balans", "Balance"];
const PROFILE: Text = ["Профиль", "Profil", "Profile"];
const SETTINGS: Text = ["Настройки", "Sozlamalar", "Settings"];
const GROUPS: Text = ["Группы и классы", "Guruhlar va sinflar", "Groups and classes"];

const SECTIONS: Section[] = [
  {
    key: "site",
    preset: null,
    title: ["Сайт без входа", "Kirmasdan koʻrinadigan sayt", "Public site"],
    hint: ["Видят все посетители", "Barcha tashrif buyuruvchilar koʻradi", "Seen by every visitor"],
    groups: [
      {
        title: ["Главное", "Asosiy", "Main"],
        screens: [
          s("/", ["Главная", "Bosh sahifa", "Home"], ["Проверка текста на ИИ и пример отчёта", "Matnni SIga tekshirish va hisobot namunasi", "AI check and a sample report"]),
          s("/pricing", ["Цены", "Narxlar", "Pricing"]),
          s("/antiplagiat", ["Антиплагиат", "Antiplagiat", "Plagiarism check"], ["Копия главной для поисковиков", "Qidiruv tizimlari uchun bosh sahifa nusxasi", "A copy of the home page for search engines"]),
        ],
      },
      {
        title: ["Для кого", "Kimlar uchun", "Who it’s for"],
        screens: [
          s("/teachers", ["Преподавателям", "Oʻqituvchilarga", "For teachers"]),
          s("/universities", ["Вузам", "OTMlarga", "For universities"], ["С формой заявки", "Ariza shakli bilan", "Includes a request form"]),
          s("/schools", ["Школам", "Maktablarga", "For schools"]),
          s("/business", ["Бизнесу", "Biznesga", "For business"]),
          s("/api", ["API", "API", "API"], ["Калькулятор цены и пример запроса", "Narx kalkulyatori va soʻrov namunasi", "Price calculator and a sample request"]),
        ],
      },
      {
        title: ["О Markly", "Markly haqida", "About Markly"],
        screens: [
          s("/blog", ["Блог", "Blog", "Blog"]),
          s(`/blog/${POSTS[0].slug}`, ["Статья блога", "Blog maqolasi", "Blog post"]),
          s("/about", ["О нас", "Biz haqimizda", "About us"]),
          s("/contacts", ["Контакты", "Aloqa", "Contacts"]),
          s("/privacy", ["Конфиденциальность", "Maxfiylik", "Privacy"]),
          s("/terms", ["Условия", "Shartlar", "Terms"]),
        ],
      },
    ],
  },
  {
    key: "auth",
    preset: null,
    title: ["Вход и регистрация", "Kirish va roʻyxatdan oʻtish", "Sign in and sign up"],
    hint: ["Все способы войти", "Kirishning barcha usullari", "Every way to get in"],
    groups: [
      {
        screens: [
          s("/login", ["Вход и регистрация", "Kirish va roʻyxatdan oʻtish", "Sign in and sign up"], ["Один экран: телефон, email, Telegram, Google", "Bitta ekran: telefon, email, Telegram, Google", "One screen: phone, email, Telegram, Google"]),
          s("/login?next=%2Fteacher", ["Вход для преподавателя", "Oʻqituvchi uchun kirish", "Teacher sign-in"], ["После входа откроется подтверждение статуса", "Kirgandan soʻng maqomni tasdiqlash ochiladi", "Leads to teacher verification"]),
          s("/register?invite=demo1", ["Приглашение от коллеги", "Hamkasbdan taklif", "Invitation from a colleague"], ["Преподаватель зовёт преподавателя", "Oʻqituvchi oʻqituvchini taklif qiladi", "One teacher invites another"]),
          s("/invite/demo-invite", ["Приглашение от вуза", "OTMdan taklif", "Invitation from a university"], ["Администратор зовёт преподавателя", "Administrator oʻqituvchini taklif qiladi", "An admin invites a teacher"]),
        ],
      },
    ],
  },
  {
    key: "user",
    preset: "user",
    groups: [
      {
        title: ["Проверка", "Tekshiruv", "Checking"],
        screens: [
          s("/home", ["Главная кабинета", "Kabinet bosh sahifasi", "Cabinet home"]),
          s("/checks", HISTORY),
          s("/checks/demo-1", REPORT, ["ИИ по разделам, без подсветки в тексте", "Boʻlimlar boʻyicha SI, matnda belgilashsiz", "AI by section, no highlighting in the text"]),
          s("/deep", ["Полный отчёт после пробной проверки", "Sinov tekshiruvidan keyingi toʻliq hisobot", "Full report after the free check"]),
        ],
      },
      {
        title: ["Оплата", "Toʻlov", "Payment"],
        screens: [
          s("/account", BALANCE),
          s("/account/buy?package=pack3", ["Покупка проверок", "Tekshiruv sotib olish", "Buying checks"]),
          s("/pay/pay-demo", ["Касса Payme и Click", "Payme va Click kassasi", "Payme and Click checkout"], ["Тестовая, деньги не списываются", "Sinov rejimi, pul yechilmaydi", "Test mode, no money is charged"]),
          s("/account/payments/pay-1", ["Чек", "Chek", "Receipt"]),
        ],
      },
      { title: ["Аккаунт", "Akkaunt", "Account"], screens: [s("/settings", PROFILE)] },
    ],
  },
  {
    key: "developer",
    preset: "developer",
    groups: [
      {
        screens: [
          s("/developer", ["API-ключ", "API kaliti", "API key"], ["Выпуск ключа и остаток тестовых проверок", "Kalit chiqarish va qolgan sinov tekshiruvlari", "Issue a key and see test checks left"]),
          s("/account", BALANCE),
          s("/settings", PROFILE),
        ],
      },
    ],
  },
  {
    key: "teacher-new",
    preset: "teacher-new",
    groups: [
      {
        screens: [
          s("/teacher", ["Мой статус", "Mening maqomim", "My status"], ["Подтверждение по почте вуза или документу", "OTM pochtasi yoki hujjat orqali tasdiqlash", "Verify by university email or document"]),
          s("/home", NEW_CHECK, ["Просит сначала подтвердить статус", "Avval maqomni tasdiqlashni soʻraydi", "Asks to verify first"]),
          s("/settings", PROFILE),
        ],
      },
    ],
  },
  {
    key: "teacher-verified",
    preset: "teacher-verified",
    groups: [
      {
        title: ["Проверка", "Tekshiruv", "Checking"],
        screens: [
          s("/home", NEW_CHECK, ["С недельным лимитом", "Haftalik limit bilan", "With a weekly limit"]),
          s("/checks", HISTORY, ["С очередью и временем ожидания", "Navbat va kutish vaqti bilan", "With the queue and waiting time"]),
          s("/checks/demo-1", REPORT, ["С подсветкой ИИ в тексте", "Matnda SI belgilangan", "AI highlighted in the text"]),
        ],
      },
      {
        title: ["Аккаунт", "Akkaunt", "Account"],
        screens: [
          s("/teacher", ["Мой статус", "Mening maqomim", "My status"], ["Лимит и приглашения коллегам", "Limit va hamkasblarga takliflar", "Limit and invitations for colleagues"]),
          s("/groups", GROUPS),
          s("/account", BALANCE),
          s("/settings", PROFILE),
        ],
      },
    ],
  },
  {
    key: "teacher-org",
    preset: "teacher-org",
    groups: [
      {
        screens: [s("/checks/new", NEW_CHECK), s("/checks", HISTORY), s("/checks/demo-1", REPORT), s("/groups", GROUPS), s("/settings", SETTINGS)],
      },
    ],
  },
  {
    key: "school-admin",
    preset: "school-admin",
    groups: [
      {
        title: ["Работа вуза", "OTM ishi", "University work"],
        screens: [
          s("/admin", ["Обзор", "Sharh", "Overview"], ["Лимиты и активность за месяц", "Oylik limitlar va faollik", "Limits and activity this month"]),
          s("/admin/teachers", ["Учителя", "Oʻqituvchilar", "Teachers"]),
          s("/admin/checks", ["Все проверки", "Barcha tekshiruvlar", "All checks"]),
        ],
      },
      {
        title: ["База работ", "Ishlar bazasi", "Paper database"],
        screens: [
          s("/admin/repository", ["Работы из проверок", "Tekshiruvlardan olingan ishlar", "Papers from checks"]),
          s("/admin/repository?tab=archives", ["Загрузка архивов", "Arxivlarni yuklash", "Archive uploads"]),
        ],
      },
      {
        title: ["Настройка", "Sozlash", "Setup"],
        screens: [
          s("/admin/api-keys", ["API-ключ", "API kaliti", "API key"]),
          s("/admin/integrations", ["Moodle и Canvas", "Moodle va Canvas", "Moodle and Canvas"], ["В меню кабинета этой страницы нет", "Bu sahifa kabinet menyusida yoʻq", "Not linked from the menu"]),
          s("/settings", SETTINGS),
        ],
      },
    ],
  },
  {
    key: "superadmin",
    preset: "superadmin",
    groups: [
      {
        title: ["Главное", "Asosiy", "Main"],
        screens: [
          s("/super", ["Обзор", "Sharh", "Overview"]),
          s("/super/analytics", ["Аналитика", "Analitika", "Analytics"]),
        ],
      },
      {
        title: ["Клиенты", "Mijozlar", "Customers"],
        screens: [
          s("/super/leads", ["Заявки", "Arizalar", "Requests"]),
          s("/super/schools", ["Школы и вузы", "Maktablar va OTMlar", "Schools and universities"]),
          s("/super/verifications", ["Преподаватели", "Oʻqituvchilar", "Teachers"], ["Подтверждение статуса", "Maqomni tasdiqlash", "Status verification"]),
        ],
      },
      {
        title: ["Деньги", "Moliya", "Finance"],
        screens: [
          s("/super/payments", ["Платежи", "Toʻlovlar", "Payments"]),
          s("/super/plans", ["Тарифы", "Tariflar", "Plans"]),
          s("/super/costs", ["Расходы", "Xarajatlar", "Costs"]),
        ],
      },
      {
        title: ["Проверки", "Tekshiruvlar", "Checks"],
        screens: [
          s("/super/flagged", ["Попытки обхода", "Chetlab oʻtish urinishlari", "Bypass attempts"]),
          s("/super/disputes", ["Спорные результаты", "Bahsli natijalar", "Disputed results"]),
        ],
      },
      {
        title: ["С чем сравниваем", "Solishtirish bazalari", "Comparison sources"],
        screens: [
          s("/super/corpus", ["Общая база текстов", "Umumiy matnlar bazasi", "Shared text database"]),
          s("/super/archive", ["Работы вузов", "OTM ishlari", "University papers"]),
          s("/super/index", ["Индекс веб-страниц", "Veb-sahifalar indeksi", "Web page index"]),
        ],
      },
      {
        title: ["Система", "Tizim", "System"],
        screens: [
          s("/super/models", ["Модели ИИ-детектора", "SI-detektor modellari", "AI detector models"]),
          s("/super/api-log", ["Запросы к API", "API soʻrovlari", "API requests"]),
          s("/super/audit", ["Журнал действий", "Harakatlar jurnali", "Activity log"]),
          s("/super/status", ["Состояние системы", "Tizim holati", "System status"]),
          s("/settings", SETTINGS),
        ],
      },
    ],
  },
];

/** Перед переходом ставим демо-пользователя нужной роли. Сам переход делает ссылка, поэтому работает и «открыть в новой вкладке». */
function prepare(path: string, presetKey: string | null) {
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
}

function ScreenGrid({ screens, preset }: { screens: Screen[]; preset: string | null }) {
  const { L } = useT();
  return (
    <ul className="grid sm:grid-cols-2 xl:grid-cols-3 gap-2">
      {screens.map((x) => (
        <li key={x.path}>
          <a
            href={x.path}
            onClick={() => prepare(x.path, preset)}
            onAuxClick={() => prepare(x.path, preset)}
            className="group flex h-full items-start gap-3 rounded-[12px] bg-surface p-4 transition-colors hover:bg-blue-50"
          >
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-medium text-gray-900 group-hover:text-blue-700">{L(...x.title)}</span>
              {x.note && <span className="block mt-0.5 text-xs leading-4 text-gray-600">{L(...x.note)}</span>}
              <span className="block mt-2 text-xs font-mono text-gray-500 truncate">{x.path}</span>
            </span>
            <Icon name="chevron" className="-rotate-90 text-gray-400 group-hover:text-blue-600" />
          </a>
        </li>
      ))}
    </ul>
  );
}

export default function DesignMapPage() {
  const { t, L, num } = useT();
  const [current, setCurrent] = useState("site");
  const [query, setQuery] = useState("");
  const navRef = useRef<HTMLElement>(null);

  // На телефоне роли стоят в ряд с прокруткой — держим выбранную на виду
  useEffect(() => {
    const nav = navRef.current;
    const on = nav?.querySelector<HTMLElement>('[aria-current="true"]');
    if (nav && on) nav.scrollLeft = on.offsetLeft - nav.offsetLeft - 16;
  }, [current]);

  // Раздел берём из адреса (#superadmin), иначе — роль, от которой смотрят сайт сейчас
  useEffect(() => {
    const has = (k?: string) => !!k && SECTIONS.some((x) => x.key === k);
    const fromHash = () => window.location.hash.slice(1);
    let mine: string | undefined;
    try {
      const id = JSON.parse(localStorage.getItem("user") ?? "null")?.id;
      mine = DEMO_PRESETS.find((p) => p.user.id === id)?.key;
    } catch {
      /* ignore */
    }
    if (has(fromHash())) setCurrent(fromHash());
    else if (has(mine)) setCurrent(mine!);
    const onHash = () => has(fromHash()) && setCurrent(fromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const name = (x: Section) => (x.title ? L(...x.title) : t(DEMO_PRESETS.find((p) => p.key === x.preset)!.label));
  const hint = (x: Section) => (x.hint ? L(...x.hint) : t(DEMO_PRESETS.find((p) => p.key === x.preset)!.hint));
  const count = (x: Section) => x.groups.reduce((n, g) => n + g.screens.length, 0);

  function choose(key: string) {
    setCurrent(key);
    setQuery("");
    window.history.replaceState(null, "", `#${key}`);
  }

  const q = query.trim().toLowerCase();
  const found = useMemo(
    () =>
      q
        ? SECTIONS.map((x) => ({
            section: x,
            screens: x.groups
              .flatMap((g) => g.screens)
              .filter((y) => [y.path, ...y.title, ...(y.note ?? [])].some((v) => v.toLowerCase().includes(q))),
          })).filter((r) => r.screens.length > 0)
        : [],
    [q],
  );

  if (!DEMO) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 text-sm text-gray-600">
        {L("Карта экранов доступна только в демо-режиме:", "Ekranlar xaritasi faqat demo rejimida ishlaydi:", "The screen map only works in demo mode:")}{" "}
        <code className="ml-1">npm run design</code>
      </div>
    );
  }

  const section = SECTIONS.find((x) => x.key === current)!;

  return (
    <div className="min-h-screen max-w-6xl mx-auto px-4 md:px-6 py-6 md:py-8">
      <div className="flex items-center justify-between">
        <a href="/" aria-label="Markly">
          <Logo className="h-8" />
        </a>
        <LangSwitch />
      </div>

      <div className="mt-6 md:mt-8 flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-xl">
          <h1 className="text-[28px] leading-9 font-semibold tracking-tight">{t("Карта экранов")}</h1>
          <p className="mt-2 text-sm text-gray-600">
            {L(
              "Выберите, от чьего лица смотреть, и откройте экран. Входить не нужно, данные примерные.",
              "Kim nomidan koʻrishni tanlang va ekranni oching. Kirish shart emas, maʼlumotlar namunaviy.",
              "Choose whose view you want and open a screen. No sign-in needed; the data is sample data.",
            )}
          </p>
        </div>
        <label className="relative w-full sm:w-72">
          <span className="sr-only">{L("Найти экран", "Ekranni topish", "Find a screen")}</span>
          <Icon name="search" className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500 pointer-events-none" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={L("Найти экран", "Ekranni topish", "Find a screen")}
            className="field !bg-surface !pl-10"
          />
        </label>
      </div>

      <div className="mt-6 md:mt-8 grid md:grid-cols-[232px_minmax(0,1fr)] gap-5 md:gap-8 items-start">
        <nav
          ref={navRef}
          aria-label={L("От чьего лица смотреть", "Kim nomidan koʻrish", "Whose view")}
          className="md:sticky md:top-6 flex md:flex-col gap-1 overflow-x-auto -mx-4 px-4 md:mx-0 md:px-0"
        >
          {SECTIONS.map((x) => {
            const on = !q && x.key === current;
            return (
              <button
                key={x.key}
                type="button"
                onClick={() => choose(x.key)}
                aria-current={on ? "true" : undefined}
                className={`shrink-0 flex items-center gap-3 rounded-[12px] px-3 py-2 text-left transition-colors ${on ? "bg-gray-200" : "hover:bg-gray-200/60"}`}
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium text-gray-900 whitespace-nowrap md:whitespace-normal">{name(x)}</span>
                  <span className="hidden md:block text-xs leading-4 text-gray-600">{hint(x)}</span>
                </span>
                <span className="text-xs text-gray-500 tabular">{num(count(x))}</span>
              </button>
            );
          })}
        </nav>

        <main className="min-w-0">
          {q ? (
            found.length === 0 ? (
              <div className="rounded-[20px] bg-gray-200/60 px-5 py-10 text-center text-sm text-gray-600">
                <p>{L("Такого экрана нет", "Bunday ekran yoʻq", "No such screen")}</p>
                <button type="button" onClick={() => setQuery("")} className="btn btn-ghost mt-2">
                  {L("Показать все", "Hammasini koʻrsatish", "Show all")}
                </button>
              </div>
            ) : (
              <div className="space-y-6">
                {found.map((r) => (
                  <section key={r.section.key}>
                    <h2 className="mb-2 text-sm font-medium text-gray-600">{name(r.section)}</h2>
                    <ScreenGrid screens={r.screens} preset={r.section.preset} />
                  </section>
                ))}
              </div>
            )
          ) : (
            <>
              <h2 className="text-lg font-semibold">{name(section)}</h2>
              <p className="text-sm text-gray-600">{hint(section)}</p>
              <div className="mt-4 space-y-6">
                {section.groups.map((g, i) => (
                  <section key={i}>
                    {g.title && <h3 className="mb-2 text-sm font-medium text-gray-600">{L(...g.title)}</h3>}
                    <ScreenGrid screens={g.screens} preset={section.preset} />
                  </section>
                ))}
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
