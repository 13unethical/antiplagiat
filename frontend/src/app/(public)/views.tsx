"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { DEFAULT_CONFIG, formatSum, getPublicConfig, sendLead, type PublicConfig } from "@/lib/public";
import { POSTS, findPost } from "@/lib/blog";
import { Icon, type IconName } from "../(app)/ui";
import { BlogCard, Card, PageHero, Prose, Section, SectionHead } from "./site";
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

type Audience = "student" | "teacher" | "org" | "api";
const AUDIENCES: Audience[] = ["student", "teacher", "org", "api"];

function Plan({
  title,
  price,
  text,
  points,
  cta,
  more,
}: {
  title: string;
  price: React.ReactNode;
  text: string;
  points: string[];
  cta: { href: string; label: string };
  more?: { href: string; label: string };
}) {
  return (
    <div className="max-w-3xl mx-auto bg-surface rounded-[20px] p-1.5">
      <p className="px-3.5 pt-2.5 pb-3 text-[15px] font-medium">{title}</p>
      <div className="grid md:grid-cols-2 gap-1.5">
        <div className="bg-gray-50 rounded-[15px] p-3 flex flex-col">
          <p className="px-1 text-sm leading-5 text-gray-600 flex-1">{text}</p>
          <div className="mt-3 bg-surface rounded-[12px] p-3">
            <p className="px-1 font-pixel text-[34px] leading-none tabular">{price}</p>
            <Link href={cta.href} className="btn w-full mt-3 h-10 bg-gray-900 text-canvas hover:bg-gray-800">{cta.label}</Link>
          </div>
          {more && (
            <Link href={more.href} className="mt-3 mb-1 self-center text-sm text-gray-600 hover:text-gray-900">
              {more.label} →
            </Link>
          )}
        </div>
        <ul className="px-3.5 py-3 md:py-4 space-y-2.5 self-center">
          {points.map((x) => <Check key={x}>{x}</Check>)}
        </ul>
      </div>
    </div>
  );
}

export function PricingView() {
  const { L, locale, num } = useT();
  const config = useConfig();
  const packages = config.packages ?? DEFAULT_CONFIG.packages!;
  const limits = config.limits ?? DEFAULT_CONFIG.limits!;
  const sum = L("сум", "soʻm", "UZS");
  const months = Math.round(limits.credits_valid_days / 30);
  const [aud, setAud] = useState<Audience>("student");
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("for") as Audience | null;
    if (q && AUDIENCES.includes(q)) setAud(q);
  }, []);
  function pick(a: Audience) {
    setAud(a);
    window.history.replaceState(null, "", a === "student" ? "/pricing" : `/pricing?for=${a}`);
  }
  const tabs: Record<Audience, string> = {
    student: L("Студенту", "Talabaga", "Students"),
    teacher: L("Преподавателю", "Oʻqituvchiga", "Teachers"),
    org: L("Вузу или школе", "OTM yoki maktabga", "Institutions"),
    api: "API",
  };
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
          "Выберите, кто вы, — покажем, сколько стоит и с чего начать.",
          "Kim ekaningizni tanlang — narxi va nimadan boshlashni koʻrsatamiz.",
          "Pick who you are and we’ll show the price and where to start.",
        )}
      />
      <Section className="!pt-8">
        <div className="flex justify-center">
        <div role="tablist" className="inline-grid grid-cols-2 sm:grid-cols-4 p-0.5 rounded-[10px] bg-gray-200 text-sm font-medium w-full sm:w-auto">
          {AUDIENCES.map((a) => (
            <button
              key={a}
              type="button"
              role="tab"
              aria-selected={aud === a}
              onClick={() => pick(a)}
              className={`h-9 px-4 rounded-lg ${aud === a ? "bg-surface" : "text-gray-600 hover:text-gray-900"}`}
            >
              {tabs[a]}
            </button>
          ))}
        </div>
        </div>

        <div className="mt-6">
          {aud === "student" && (
            <>
              <div className="grid md:grid-cols-3 gap-3 max-w-5xl mx-auto items-start">
                {packages.map((p, i) => {
                  const per = Math.round(p.price / p.credits);
                  const base = packages[0] ? packages[0].price / packages[0].credits : per;
                  const save = Math.round((1 - per / base) * 100);
                  const featured = i === 1;
                  return (
                    <div
                      key={p.code}
                      className={`bg-surface rounded-[20px] p-1.5 flex flex-col ${featured ? "shadow-[0_16px_48px_rgba(24,24,27,0.12)] md:-mt-2" : ""}`}
                    >
                      <div
                        className={`px-3.5 flex items-center justify-between gap-2 rounded-[15px] ${featured ? "theme-light bg-[#17181b] text-white pt-3 pb-8 -mb-5" : "pt-2.5 pb-3"}`}
                      >
                        <span className="text-[15px] font-medium">{names[p.code] ?? `${p.credits}`}</span>
                        {featured && <span className="font-pixel text-xs text-gray-400">{L("Выбор студентов", "Talabalar tanlovi", "Most popular")}</span>}
                      </div>
                      <div className="relative bg-gray-50 rounded-[15px] p-3">
                        <p className="px-1 text-sm leading-5 text-gray-600 min-h-[40px]">
                          {p.credits > 1
                            ? L(`${formatSum(per, locale)} сум за проверку`, `Bitta tekshiruv ${formatSum(per, locale)} soʻm`, `${formatSum(per, locale)} UZS per check`)
                            : L("Глубокий отчёт по одной работе", "Bitta ish boʻyicha chuqur hisobot", "A full report for one paper")}
                          {save > 0 && (
                            <span className="ml-1.5 inline-flex h-5 px-1.5 items-center rounded-[6px] bg-green-100 text-green-800 text-xs font-medium tabular align-middle">
                              −{save}%
                            </span>
                          )}
                        </p>
                        <div className="mt-3 bg-surface rounded-[12px] p-3">
                          <p className="flex items-baseline gap-1.5 px-1">
                            <span className="font-pixel text-[34px] leading-none tabular">{formatSum(p.price, locale)}</span>
                            <span className="text-sm text-gray-500">{sum}</span>
                          </p>
                          <Link
                            href={`/account/buy?package=${p.code}`}
                            className={`btn w-full mt-3 h-10 ${featured ? "bg-gray-900 text-canvas hover:bg-gray-800" : "btn-secondary"}`}
                          >
                            {L("Купить", "Sotib olish", "Buy")}
                          </Link>
                        </div>
                      </div>
                      <ul className="px-3.5 pt-4 pb-3 space-y-2.5">
                        <Check>{L("Антиплагиат: интернет, наука, узбекские источники", "Antiplagiat: internet, ilm-fan, oʻzbek manbalari", "Plagiarism: web, academic and Uzbek sources")}</Check>
                        <Check>{L("ИИ-анализ по разделам работы", "Ish boʻlimlari boʻyicha SI tahlili", "AI analysis by section")}</Check>
                        <Check>{L("PDF-отчёт и QR-проверка подлинности", "PDF hisobot va QR orqali haqiqiylik", "PDF report with a QR authenticity check")}</Check>
                        <Check>{L("Работа не попадает в базу", "Ish bazaga tushmaydi", "Your paper isn’t added to the database")}</Check>
                      </ul>
                    </div>
                  );
                })}
              </div>
              <p className="mt-6 text-sm text-gray-500 text-center">
                {L(
                  `1 проверка — до ${num(limits.words_per_credit)} слов · действует ${months} месяцев · Payme или Click`,
                  `1 tekshiruv — ${num(limits.words_per_credit)} soʻzgacha · ${months} oy amal qiladi · Payme yoki Click`,
                  `1 check covers up to ${num(limits.words_per_credit)} words · valid for ${months} months · Payme or Click`,
                )}
              </p>
            </>
          )}

          {aud === "teacher" && (
            <Plan
              title={L("Преподавателям", "Oʻqituvchilarga", "Teachers")}
              price={L("Бесплатно", "Bepul", "Free")}
              text={L(
                `${limits.teacher_free_weekly} полных проверок в неделю после подтверждения статуса. Нужно больше — докупите пакет.`,
                `Maqom tasdiqlangandan soʻng haftasiga ${limits.teacher_free_weekly} ta toʻliq tekshiruv. Koʻproq kerak boʻlsa — paket sotib oling.`,
                `${limits.teacher_free_weekly} full checks a week once your status is verified. Need more? Buy a package.`,
              )}
              points={[
                L("Антиплагиат с источниками совпадений", "Moslik manbalari bilan antiplagiat", "Plagiarism with match sources"),
                L("ИИ с подсветкой предложений", "Gaplar belgilangan SI tahlili", "AI with sentence highlighting"),
                L("Группы и классы, PDF-отчёты", "Guruhlar va sinflar, PDF hisobotlar", "Groups and classes, PDF reports"),
                L("Подтверждение по почте вуза — сразу", "OTM pochtasi orqali tasdiqlash — darhol", "Instant verification with a university email"),
              ]}
              cta={{ href: "/register?type=teacher", label: L("Получить бесплатный доступ", "Bepul kirish olish", "Get free access") }}
              more={{ href: "/teachers", label: L("Как это работает", "Qanday ishlaydi", "How it works") }}
            />
          )}

          {aud === "org" && (
            <Plan
              title={L("Вузы и школы", "OTM va maktablar", "Universities and schools")}
              price={L("По договору", "Shartnoma asosida", "By contract")}
              text={L(
                "Цена зависит от числа проверок в год. Оставьте заявку — пришлём предложение и подключим пилот.",
                "Narx yiliga tekshiruvlar soniga bogʻliq. Ariza qoldiring — taklif yuboramiz va pilotni ulaymiz.",
                "The price depends on checks per year. Leave a request and we’ll send an offer and set up a pilot.",
              )}
              points={[
                L("Годовой лимит проверок", "Yillik tekshiruvlar limiti", "An annual check allowance"),
                L("Кабинет администратора и преподаватели", "Administrator kabineti va oʻqituvchilar", "Admin dashboard and teacher seats"),
                L("Репозиторий работ вуза", "OTM ishlari repozitoriysi", "Your own paper repository"),
                L("Интеграция с LMS", "LMS bilan integratsiya", "LMS integration"),
              ]}
              cta={{ href: "/universities#lead", label: L("Оставить заявку", "Ariza qoldirish", "Request access") }}
              more={{ href: "/universities", label: L("Подробнее для вузов", "OTMlar uchun batafsil", "More for institutions") }}
            />
          )}

          {aud === "api" && (
            <Plan
              title="API"
              price={
                <>
                  {formatSum(limits.api_price_per_check, locale)} <span className="font-sans text-base font-medium text-gray-500">{sum} / {L("проверка", "tekshiruv", "check")}</span>
                </>
              }
              text={L(
                `Тестовый ключ — ${limits.api_test_free_checks} проверок бесплатно. Объёмные скидки по договору.`,
                `Test kaliti — ${limits.api_test_free_checks} ta tekshiruv bepul. Hajm boʻyicha chegirmalar shartnoma asosida.`,
                `A test key includes ${limits.api_test_free_checks} free checks. Volume discounts by contract.`,
              )}
              points={[
                L("Антиплагиат и ИИ одним запросом", "Antiplagiat va SI bitta soʻrovda", "Plagiarism and AI in one request"),
                L("Вебхук, когда отчёт готов", "Hisobot tayyor boʻlganda vebxuk", "A webhook when the report is ready"),
                L("Узбекский и русский", "Oʻzbek va rus tillari", "Uzbek and Russian"),
              ]}
              cta={{ href: "/register?type=developer", label: L("Получить тестовый ключ", "Test kalitini olish", "Get a test key") }}
              more={{ href: "/api", label: L("Документация API", "API hujjatlari", "API docs") }}
            />
          )}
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
  const features: [IconName, string, string][] = [
    ["clock", L("Очередь проверок", "Tekshiruvlar navbati", "Check queue"), L("Видно место в очереди и время, когда отчёт будет готов.", "Navbatdagi oʻrin va hisobot qachon tayyor boʻlishi koʻrinadi.", "See your place in the queue and when the report will be ready.")],
    ["users", L("Группы и студенты", "Guruhlar va talabalar", "Groups and students"), L("Раскладывайте работы по группам и студентам.", "Ishlarni guruhlar va talabalar boʻyicha ajrating.", "Organise papers by group and student.")],
    ["doc", L("PDF с QR-кодом", "QR kodli PDF", "PDF with a QR code"), L("Отчёт можно распечатать, а подлинность проверить по QR.", "Hisobotni chop etish, haqiqiyligini esa QR orqali tekshirish mumkin.", "Print the report; anyone can verify it via the QR code.")],
    ["plus", L("Коллеги — до 10", "Hamkasblar — 10 tagacha", "Up to 10 colleagues"), L("Пригласите преподавателей кафедры в один кабинет.", "Kafedra oʻqituvchilarini bitta kabinetga taklif qiling.", "Invite teachers from your department to one dashboard.")],
    ["search", L("ИИ по предложениям", "Gaplar boʻyicha SI", "AI by sentence"), L("Подсвечиваем конкретные предложения, а не только общий процент.", "Faqat umumiy foiz emas, aniq gaplarni belgilaymiz.", "We highlight specific sentences, not just an overall score.")],
    ["shield", L("База — только с согласия", "Baza — faqat rozilik bilan", "Database only with consent"), L("Работы студентов попадают в базу сравнения только с согласия.", "Talabalar ishlari solishtirish bazasiga faqat rozilik bilan tushadi.", "Student papers join the comparison database only with consent.")],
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
        <Card className="max-w-5xl mx-auto p-2">
          <ul className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {features.map(([icon, title, text]) => (
              <li key={title} className="bg-gray-50 rounded-[14px] p-5 md:p-6">
                <span className="w-10 h-10 rounded-[10px] bg-surface grid place-items-center text-gray-900">
                  <Icon name={icon} />
                </span>
                <p className="mt-5 text-base font-medium tracking-[-0.02em]">{title}</p>
                <p className="mt-1.5 text-sm leading-6 text-gray-600">{text}</p>
              </li>
            ))}
          </ul>
        </Card>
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
          <div className="grid grid-cols-2 p-0.5 rounded-[10px] bg-gray-200 text-sm font-medium max-w-xs">
            {(["university", "school"] as const).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => setType(k)}
                aria-pressed={type === k}
                className={`h-8 rounded-lg ${type === k ? "bg-surface" : "text-gray-600"}`}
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
        <div className="max-w-2xl mx-auto">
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
  const send = `curl -X POST ${API_BASE}/api/v1/checks \\
  -H "X-API-Key: mk_test_..." \\
  -F "file=@kurs_ishi.docx" \\
  -F "webhook_url=https://example.uz/markly-hook"`;
  const sendRes = `{"id": "6f1c…", "status": "processing"}`;
  const get = `curl ${API_BASE}/api/v1/checks/6f1c… \\
  -H "X-API-Key: mk_test_..."`;
  const getRes = `{"status": "done", "similarity_percent": 18.2, "ai_percent": 34.0, …}`;
  const steps = [
    L("Зарегистрируйтесь как «Разработчик API»", "«API dasturchisi» sifatida roʻyxatdan oʻting", "Sign up as an “API developer”"),
    L("Запросите тестовый ключ в кабинете", "Kabinetda test kalitini soʻrang", "Request a test key in your dashboard"),
    L("Передавайте ключ в заголовке X-API-Key", "Kalitni X-API-Key sarlavhasida yuboring", "Pass the key in the X-API-Key header"),
    L("Получайте результат по вебхуку или опросом", "Natijani vebxuk yoki soʻrov orqali oling", "Get results by webhook or polling"),
  ];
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
        <Card className="p-2">
          <h2 className="px-4 md:px-5 pt-4 pb-3 text-xl md:text-[22px] font-medium tracking-[-0.03em]">{L("Как начать", "Qanday boshlash kerak", "Getting started")}</h2>
          <ol className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
            {steps.map((t, i) => (
              <li key={t} className="bg-gray-50 rounded-[14px] p-5">
                <span className="font-pixel text-sm text-blue-600 tabular">0{i + 1}</span>
                <p className="mt-6 text-[15px] leading-snug font-medium tracking-[-0.01em]">{t}</p>
              </li>
            ))}
          </ol>
        </Card>

        <div className="mt-3 grid lg:grid-cols-[1fr_1.7fr] gap-3">
          <Card className="p-2 flex flex-col">
            <div className="p-4 md:p-5">
              <p className="text-sm text-gray-500">{L("Цена за проверку", "Bir tekshiruv narxi", "Price per check")}</p>
              <p className="mt-2 text-[40px] leading-none font-medium tracking-[-0.04em] tabular">
                {formatSum(limits.api_price_per_check, locale)}
                <span className="ml-1.5 text-lg text-gray-500 tracking-normal">{L("сум", "soʻm", "UZS")}</span>
              </p>
            </div>
            <div className="mt-auto grid gap-2">
              <div className="bg-gray-50 rounded-[14px] p-4 flex items-center gap-3">
                <span className="w-9 h-9 rounded-[10px] bg-surface grid place-items-center shrink-0"><Icon name="key" className="!w-4 !h-4" /></span>
                <p className="text-sm leading-5">
                  <span className="font-medium tabular">{limits.api_test_free_checks} {L("проверок бесплатно", "ta tekshiruv bepul", "free checks")}</span>
                  <span className="block text-gray-500">{L("на тестовом ключе", "test kalitida", "on a test key")}</span>
                </p>
              </div>
              <div className="bg-gray-50 rounded-[14px] p-4 flex items-center gap-3">
                <span className="w-9 h-9 rounded-[10px] bg-surface grid place-items-center shrink-0"><Icon name="shield" className="!w-4 !h-4" /></span>
                <p className="text-sm leading-5">
                  <span className="font-medium">{L("Работы не попадают в общую базу", "Ishlar umumiy bazaga tushmaydi", "Papers stay out of the shared database")}</span>
                  <span className="block text-gray-500">{L("всё, что отправлено через API", "API orqali yuborilgan hammasi", "anything sent through the API")}</span>
                </p>
              </div>
            </div>
          </Card>

          <div className="theme-light bg-[#17181b] text-gray-100 rounded-[20px] p-2 min-w-0 grid gap-2">
            {([
              [L("Отправить работу", "Ishni yuborish", "Send a paper"), send, sendRes],
              [L("Забрать результат", "Natijani olish", "Fetch the result"), get, getRes],
            ] as const).map(([label, cmd, res], i) => (
              <div key={label} className="p-4 md:p-5 bg-white/[0.04] rounded-[14px] min-w-0">
                <p className="flex items-center gap-2 text-sm text-gray-400">
                  <span className="font-pixel text-blue-400">0{i + 1}</span> {label}
                </p>
                <pre className="mt-3 text-[13px] leading-6 font-mono whitespace-pre overflow-x-auto">{cmd}</pre>
                <pre className="mt-2 text-[13px] leading-6 font-mono whitespace-pre overflow-x-auto text-gray-500">→ {res}</pre>
              </div>
            ))}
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
  const { L } = useT();
  return (
    <>
      <PageHero title={L("Блог", "Blog", "Blog")} lead={L("Об академической честности, ИИ и проверке работ.", "Akademik halollik, SI va ishlarni tekshirish haqida.", "On academic integrity, AI and checking written work.")} />
      <Section className="!pt-8">
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {POSTS.map((p, i) => (
            <BlogCard key={p.slug} post={p} dark={i === 0} />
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
  const meta: [string, string][] = [
    [L("Рубрика", "Rukn", "Category"), post.category[lang]],
    [L("Дата", "Sana", "Date"), date(post.date, { day: "numeric", month: "long", year: "numeric" })],
    [L("Чтение", "Oʻqish", "Reading"), `${post.minutes} ${L("мин", "daq", "min")}`],
  ];
  const more = POSTS.filter((p) => p.slug !== post.slug).slice(0, 2);
  return (
    <article className="max-w-6xl mx-auto px-4 pt-6 md:pt-10 pb-14 md:pb-20">
      <div>
        <header className="grid md:grid-cols-[200px_1fr] gap-x-8 gap-y-6 md:px-2 pt-6 md:pt-10 pb-8 md:pb-10">
          <Link href="/blog" className="self-start inline-flex items-center gap-1.5 text-sm text-gray-600 hover:text-gray-900">
            <span aria-hidden>←</span> {L("Все статьи", "Barcha maqolalar", "All posts")}
          </Link>
          <div>
            <h1 className="text-[30px] md:text-[44px] leading-[1.08] font-medium tracking-[-0.04em] max-w-3xl">{post.title[lang]}</h1>
            <dl className="mt-6 flex flex-wrap gap-x-10 gap-y-2 text-sm">
              {meta.map(([k, v]) => (
                <div key={k} className="flex gap-2">
                  <dt className="text-gray-500">{k}</dt>
                  <dd className="font-medium">{v}</dd>
                </div>
              ))}
            </dl>
          </div>
        </header>
        <div aria-hidden className="h-[180px] md:h-[280px] rounded-[20px] bg-surface grid place-items-center overflow-hidden">
          <span className="font-pixel text-[96px] md:text-[160px] leading-none tracking-tight text-gray-200">{post.cover}</span>
        </div>
        <div className="max-w-[680px] mx-auto px-4 py-10 md:py-14">
          <Prose>
            {post.body[lang].map((b, i) => (b.startsWith("## ") ? <h2 key={i}>{b.slice(3)}</h2> : <p key={i}>{b}</p>))}
          </Prose>
          <div className="mt-12 bg-surface rounded-[20px] p-5 md:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <p className="text-base font-medium">{L("Проверьте свой текст на ИИ бесплатно", "Matningizni SI ga bepul tekshiring", "Check your own text for AI for free")}</p>
            <Link href="/" className="btn btn-primary">{L("Проверить", "Tekshirish", "Check now")}</Link>
          </div>
        </div>
      </div>
      {more.length > 0 && (
        <div className="mt-14 md:mt-20">
          <h2 className="text-center text-[26px] md:text-[32px] leading-[1.15] font-medium tracking-[-0.04em] mb-8">{L("Читайте также", "Yana oʻqing", "Read next")}</h2>
          <div className="grid sm:grid-cols-2 gap-3 max-w-4xl mx-auto">
            {more.map((p) => (
              <BlogCard key={p.slug} post={p} />
            ))}
          </div>
        </div>
      )}
    </article>
  );
}

/* ── О нас, контакты, документы ───────────────────────────────────────── */

export function AboutView() {
  const { L } = useT();
  const principles: [IconName, string, string][] = [
    [
      "library",
      L("Понимаем узбекский", "Oʻzbek tilini tushunamiz", "We understand Uzbek"),
      L(
        "Латиница и кириллица, разные апострофы в «oʻ» и «gʻ», смешанные тексты — всё приводим к одному виду перед сравнением.",
        "Lotin va kirill, «oʻ» va «gʻ» dagi turli apostroflar, aralash matnlar — solishtirishdan oldin hammasini bir koʻrinishga keltiramiz.",
        "Latin and Cyrillic, the different apostrophes in “oʻ” and “gʻ”, mixed texts: we normalise it all before comparing.",
      ),
    ],
    [
      "check",
      L("Честно о точности", "Aniqlik haqida ochiq", "Honest about accuracy"),
      L(
        "Не обещаем 100%. Отчёт показывает источники и фрагменты, чтобы каждое совпадение можно было проверить глазами.",
        "100% vaʼda qilmaymiz. Hisobot manbalar va boʻlaklarni koʻrsatadi — har bir moslikni oʻzingiz tekshira olasiz.",
        "We don’t promise 100%. Reports show sources and passages so you can verify every match yourself.",
      ),
    ],
    [
      "shield",
      L("Работы остаются вашими", "Ishlar sizniki boʻlib qoladi", "Your papers stay yours"),
      L(
        "Работы, которые вы проверяете сами, никогда не попадают в базу сравнения.",
        "Oʻzingiz tekshirgan ishlar hech qachon solishtirish bazasiga tushmaydi.",
        "Papers you check for yourself are never added to the comparison database.",
      ),
    ],
  ];
  return (
    <>
      <PageHero title={L("О Markly", "Markly haqida", "About Markly")} />
      <Section className="!pt-8">
        <div className="max-w-5xl mx-auto grid gap-3">
          <Card className="p-2 grid md:grid-cols-[1.4fr_1fr] gap-2">
            <div className="p-4 md:p-8">
              <p className="text-[22px] md:text-[28px] leading-[1.2] font-medium tracking-[-0.03em]">
                {L(
                  "Markly — сервис проверки письменных работ для Узбекистана. Мы делаем антиплагиат и детектор ИИ, которые по-настоящему понимают узбекский язык в латинице и кириллице, а также русский.",
                  "Markly — Oʻzbekiston uchun yozma ishlarni tekshirish xizmati. Biz lotin va kirill alifbosidagi oʻzbek tilini, shuningdek rus tilini chinakam tushunadigan antiplagiat va SI detektorini yaratamiz.",
                  "Markly checks written work for Uzbekistan. We build a plagiarism checker and an AI detector that genuinely understand Uzbek in both Latin and Cyrillic script, as well as Russian.",
                )}
              </p>
              <p className="mt-5 text-base leading-7 text-gray-600">
                {L(
                  "Наша цель — помочь преподавателям тратить время на содержание работ, а студентам — заранее увидеть слабые места своего текста.",
                  "Maqsadimiz — oʻqituvchilarga vaqtini ishlar mazmuniga sarflashga, talabalarga esa matnining zaif joylarini oldindan koʻrishga yordam berish.",
                  "We want teachers to spend their time on what a paper says, and students to spot the weak points in their text before they hand it in.",
                )}
              </p>
            </div>
            <div className="theme-light bg-[#17181b] text-white rounded-[15px] p-6 md:p-8 flex flex-col justify-between gap-8">
              <p className="text-sm text-gray-400">{L("Языки проверки", "Tekshiruv tillari", "Languages we check")}</p>
              <ul className="font-pixel text-[26px] md:text-[30px] leading-[1.25]">
                <li>Oʻzbek</li>
                <li>Ўзбек</li>
                <li>Русский</li>
                <li className="text-gray-500">English</li>
              </ul>
            </div>
          </Card>
          <div className="grid md:grid-cols-3 gap-3">
            {principles.map(([icon, title, text]) => (
              <Card key={title} className="p-6">
                <span className="w-10 h-10 rounded-[10px] bg-gray-100 grid place-items-center"><Icon name={icon} /></span>
                <p className="mt-5 text-lg font-medium tracking-[-0.02em]">{title}</p>
                <p className="mt-2 text-sm leading-6 text-gray-600">{text}</p>
              </Card>
            ))}
          </div>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            <Link href="/" className="btn btn-primary h-10 px-5">{L("Проверить текст", "Matnni tekshirish", "Check a text")}</Link>
            <Link href="/contacts" className="btn btn-secondary h-10 px-5">{L("Контакты", "Aloqa", "Contacts")}</Link>
          </div>
          <p className="text-center text-xs text-gray-400">{L("Текст страницы будет дополнен.", "Sahifa matni toʻldiriladi.", "More content coming soon.")}</p>
        </div>
      </Section>
    </>
  );
}

export function ContactsView() {
  const { L } = useT();
  const items: [string, string, string | null][] = [
    ["Email", "hello@markly.study", "mailto:hello@markly.study"],
    ["Telegram", "@markly_support", "https://t.me/markly_support"],
    [L("Адрес", "Manzil", "Address"), L("Ташкент, Узбекистан", "Toshkent, Oʻzbekiston", "Tashkent, Uzbekistan"), null],
  ];
  return (
    <>
      <PageHero
        title={L("Контакты", "Aloqa", "Contacts")}
        lead={L(
          "Напишите нам или оставьте сообщение в форме — ответим на почту или в Telegram.",
          "Bizga yozing yoki formada xabar qoldiring — pochta yoki Telegram orqali javob beramiz.",
          "Write to us or leave a message in the form, and we’ll reply by email or Telegram.",
        )}
      />
      <Section className="!pt-8">
        <div className="max-w-5xl mx-auto grid lg:grid-cols-[1fr_1.3fr] gap-3 items-start">
          <Card className="p-2 grid gap-2">
            {items.map(([label, value, href]) => {
              const body = (
                <>
                  <span>
                    <span className="block font-pixel text-xs text-gray-500">{label}</span>
                    <span className="mt-1.5 block text-lg font-medium tracking-[-0.02em]">{value}</span>
                  </span>
                  {href && <span aria-hidden className="text-gray-400 group-hover:text-gray-900 transition-colors">→</span>}
                </>
              );
              const cls = "group bg-gray-50 rounded-[15px] p-5 flex items-center justify-between gap-4";
              return href ? (
                <a key={label} href={href} target={href.startsWith("http") ? "_blank" : undefined} rel="noreferrer" className={`${cls} hover:bg-gray-100 transition-colors`}>
                  {body}
                </a>
              ) : (
                <div key={label} className={cls}>{body}</div>
              );
            })}
            <p className="px-3 py-2 text-xs text-gray-400">{L("Контакты — заглушка, уточните перед запуском.", "Aloqa maʼlumotlari — vaqtinchalik.", "Placeholder contacts; confirm before launch.")}</p>
          </Card>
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
