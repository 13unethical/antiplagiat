"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { DEFAULT_CONFIG, formatSum, getPublicConfig, sendLead, type PublicConfig } from "@/lib/public";
import { POSTS, findPost } from "@/lib/blog";
import { Icon } from "../(app)/ui";
import { Card, PageHero, Prose, Section, SectionHead } from "./site";
import { Captcha } from "./tool";
import { Faq } from "./sections";

function useConfig() {
  const [config, setConfig] = useState<PublicConfig>(DEFAULT_CONFIG);
  useEffect(() => {
    getPublicConfig().then(setConfig);
  }, []);
  return config;
}

function Check({ children }: { children: React.ReactNode }) {
  return (
    <li className="flex gap-2.5 text-sm text-gray-700">
      <Icon name="check" className="text-green-600 !w-4 !h-4 mt-0.5" />
      <span>{children}</span>
    </li>
  );
}

/* ── Цены ─────────────────────────────────────────────────────────────── */

export function PricingView() {
  const { L, locale, num } = useT();
  const config = useConfig();
  const packages = config.packages ?? DEFAULT_CONFIG.packages!;
  const limits = config.limits ?? DEFAULT_CONFIG.limits!;
  const sum = L("сум", "soʻm", "UZS");
  const months = Math.round(limits.credits_valid_days / 30);
  const names: Record<string, string> = {
    single: L("1 проверка", "1 ta tekshiruv", "1 check"),
    pack3: L("3 проверки", "3 ta tekshiruv", "3 checks"),
    pack10: L("10 проверок", "10 ta tekshiruv", "10 checks"),
  };
  return (
    <>
      <PageHero
        title={L("Цены", "Narxlar", "Pricing")}
        lead={L(
          `Платите за проверки, а не за подписку. Купленные проверки не сгорают ${months} месяцев.`,
          `Obuna uchun emas, tekshiruvlar uchun toʻlang. Sotib olingan tekshiruvlar ${months} oy kuymaydi.`,
          `Pay for checks, not a subscription. Checks you buy stay valid for ${months} months.`,
        )}
      />
      <Section className="!pt-8">
        <div className="grid md:grid-cols-3 gap-4">
          {packages.map((p, i) => {
            const per = Math.round(p.price / p.credits);
            const featured = i === 1;
            return (
              <Card key={p.code} className={`p-6 flex flex-col ${featured ? "border-blue-300 ring-4 ring-blue-50" : ""}`}>
                <p className="text-sm font-medium text-gray-600">{names[p.code] ?? `${p.credits}`}</p>
                <p className="mt-3 text-[32px] leading-none font-semibold tracking-tight tabular">
                  {formatSum(p.price, locale)} <span className="text-base font-medium text-gray-500">{sum}</span>
                </p>
                <p className="mt-2 text-sm text-gray-500">
                  {p.credits > 1
                    ? L(`${formatSum(per, locale)} сум за проверку`, `Bitta tekshiruv ${formatSum(per, locale)} soʻm`, `${formatSum(per, locale)} UZS per check`)
                    : L("Глубокий отчёт по одной работе", "Bitta ish boʻyicha chuqur hisobot", "A full report for one paper")}
                </p>
                <ul className="mt-6 space-y-2.5 flex-1">
                  <Check>{L("Антиплагиат: интернет, наука, узбекские источники", "Antiplagiat: internet, ilm-fan, oʻzbek manbalari", "Plagiarism: web, academic and Uzbek sources")}</Check>
                  <Check>{L("ИИ-анализ по разделам работы", "Ish boʻlimlari boʻyicha SI tahlili", "AI analysis by section")}</Check>
                  <Check>{L("PDF-отчёт и QR-проверка подлинности", "PDF hisobot va QR orqali haqiqiylik", "PDF report with a QR authenticity check")}</Check>
                  <Check>{L("Работа не попадает в базу", "Ish bazaga tushmaydi", "Your paper isn’t added to the database")}</Check>
                </ul>
                <Link href={`/account/buy?package=${p.code}`} className={`btn mt-6 h-10 ${featured ? "btn-primary" : "btn-secondary"}`}>
                  {L("Купить", "Sotib olish", "Buy")}
                </Link>
              </Card>
            );
          })}
        </div>
        <p className="mt-4 text-sm text-gray-500">
          {L(
            `Одна проверка — работа до ${num(limits.words_per_credit)} слов. Работа длиннее списывает ${limits.max_credits_per_check} проверки. Оплата через Payme или Click.`,
            `Bitta tekshiruv — ${num(limits.words_per_credit)} soʻzgacha ish. Uzunroq ish ${limits.max_credits_per_check} ta tekshiruvni sarflaydi. Toʻlov Payme yoki Click orqali.`,
            `One check covers a paper of up to ${num(limits.words_per_credit)} words. A longer paper uses ${limits.max_credits_per_check} checks. Pay with Payme or Click.`,
          )}
        </p>

        <div className="grid md:grid-cols-3 gap-4 mt-12">
          <Card className="p-6 flex flex-col">
            <Icon name="user" className="text-blue-600" />
            <p className="mt-4 text-lg font-semibold">{L("Преподавателям", "Oʻqituvchilarga", "Teachers")}</p>
            <p className="mt-1 text-[22px] font-semibold tracking-tight">{L("Бесплатно", "Bepul", "Free")}</p>
            <p className="mt-2 text-sm text-gray-600 flex-1">
              {L(
                `${limits.teacher_free_weekly} полных проверок в неделю после подтверждения статуса. Нужно больше — докупите пакет.`,
                `Maqom tasdiqlangandan soʻng haftasiga ${limits.teacher_free_weekly} ta toʻliq tekshiruv. Koʻproq kerak boʻlsa — paket sotib oling.`,
                `${limits.teacher_free_weekly} full checks a week once your status is verified. Need more? Buy a package.`,
              )}
            </p>
            <Link href="/register?type=teacher" className="btn btn-secondary self-start mt-5">
              {L("Зарегистрироваться", "Roʻyxatdan oʻtish", "Sign up")}
            </Link>
          </Card>
          <Card className="p-6 flex flex-col">
            <Icon name="school" className="text-blue-600" />
            <p className="mt-4 text-lg font-semibold">{L("Вузы и школы", "OTM va maktablar", "Universities and schools")}</p>
            <p className="mt-1 text-[22px] font-semibold tracking-tight">{L("По договору", "Shartnoma asosida", "By contract")}</p>
            <p className="mt-2 text-sm text-gray-600 flex-1">
              {L(
                "Годовой лимит проверок, кабинет администратора, репозиторий работ, интеграция с LMS.",
                "Yillik tekshiruvlar limiti, administrator kabineti, ishlar repozitoriysi, LMS bilan integratsiya.",
                "An annual check allowance, an admin dashboard, a paper repository and LMS integration.",
              )}
            </p>
            <Link href="/universities#lead" className="btn btn-secondary self-start mt-5">
              {L("Оставить заявку", "Ariza qoldirish", "Request access")}
            </Link>
          </Card>
          <Card className="p-6 flex flex-col">
            <Icon name="key" className="text-blue-600" />
            <p className="mt-4 text-lg font-semibold">API</p>
            <p className="mt-1 text-[22px] font-semibold tracking-tight tabular">
              {formatSum(limits.api_price_per_check, locale)} {sum}
              <span className="text-sm font-medium text-gray-500"> / {L("проверка", "tekshiruv", "check")}</span>
            </p>
            <p className="mt-2 text-sm text-gray-600 flex-1">
              {L(
                `Тестовый ключ — ${limits.api_test_free_checks} проверок бесплатно. Объёмные скидки по договору.`,
                `Test kaliti — ${limits.api_test_free_checks} ta tekshiruv bepul. Hajm boʻyicha chegirmalar shartnoma asosida.`,
                `A test key includes ${limits.api_test_free_checks} free checks. Volume discounts by contract.`,
              )}
            </p>
            <Link href="/api" className="btn btn-secondary self-start mt-5">
              {L("Получить тестовый ключ", "Test kalitini olish", "Get a test key")}
            </Link>
          </Card>
        </div>
      </Section>
      <Faq />
    </>
  );
}

/* ── Преподавателям ───────────────────────────────────────────────────── */

export function TeachersView() {
  const { L } = useT();
  const config = useConfig();
  const weekly = config.limits?.teacher_free_weekly ?? 10;
  const steps = [
    [
      L("Зарегистрируйтесь", "Roʻyxatdan oʻting", "Sign up"),
      L("Телефон, Telegram, Google или email — и выберите «Я преподаватель».", "Telefon, Telegram, Google yoki email — va «Men oʻqituvchiman» ni tanlang.", "Use your phone, Telegram, Google or email, then choose “I’m a teacher”."),
    ],
    [
      L("Подтвердите статус", "Maqomingizni tasdiqlang", "Verify your status"),
      L(
        "Почта вуза — сразу. Фото удостоверения или справки — после ручной проверки. Приглашение от подтверждённого коллеги — сразу.",
        "OTM pochtasi — darhol. Guvohnoma yoki maʼlumotnoma surati — qoʻlda tekshirilgandan keyin. Tasdiqlangan hamkasb taklifi — darhol.",
        "A university email works instantly. A photo of your ID or a certificate is reviewed by hand. An invitation from a verified colleague works instantly.",
      ),
    ],
    [
      L("Проверяйте работы", "Ishlarni tekshiring", "Check papers"),
      L(
        `${weekly} полных проверок каждую неделю: антиплагиат, ИИ с подсветкой предложений, PDF.`,
        `Har hafta ${weekly} ta toʻliq tekshiruv: antiplagiat, gaplar belgilangan SI, PDF.`,
        `${weekly} full checks every week: plagiarism, AI with sentence highlighting, and PDF reports.`,
      ),
    ],
  ];
  return (
    <>
      <PageHero
        title={L(`Для преподавателей — ${weekly} проверок в неделю бесплатно`, `Oʻqituvchilar uchun — haftasiga ${weekly} ta tekshiruv bepul`, `For teachers: ${weekly} free checks a week`)}
        lead={L(
          "Полный отчёт по каждой работе: источники совпадений, ИИ по предложениям, флаги обхода. Без договоров и оплаты.",
          "Har bir ish boʻyicha toʻliq hisobot: moslik manbalari, gaplar boʻyicha SI, chetlab oʻtish belgilari. Shartnoma va toʻlovsiz.",
          "A full report for every paper: match sources, sentence-level AI and bypass flags. No contracts, no payment.",
        )}
      >
        <Link href="/register?type=teacher" className="btn btn-primary h-10 px-5">
          {L("Получить бесплатный доступ", "Bepul kirish olish", "Get free access")}
        </Link>
        <Link href="/login" className="btn btn-secondary h-10 px-5">
          {L("Уже есть аккаунт", "Hisobim bor", "I already have an account")}
        </Link>
      </PageHero>
      <Section>
        <div className="grid md:grid-cols-3 gap-4">
          {steps.map(([title, text], i) => (
            <Card key={title} className="p-6">
              <span className="w-8 h-8 rounded-full bg-blue-50 text-blue-700 text-sm font-semibold flex items-center justify-center">{i + 1}</span>
              <p className="mt-4 text-lg font-semibold">{title}</p>
              <p className="mt-2 text-sm text-gray-600">{text}</p>
            </Card>
          ))}
        </div>
      </Section>
      <Section className="!pt-0">
        <SectionHead title={L("Что есть в кабинете", "Kabinetda nima bor", "What’s in your dashboard")} />
        <div className="grid sm:grid-cols-2 gap-x-10 gap-y-3 max-w-3xl">
          <ul className="space-y-3">
            <Check>{L("Очередь проверок с местом и временем готовности", "Oʻrni va tayyor boʻlish vaqti koʻrsatilgan tekshiruvlar navbati", "A check queue with position and estimated time")}</Check>
            <Check>{L("Группы и студенты", "Guruhlar va talabalar", "Groups and students")}</Check>
            <Check>{L("PDF-отчёт с QR-проверкой подлинности", "QR orqali haqiqiylik tekshiriladigan PDF hisobot", "PDF reports with a QR authenticity check")}</Check>
          </ul>
          <ul className="space-y-3">
            <Check>{L("Приглашения коллегам — до 10", "Hamkasblarga taklif — 10 tagacha", "Invite up to 10 colleagues")}</Check>
            <Check>{L("Подсветка ИИ по предложениям", "SI gaplar boʻyicha belgilanadi", "AI highlighting by sentence")}</Check>
            <Check>{L("Работы студентов — в базу только с согласия", "Talabalar ishlari — bazaga faqat rozilik bilan", "Student papers go into the database only with consent")}</Check>
          </ul>
        </div>
      </Section>
    </>
  );
}

/* ── Вузы и школы ─────────────────────────────────────────────────────── */

function LeadForm({ kind }: { kind: "university" | "api" | "contact" }) {
  const { L } = useT();
  const config = useConfig();
  const [type, setType] = useState<"university" | "school">("university");
  const [form, setForm] = useState({ org_name: "", contact_name: "", phone: "", email: "", message: "" });
  const [captcha, setCaptcha] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState("");

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setState("busy");
    try {
      await sendLead({ ...form, kind: kind === "university" ? type : kind, captcha_token: captcha });
      setState("done");
    } catch (err) {
      setState("idle");
      const code = err instanceof ApiError ? err.message : "";
      setError(
        code === "captcha_failed"
          ? L("Подтвердите, что вы не робот.", "Robot emasligingizni tasdiqlang.", "Please confirm you’re not a robot.")
          : code === "contact_required"
            ? L("Укажите телефон или email.", "Telefon yoki emailni kiriting.", "Please enter a phone number or email.")
            : L("Не удалось отправить. Попробуйте ещё раз.", "Yuborib boʻlmadi. Qayta urining.", "We couldn’t send this. Please try again."),
      );
    }
  }

  if (state === "done") {
    return (
      <Card className="p-6 md:p-8">
        <Icon name="check" className="text-green-600" />
        <p className="mt-3 text-lg font-semibold">{L("Заявка отправлена", "Ariza yuborildi", "Request sent")}</p>
        <p className="mt-1 text-sm text-gray-600">
          {L("Мы свяжемся с вами в течение рабочего дня.", "Ish kuni davomida siz bilan bogʻlanamiz.", "We’ll get back to you within one business day.")}
        </p>
      </Card>
    );
  }

  return (
    <Card className="p-6 md:p-8">
      <form onSubmit={submit} className="grid gap-4">
        {kind === "university" && (
          <div className="grid grid-cols-2 p-0.5 rounded-[10px] bg-[#e7e7ea] text-sm font-medium max-w-xs">
            {(["university", "school"] as const).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => setType(k)}
                aria-pressed={type === k}
                className={`h-8 rounded-lg ${type === k ? "bg-white shadow-[0_1px_2px_rgba(24,24,27,0.08)]" : "text-gray-600"}`}
              >
                {k === "university" ? L("Вуз", "OTM", "University") : L("Школа", "Maktab", "School")}
              </button>
            ))}
          </div>
        )}
        {kind !== "contact" && (
          <div>
            <label className="field-label" htmlFor="org_name">
              {kind === "api" ? L("Компания", "Kompaniya", "Company") : L("Организация", "Tashkilot", "Organisation")}
            </label>
            <input id="org_name" className="field" value={form.org_name} onChange={set("org_name")} required />
          </div>
        )}
        <div>
          <label className="field-label" htmlFor="contact_name">{L("Ваше имя", "Ismingiz", "Your name")}</label>
          <input id="contact_name" className="field" value={form.contact_name} onChange={set("contact_name")} required minLength={2} />
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="field-label" htmlFor="phone">{L("Телефон", "Telefon", "Phone")}</label>
            <input id="phone" className="field" type="tel" placeholder="+998 90 123 45 67" value={form.phone} onChange={set("phone")} />
          </div>
          <div>
            <label className="field-label" htmlFor="email">Email</label>
            <input id="email" className="field" type="email" value={form.email} onChange={set("email")} />
          </div>
        </div>
        <div>
          <label className="field-label" htmlFor="message">
            {kind === "university"
              ? L("Сколько преподавателей и работ в год (примерно)", "Taxminan nechta oʻqituvchi va yiliga nechta ish", "Roughly how many teachers and papers a year")
              : L("Сообщение", "Xabar", "Message")}
          </label>
          <textarea id="message" className="field min-h-24" value={form.message} onChange={set("message")} />
        </div>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <Captcha config={config.captcha} onToken={setCaptcha} />
          <button type="submit" className="btn btn-primary h-9 px-4" disabled={state === "busy" || !captcha}>
            {state === "busy" ? L("Отправляем…", "Yuborilmoqda…", "Sending…") : L("Отправить заявку", "Arizani yuborish", "Send request")}
          </button>
        </div>
      </form>
    </Card>
  );
}

export function UniversitiesView() {
  const { L } = useT();
  return (
    <>
      <PageHero
        title={L("Markly для вузов и школ", "OTM va maktablar uchun Markly", "Markly for universities and schools")}
        lead={L(
          "Единая система проверки письменных работ: администратор управляет преподавателями и лимитами, преподаватели проверяют работы, руководство видит статистику.",
          "Yozma ishlarni tekshirishning yagona tizimi: administrator oʻqituvchilar va limitlarni boshqaradi, oʻqituvchilar ishlarni tekshiradi, rahbariyat statistikani koʻradi.",
          "One system for checking written work: the admin manages teachers and limits, teachers check papers, and leadership sees the statistics.",
        )}
      >
        <a href="#lead" className="btn btn-primary h-10 px-5">{L("Оставить заявку", "Ariza qoldirish", "Request access")}</a>
      </PageHero>
      <Section>
        <div className="grid md:grid-cols-3 gap-4">
          {[
            [
              "users",
              L("Кабинет администратора", "Administrator kabineti", "Admin dashboard"),
              L("До 10 преподавателей на организацию, приглашения, лимиты, все проверки в одном месте.", "Tashkilotga 10 tagacha oʻqituvchi, takliflar, limitlar, barcha tekshiruvlar bir joyda.", "Up to 10 teachers per organisation, invitations, limits and every check in one place."),
            ],
            [
              "library",
              L("Репозиторий работ", "Ishlar repozitoriysi", "Paper repository"),
              L("Собственная база работ вуза: новые работы сравниваются с прошлыми курсами. Только с согласия.", "OTMning oʻz ishlar bazasi: yangi ishlar oʻtgan kurslar bilan solishtiriladi. Faqat rozilik bilan.", "Your own database of past papers, so new work is compared with earlier years. Only with consent."),
            ],
            [
              "server",
              L("Интеграции", "Integratsiyalar", "Integrations"),
              L("Moodle и Canvas через LTI 1.3, REST API и вебхуки, импорт архивов.", "LTI 1.3 orqali Moodle va Canvas, REST API va vebxuklar, arxivlarni import qilish.", "Moodle and Canvas via LTI 1.3, a REST API with webhooks, and archive import."),
            ],
          ].map(([icon, title, text]) => (
            <Card key={title} className="p-6">
              <Icon name={icon as "users"} className="text-blue-600" />
              <p className="mt-4 text-lg font-semibold">{title}</p>
              <p className="mt-2 text-sm text-gray-600">{text}</p>
            </Card>
          ))}
        </div>
      </Section>
      <Section id="lead" className="!pt-0">
        <div className="grid lg:grid-cols-[1fr_1.2fr] gap-8 items-start">
          <SectionHead
            title={L("Заявка на подключение", "Ulanish uchun ariza", "Request access")}
            lead={L(
              "Расскажите о вашей организации — подготовим предложение и тестовый доступ.",
              "Tashkilotingiz haqida aytib bering — taklif va test kirishini tayyorlaymiz.",
              "Tell us about your organisation and we’ll prepare an offer and trial access.",
            )}
          />
          <LeadForm kind="university" />
        </div>
      </Section>
    </>
  );
}

/* ── API ──────────────────────────────────────────────────────────────── */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function ApiView() {
  const { L, locale } = useT();
  const config = useConfig();
  const limits = config.limits ?? DEFAULT_CONFIG.limits!;
  const code = `curl -X POST ${API_BASE}/api/v1/checks \\
  -H "X-API-Key: mk_test_..." \\
  -F "file=@kurs_ishi.docx" \\
  -F "webhook_url=https://example.uz/markly-hook"

# → {"id": "6f1c…", "status": "processing"}

curl ${API_BASE}/api/v1/checks/6f1c… -H "X-API-Key: mk_test_..."
# → {"status": "done", "similarity_percent": 18.2, "ai_percent": 34.0, …}`;
  return (
    <>
      <PageHero
        title={L("API проверки на плагиат и ИИ", "Plagiat va SI tekshiruvi API", "Plagiarism and AI detection API")}
        lead={L(
          "Отправьте файл или текст — получите процент совпадений, источники, долю ИИ и флаги обхода. Узбекский, русский, английский.",
          "Fayl yoki matn yuboring — moslik foizi, manbalar, SI ulushi va chetlab oʻtish belgilarini oling. Oʻzbek, rus, ingliz tillari.",
          "Send a file or text and get the match percentage, sources, AI share and bypass flags. Uzbek, Russian and English.",
        )}
      >
        <Link href="/register?type=developer" className="btn btn-primary h-10 px-5">
          {L("Получить тестовый ключ", "Test kalitini olish", "Get a test key")}
        </Link>
        <a href={`${API_BASE}/docs`} target="_blank" rel="noreferrer" className="btn btn-secondary h-10 px-5">
          {L("Документация (OpenAPI)", "Hujjatlar (OpenAPI)", "Docs (OpenAPI)")}
        </a>
      </PageHero>
      <Section className="!pt-8">
        <div className="grid lg:grid-cols-[1fr_1.3fr] gap-6 items-start">
          <div className="space-y-4">
            <Card className="p-6">
              <p className="text-sm text-gray-500">{L("Цена", "Narx", "Price")}</p>
              <p className="mt-1 text-[28px] font-semibold tracking-tight tabular">
                {formatSum(limits.api_price_per_check, locale)} {L("сум", "soʻm", "UZS")}
                <span className="text-sm font-medium text-gray-500"> / {L("проверка", "tekshiruv", "check")}</span>
              </p>
              <p className="mt-2 text-sm text-gray-600">
                {L(
                  `Тестовый ключ: ${limits.api_test_free_checks} проверок бесплатно. Работы, отправленные через API, не попадают в общую базу.`,
                  `Test kaliti: ${limits.api_test_free_checks} ta tekshiruv bepul. API orqali yuborilgan ishlar umumiy bazaga tushmaydi.`,
                  `Test key: ${limits.api_test_free_checks} free checks. Papers sent through the API aren’t added to the shared database.`,
                )}
              </p>
            </Card>
            <Card className="p-6">
              <p className="text-base font-semibold">{L("Как начать", "Qanday boshlash kerak", "Getting started")}</p>
              <ol className="mt-3 space-y-2 text-sm text-gray-700 list-decimal pl-5">
                <li>{L("Зарегистрируйтесь как «Разработчик API».", "«API dasturchisi» sifatida roʻyxatdan oʻting.", "Sign up as an “API developer”.")}</li>
                <li>{L("Отправьте заявку на тестовый ключ в кабинете.", "Kabinetda test kaliti uchun ariza yuboring.", "Request a test key from your dashboard.")}</li>
                <li>{L("Передавайте ключ в заголовке X-API-Key.", "Kalitni X-API-Key sarlavhasida yuboring.", "Pass the key in the X-API-Key header.")}</li>
                <li>{L("Получайте результат по вебхуку или опросом.", "Natijani vebxuk yoki soʻrov orqali oling.", "Get results by webhook or by polling.")}</li>
              </ol>
            </Card>
          </div>
          <div className="bg-gray-900 text-gray-100 rounded-2xl p-5 overflow-x-auto">
            <pre className="text-[13px] leading-6 font-mono whitespace-pre">{code}</pre>
          </div>
        </div>
      </Section>
      <Section className="!pt-0">
        <SectionHead title={L("Эндпоинты", "Endpointlar", "Endpoints")} />
        <Card className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>{L("Метод", "Usul", "Method")}</th>
                <th>{L("Путь", "Yoʻl", "Path")}</th>
                <th>{L("Что делает", "Nima qiladi", "What it does")}</th>
              </tr>
            </thead>
            <tbody>
              {[
                ["POST", "/api/v1/checks", L("Загрузить файл или текст, запустить проверку", "Fayl yoki matnni yuklash, tekshiruvni boshlash", "Upload a file or text and start a check")],
                ["GET", "/api/v1/checks/{id}", L("Статус и итоговые проценты", "Holat va yakuniy foizlar", "Status and final percentages")],
                ["GET", "/api/v1/checks/{id}/report?format=json", L("Полный отчёт: источники, фрагменты, флаги", "Toʻliq hisobot: manbalar, boʻlaklar, belgilar", "Full report: sources, passages and flags")],
                ["GET", "/api/v1/checks/{id}/pdf-ticket", L("Ссылка на PDF-отчёт", "PDF hisobotga havola", "Link to the PDF report")],
              ].map(([m, p, d]) => (
                <tr key={p}>
                  <td className="font-mono text-xs">{m}</td>
                  <td className="font-mono text-xs">{p}</td>
                  <td>{d}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </Section>
    </>
  );
}

/* ── Блог ─────────────────────────────────────────────────────────────── */

export function BlogListView() {
  const { L, lang, date } = useT();
  return (
    <>
      <PageHero title={L("Блог", "Blog", "Blog")} lead={L("Об академической честности, ИИ и проверке работ.", "Akademik halollik, SI va ishlarni tekshirish haqida.", "On academic integrity, AI and checking written work.")} />
      <Section className="!pt-8">
        <div className="grid gap-4 max-w-3xl">
          {POSTS.map((p) => (
            <Link key={p.slug} href={`/blog/${p.slug}`} className="group bg-white border rounded-2xl p-6 hover:border-gray-300 transition-colors">
              <p className="text-xs text-gray-500">
                {date(p.date, { day: "numeric", month: "long", year: "numeric" })} · {p.minutes} {L("мин чтения", "daqiqa oʻqish", "min read")}
              </p>
              <p className="mt-2 text-xl font-semibold group-hover:text-blue-700">{p.title[lang]}</p>
              <p className="mt-2 text-sm text-gray-600">{p.excerpt[lang]}</p>
            </Link>
          ))}
        </div>
      </Section>
    </>
  );
}

export function BlogPostView({ slug }: { slug: string }) {
  const { L, lang, date } = useT();
  const post = findPost(slug);
  if (!post) {
    return (
      <PageHero title={L("Статья не найдена", "Maqola topilmadi", "Post not found")}>
        <Link href="/blog" className="btn btn-secondary">{L("Все статьи", "Barcha maqolalar", "All posts")}</Link>
      </PageHero>
    );
  }
  return (
    <article>
      <div className="max-w-3xl mx-auto px-4 pt-12 md:pt-16">
        <Link href="/blog" className="link">← {L("Блог", "Blog", "Blog")}</Link>
        <p className="mt-6 text-xs text-gray-500">
          {date(post.date, { day: "numeric", month: "long", year: "numeric" })} · {post.minutes} {L("мин чтения", "daqiqa oʻqish", "min read")}
        </p>
        <h1 className="mt-2 text-[30px] md:text-[40px] leading-[1.12] font-semibold tracking-tight">{post.title[lang]}</h1>
      </div>
      <div className="max-w-3xl mx-auto px-4 py-10">
        <Prose>
          {post.body[lang].map((b, i) => (b.startsWith("## ") ? <h2 key={i}>{b.slice(3)}</h2> : <p key={i}>{b}</p>))}
        </Prose>
        <Card className="mt-12 p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <p className="text-base font-medium">{L("Проверьте свой текст на ИИ бесплатно", "Matningizni SI ga bepul tekshiring", "Check your own text for AI for free")}</p>
          <Link href="/" className="btn btn-primary h-9 px-4">{L("Проверить", "Tekshirish", "Check now")}</Link>
        </Card>
      </div>
    </article>
  );
}

/* ── О нас, контакты, документы ───────────────────────────────────────── */

export function AboutView() {
  const { L } = useT();
  return (
    <>
      <PageHero title={L("О Markly", "Markly haqida", "About Markly")} />
      <Section className="!pt-8">
        <Prose>
          <p>
            {L(
              "Markly — сервис проверки письменных работ для Узбекистана. Мы делаем антиплагиат и детектор ИИ, которые по-настоящему понимают узбекский язык в латинице и кириллице, а также русский.",
              "Markly — Oʻzbekiston uchun yozma ishlarni tekshirish xizmati. Biz lotin va kirill alifbosidagi oʻzbek tilini, shuningdek rus tilini chinakam tushunadigan antiplagiat va SI detektorini yaratamiz.",
              "Markly checks written work for Uzbekistan. We build a plagiarism checker and an AI detector that genuinely understand Uzbek in both Latin and Cyrillic script, as well as Russian.",
            )}
          </p>
          <p>
            {L(
              "Наша цель — помочь преподавателям тратить время на содержание работ, а студентам — заранее увидеть слабые места своего текста.",
              "Maqsadimiz — oʻqituvchilarga vaqtini ishlar mazmuniga sarflashga, talabalarga esa matnining zaif joylarini oldindan koʻrishga yordam berish.",
              "We want teachers to spend their time on what a paper says, and students to spot the weak points in their text before they hand it in.",
            )}
          </p>
          <p className="text-sm text-gray-500">{L("Текст страницы будет дополнен.", "Sahifa matni toʻldiriladi.", "More content coming soon.")}</p>
        </Prose>
      </Section>
    </>
  );
}

export function ContactsView() {
  const { L } = useT();
  return (
    <>
      <PageHero title={L("Контакты", "Aloqa", "Contacts")} />
      <Section className="!pt-8">
        <div className="grid lg:grid-cols-[1fr_1.2fr] gap-8 items-start">
          <div className="space-y-4 text-sm">
            <div>
              <p className="text-xs text-gray-500">Email</p>
              <p className="text-base">hello@markly.study</p>
            </div>
            <div>
              <p className="text-xs text-gray-500">Telegram</p>
              <p className="text-base">@markly_support</p>
            </div>
            <div>
              <p className="text-xs text-gray-500">{L("Адрес", "Manzil", "Address")}</p>
              <p className="text-base">{L("Ташкент, Узбекистан", "Toshkent, Oʻzbekiston", "Tashkent, Uzbekistan")}</p>
            </div>
            <p className="text-xs text-gray-500">{L("Контакты — заглушка, уточните перед запуском.", "Aloqa maʼlumotlari — vaqtinchalik.", "Placeholder contacts; confirm before launch.")}</p>
          </div>
          <LeadForm kind="contact" />
        </div>
      </Section>
    </>
  );
}

export function LegalView({ kind }: { kind: "privacy" | "terms" }) {
  const { L } = useT();
  const title =
    kind === "privacy"
      ? L("Политика конфиденциальности", "Maxfiylik siyosati", "Privacy policy")
      : L("Условия использования", "Foydalanish shartlari", "Terms of use");
  return (
    <>
      <PageHero title={title} lead={L("Черновик — окончательный текст готовится юристом.", "Qoralama — yakuniy matnni yurist tayyorlamoqda.", "Draft: a lawyer is preparing the final text.")} />
      <Section className="!pt-8">
        <Prose>
          {kind === "privacy" ? (
            <>
              <p>{L("Тексты, проверенные бесплатно без входа, не сохраняются: мы храним только служебные данные (дата, язык, процент).", "Kirishsiz bepul tekshirilgan matnlar saqlanmaydi: faqat xizmat maʼlumotlari (sana, til, foiz) saqlanadi.", "Texts checked for free without signing in aren’t stored. We keep only service data: the date, language and percentage.")}</p>
              <p>{L("Работы, проверенные пользователями для себя, не добавляются в базу сравнения.", "Foydalanuvchilar oʻzi uchun tekshirgan ishlar solishtirish bazasiga qoʻshilmaydi.", "Papers users check for themselves aren’t added to the comparison database.")}</p>
              <p>{L("Работы, загруженные преподавателем или вузом, попадают в базу только при включённом согласии.", "Oʻqituvchi yoki OTM yuklagan ishlar faqat rozilik yoqilgan boʻlsa bazaga tushadi.", "Papers uploaded by a teacher or institution go into the database only when consent is turned on.")}</p>
            </>
          ) : (
            <>
              <p>{L("Результаты проверки носят вероятностный характер и не являются доказательством нарушения.", "Tekshiruv natijalari ehtimoliy xususiyatga ega va qoidabuzarlik isboti hisoblanmaydi.", "Check results are probabilistic and don’t prove a violation.")}</p>
              <p>{L("Купленные проверки действуют 12 месяцев с даты оплаты.", "Sotib olingan tekshiruvlar toʻlov sanasidan boshlab 12 oy amal qiladi.", "Purchased checks are valid for 12 months from the payment date.")}</p>
            </>
          )}
        </Prose>
      </Section>
    </>
  );
}
