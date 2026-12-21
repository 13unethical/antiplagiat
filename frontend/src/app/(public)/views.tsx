"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ApiError } from "@/lib/api";
import { useT } from "@/lib/i18n";
import {
  API_BUNDLES,
  BASE_URL,
  API_SERVICES,
  API_VOLUME_OPTIONS,
  DEFAULT_CONFIG,
  formatSum,
  matchBundle,
  priceForServices,
  sendLead,
  type ApiBundleCode,
  type ApiServiceCode,
} from "@/lib/public";
import { POSTS, findPost } from "@/lib/blog";
import { Icon, type IconName } from "../(app)/ui";
import { BlogCard, Card, PageHero, Prose, Section, SectionHead, useConfig } from "./site";
import { Captcha } from "./tool";
import { Faq } from "./sections";
import { CONTACTS, contactLinks } from "@/lib/contacts";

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
  const paymentsOpen = config.payments_open !== false;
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
                        className={`px-3.5 flex items-center justify-between gap-2 rounded-[15px] ${featured ? "bg-[#17181b] text-white pt-3 pb-8 -mb-5" : "pt-2.5 pb-3"}`}
                      >
                        <span className="text-[15px] font-medium">{names[p.code] ?? `${p.credits}`}</span>
                        {featured && <span className="font-pixel text-xs text-gray-400">{L("Выбор студентов", "Talabalar tanlovi", "Most popular")}</span>}
                      </div>
                      <div className="relative bg-gray-50 rounded-[15px] p-3">
                        <p className="px-1 text-sm leading-5 text-gray-600 min-h-[40px]">
                          {p.credits > 1
                            ? L(`${formatSum(per, locale)} сум за проверку`, `Bitta tekshiruv ${formatSum(per, locale)} soʻm`, `${formatSum(per, locale)} UZS per check`)
                            : L("Полный отчёт по одной работе", "Bitta ish boʻyicha toʻliq hisobot", "A full report for one paper")}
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
                          {paymentsOpen ? (
                            <Link
                              href={`/account/buy?package=${p.code}`}
                              className={`btn w-full mt-3 h-10 ${featured ? "bg-gray-900 text-canvas hover:bg-gray-800" : "btn-secondary"}`}
                            >
                              {L("Купить", "Sotib olish", "Buy")}
                            </Link>
                          ) : (
                            <span className={`btn w-full mt-3 h-10 pointer-events-none opacity-70 ${featured ? "bg-gray-900 text-canvas" : "btn-secondary"}`}>
                              {L("Оплата скоро", "Toʻlov tez orada", "Payment coming soon")}
                            </span>
                          )}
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
                  `1 проверка — до ${num(limits.words_per_credit)} слов · действует ${months} месяцев. Онлайн-оплату подключим после регистрации ООО.`,
                  `1 tekshiruv — ${num(limits.words_per_credit)} soʻzgacha · ${months} oy amal qiladi. Onlayn toʻlov MChJ roʻyxatdan oʻtgach ulanadi.`,
                  `1 check covers up to ${num(limits.words_per_credit)} words · valid for ${months} months. Online payment will be connected after the company is registered.`,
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
              cta={{ href: "/login?next=%2Fteacher", label: L("Получить бесплатный доступ", "Bepul kirish olish", "Get free access") }}
              more={{ href: "/teachers", label: L("Как это работает", "Qanday ishlaydi", "How it works") }}
            />
          )}

          {aud === "org" && (
            <Plan
              title={L("Вузы и школы", "OTM va maktablar", "Universities and schools")}
              price={L("По договору", "Shartnoma asosida", "By contract")}
              text={L(
                "Цена зависит от числа студентов или учеников. Оставьте заявку — пришлём предложение и подключим пилот.",
                "Narx talabalar yoki oʻquvchilar soniga bogʻliq. Ariza qoldiring — taklif yuboramiz va pilotni ulaymiz.",
                "The price depends on the number of students or pupils. Leave a request and we’ll send an offer and set up a pilot.",
              )}
              points={[
                L("Вуз: цена за студента в год, преподавателей — без лимита", "OTM: talaba uchun yiliga, oʻqituvchilar — limitsiz", "University: priced per student per year, unlimited teachers"),
                L("Школа: тариф до 10 учителей", "Maktab: 10 tagacha oʻqituvchi tarifi", "School: a plan for up to 10 teachers"),
                L("База работ вуза", "OTM ishlari bazasi", "Your own paper database"),
                L("Интеграция с LMS", "LMS bilan integratsiya", "LMS integration"),
              ]}
              cta={{ href: "/universities#lead", label: L("Оставить заявку", "Ariza qoldirish", "Request access") }}
              more={{ href: "/universities", label: L("Подробнее для вузов", "OTMlar uchun batafsil", "More for institutions") }}
            />
          )}

          {aud === "api" && (
            <div className="max-w-5xl mx-auto space-y-6">
              <p className="text-sm text-gray-600 text-center max-w-2xl mx-auto">
                {L(
                  `Платите только за нужные услуги. Тестовый ключ — ${limits.api_test_free_checks} запросов бесплатно. Полный прайс и примеры — на странице API.`,
                  `Faqat kerakli xizmatlar uchun toʻlaysiz. Test kaliti — ${limits.api_test_free_checks} ta soʻrov bepul. Toʻliq narxlar va misollar — API sahifasida.`,
                  `Pay only for the services you need. A test key includes ${limits.api_test_free_checks} free requests. Full prices and examples are on the API page.`,
                )}
              </p>
              <div className="grid sm:grid-cols-3 gap-3">
                {API_BUNDLES.map((b) => (
                  <div
                    key={b.code}
                    className={`bg-surface rounded-[20px] p-1.5 flex flex-col ${b.featured ? "shadow-[0_16px_48px_rgba(24,24,27,0.12)]" : ""}`}
                  >
                    <div
                      className={`px-3.5 flex items-center justify-between gap-2 rounded-[15px] ${
                        b.featured ? "bg-[#17181b] text-white pt-3 pb-8 -mb-5" : "pt-2.5 pb-3"
                      }`}
                    >
                      <span className="text-[15px] font-medium">{apiBundleName(b.code, L)}</span>
                      {b.featured && (
                        <span className="font-pixel text-xs text-gray-400">
                          {L("Популярный", "Mashhur", "Popular")}
                        </span>
                      )}
                    </div>
                    <div className="relative bg-gray-50 rounded-[15px] p-3 flex-1 flex flex-col">
                      <p className="px-1 text-sm leading-5 text-gray-600 min-h-[40px]">
                        {b.services.map((c) => apiServiceName(c, L)).join(" · ")}
                      </p>
                      <div className="mt-3 bg-surface rounded-[12px] p-3 mt-auto">
                        <p className="flex items-baseline gap-1.5 px-1">
                          <span className="font-pixel text-[34px] leading-none tabular">{formatSum(b.price, locale)}</span>
                          <span className="text-sm text-gray-500">{sum}</span>
                        </p>
                        <Link
                          href="/login?next=%2Fdeveloper"
                          className={`btn w-full mt-3 h-10 ${b.featured ? "bg-gray-900 text-canvas hover:bg-gray-800" : "btn-secondary"}`}
                        >
                          {L("Получить ключ", "Kalit olish", "Get a key")}
                        </Link>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
              <p className="text-center text-sm text-gray-500">
                <Link href="/api#pricing" className="link">
                  {L("Все услуги по отдельности →", "Barcha xizmatlar alohida →", "All services individually →")}
                </Link>
              </p>
            </div>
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
      L("Телефон, Telegram, Google или email — за минуту, без анкет.", "Telefon, Telegram, Google yoki email — bir daqiqada, anketalarsiz.", "Use your phone, Telegram, Google or email. It takes a minute, no forms."),
    ],
    [
      L("Подтвердите, что вы преподаватель", "Oʻqituvchi ekanligingizni tasdiqlang", "Verify you’re a teacher"),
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
        <Link href="/login?next=%2Fteacher" className="btn btn-primary h-10 px-5">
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

/* ── Вузы, школы, бизнес: заявка и страницы ───────────────────────────── */

type OrgType = "university" | "school" | "business";

function LeadForm({ kind, initialType = "university" }: { kind: "org" | "contact"; initialType?: OrgType }) {
  const { L } = useT();
  const config = useConfig();
  const [type, setType] = useState<OrgType>(initialType);
  const [form, setForm] = useState({
    org_name: "", contact_name: "", phone: "", telegram: "", email: "", message: "",
    teachers_count: "", students_count: "", works_per_month: "",
  });
  const [captcha, setCaptcha] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [error, setError] = useState("");

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm({ ...form, [k]: e.target.value });
  const intOrNull = (v: string) => (v.trim() === "" ? null : Math.max(0, parseInt(v, 10) || 0));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setState("busy");
    try {
      await sendLead({
        kind: kind === "org" ? type : "contact",
        org_name: form.org_name,
        contact_name: form.contact_name,
        phone: form.phone,
        telegram: form.telegram,
        email: form.email,
        message: form.message,
        ...(kind === "org"
          ? {
              teachers_count: type === "business" ? null : intOrNull(form.teachers_count),
              students_count: type === "business" ? null : intOrNull(form.students_count),
              works_per_month: intOrNull(form.works_per_month),
            }
          : {}),
        captcha_token: captcha,
      });
      setState("done");
    } catch (err) {
      setState("idle");
      const code = err instanceof ApiError ? err.message : "";
      setError(
        code === "captcha_failed"
          ? L("Подтвердите, что вы не робот.", "Robot emasligingizni tasdiqlang.", "Please confirm you’re not a robot.")
          : code === "contact_required"
            ? L("Укажите телефон, Telegram или email.", "Telefon, Telegram yoki emailni kiriting.", "Please enter a phone number, Telegram or email.")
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

  const typeLabel: Record<OrgType, string> = {
    university: L("Вуз", "OTM", "University"),
    school: L("Школа", "Maktab", "School"),
    business: L("Бизнес", "Biznes", "Business"),
  };
  const num = (id: keyof typeof form, label: string) => (
    <div>
      <label className="field-label" htmlFor={id}>{label}</label>
      <input id={id} className="field tabular" inputMode="numeric" pattern="[0-9]*" value={form[id]} onChange={set(id)} />
    </div>
  );

  return (
    <Card className="p-6 md:p-8">
      <form onSubmit={submit} className="grid gap-4">
        {kind === "org" && (
          <div className="grid grid-cols-3 p-0.5 rounded-[10px] bg-gray-200 text-sm font-medium max-w-sm">
            {(["university", "school", "business"] as const).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => setType(k)}
                aria-pressed={type === k}
                className={`h-8 rounded-lg ${type === k ? "bg-surface" : "text-gray-600"}`}
              >
                {typeLabel[k]}
              </button>
            ))}
          </div>
        )}
        {kind === "org" && (
          <div>
            <label className="field-label" htmlFor="org_name">
              {type === "business" ? L("Компания", "Kompaniya", "Company") : L("Организация", "Tashkilot", "Organisation")}
            </label>
            <input id="org_name" className="field" value={form.org_name} onChange={set("org_name")} required />
          </div>
        )}
        <div>
          <label className="field-label" htmlFor="contact_name">{L("Ваше имя", "Ismingiz", "Your name")}</label>
          <input id="contact_name" className="field" value={form.contact_name} onChange={set("contact_name")} required minLength={2} />
        </div>
        <div className="grid sm:grid-cols-3 gap-4">
          <div>
            <label className="field-label" htmlFor="phone">{L("Телефон", "Telefon", "Phone")}</label>
            <input id="phone" className="field" type="tel" placeholder="+998 90 123 45 67" value={form.phone} onChange={set("phone")} />
          </div>
          <div>
            <label className="field-label" htmlFor="telegram">Telegram</label>
            <input id="telegram" className="field" placeholder="@username" value={form.telegram} onChange={set("telegram")} />
          </div>
          <div>
            <label className="field-label" htmlFor="email">Email</label>
            <input id="email" className="field" type="email" value={form.email} onChange={set("email")} />
          </div>
        </div>
        {kind === "org" && (
          <div className={`grid gap-4 ${type === "business" ? "sm:grid-cols-1" : "sm:grid-cols-3"}`}>
            {type !== "business" && num("teachers_count", L("Преподавателей", "Oʻqituvchilar", "Teachers"))}
            {type !== "business" &&
              num("students_count", type === "school" ? L("Учеников", "Oʻquvchilar", "Pupils") : L("Студентов", "Talabalar", "Students"))}
            {num("works_per_month", L("Работ в месяц", "Oyiga ishlar", "Papers per month"))}
          </div>
        )}
        <div>
          <label className="field-label" htmlFor="message">
            {kind === "org" ? L("Комментарий (необязательно)", "Izoh (ixtiyoriy)", "Comment (optional)") : L("Сообщение", "Xabar", "Message")}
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

function LeadSection({ type, title, lead }: { type: OrgType; title: string; lead: string }) {
  return (
    <Section id="lead" className="!pt-0">
      <div className="max-w-2xl mx-auto">
        <SectionHead title={title} lead={lead} />
        <LeadForm kind="org" initialType={type} />
      </div>
    </Section>
  );
}

function FeatureCards({ items }: { items: [IconName, string, string][] }) {
  return (
    <Section>
      <div className="grid md:grid-cols-3 gap-4">
        {items.map(([icon, title, text]) => (
          <Card key={title} className="p-6">
            <Icon name={icon} className="text-blue-600" />
            <p className="mt-4 text-lg font-semibold">{title}</p>
            <p className="mt-2 text-sm text-gray-600">{text}</p>
          </Card>
        ))}
      </div>
    </Section>
  );
}

export function UniversitiesView() {
  const { L } = useT();
  return (
    <>
      <PageHero
        title={L("Markly для вузов", "OTMlar uchun Markly", "Markly for universities")}
        lead={L(
          "Единая система проверки письменных работ: администратор управляет преподавателями и лимитами, преподаватели проверяют работы, руководство видит статистику.",
          "Yozma ishlarni tekshirishning yagona tizimi: administrator oʻqituvchilar va limitlarni boshqaradi, oʻqituvchilar ishlarni tekshiradi, rahbariyat statistikani koʻradi.",
          "One system for checking written work: the admin manages teachers and limits, teachers check papers, and leadership sees the statistics.",
        )}
      >
        <a href="#lead" className="btn btn-primary h-10 px-5">{L("Оставить заявку", "Ariza qoldirish", "Request access")}</a>
        <Link href="/schools" className="btn btn-secondary h-10 px-5">{L("Для школ →", "Maktablar uchun →", "For schools →")}</Link>
      </PageHero>
      <FeatureCards
        items={[
          ["users", L("Без лимита преподавателей", "Oʻqituvchilar limitisiz", "No teacher limit"), L("Подключайте всех преподавателей вуза: приглашения, лимиты, все проверки — в кабинете администратора.", "OTMning barcha oʻqituvchilarini ulang: takliflar, limitlar, barcha tekshiruvlar — administrator kabinetida.", "Add every teacher at your university: invitations, limits and all checks live in the admin dashboard.")],
          ["library", L("База работ", "Ishlar bazasi", "Paper database"), L("Собственная база работ вуза: новые работы сравниваются с прошлыми курсами. Только с согласия.", "OTMning oʻz ishlar bazasi: yangi ishlar oʻtgan kurslar bilan solishtiriladi. Faqat rozilik bilan.", "Your own database of past papers, so new work is compared with earlier years. Only with consent.")],
          ["server", L("Интеграции", "Integratsiyalar", "Integrations"), L("Moodle и Canvas через LTI 1.3, REST API и вебхуки, импорт архивов.", "LTI 1.3 orqali Moodle va Canvas, REST API va vebxuklar, arxivlarni import qilish.", "Moodle and Canvas via LTI 1.3, a REST API with webhooks, and archive import.")],
        ]}
      />
      <Section className="!pt-0">
        <Card className="max-w-3xl mx-auto p-6 md:p-8 text-center">
          <p className="text-xl font-semibold">{L("Цена — за студента в год", "Narx — talaba uchun yiliga", "Priced per student per year")}</p>
          <p className="mt-2 text-sm text-gray-600 max-w-xl mx-auto">
            {L(
              "Чем больше студентов, тем ниже цена за каждого. Преподавателей можно подключать без ограничений. Оставьте заявку — пришлём предложение и подключим пилот.",
              "Talabalar qancha koʻp boʻlsa, har biri uchun narx shuncha past. Oʻqituvchilarni cheklovsiz ulash mumkin. Ariza qoldiring — taklif yuboramiz va pilotni ulaymiz.",
              "The more students, the lower the price for each. Teachers are unlimited. Leave a request and we’ll send an offer and set up a pilot.",
            )}
          </p>
        </Card>
      </Section>
      <LeadSection
        type="university"
        title={L("Заявка на подключение", "Ulanish uchun ariza", "Request access")}
        lead={L("Расскажите о вузе — подготовим предложение и тестовый доступ.", "OTM haqida aytib bering — taklif va test kirishini tayyorlaymiz.", "Tell us about your university and we’ll prepare an offer and trial access.")}
      />
    </>
  );
}

export function SchoolsView() {
  const { L } = useT();
  return (
    <>
      <PageHero
        title={L("Markly для школ", "Maktablar uchun Markly", "Markly for schools")}
        lead={L(
          "Простой тариф «Школа»: кабинет администратора и до 10 учителей, проверка рефератов и творческих работ на ИИ и плагиат.",
          "Oddiy «Maktab» tarifi: administrator kabineti va 10 tagacha oʻqituvchi, referat va ijodiy ishlarni SI va plagiatga tekshirish.",
          "A simple School plan: an admin dashboard with up to 10 teachers, and AI and plagiarism checks for essays and creative work.",
        )}
      >
        <a href="#lead" className="btn btn-primary h-10 px-5">{L("Оставить заявку", "Ariza qoldirish", "Request access")}</a>
        <Link href="/universities" className="btn btn-secondary h-10 px-5">{L("Для вузов →", "OTMlar uchun →", "For universities →")}</Link>
      </PageHero>
      <FeatureCards
        items={[
          ["users", L("До 10 учителей", "10 tagacha oʻqituvchi", "Up to 10 teachers"), L("Тариф «Школа» включает до 10 учителей. Администратор приглашает их и видит все проверки.", "«Maktab» tarifi 10 tagacha oʻqituvchini oʻz ichiga oladi. Administrator ularni taklif qiladi va barcha tekshiruvlarni koʻradi.", "The School plan includes up to 10 teachers. The admin invites them and sees every check.")],
          ["school", L("Группы и классы", "Guruhlar va sinflar", "Groups and classes"), L("Раскладывайте работы по классам и ученикам, сохраняйте историю проверок.", "Ishlarni sinflar va oʻquvchilar boʻyicha ajrating, tekshiruvlar tarixini saqlang.", "Organise work by class and pupil and keep a history of checks.")],
          ["shield", L("Понятно и безопасно", "Tushunarli va xavfsiz", "Clear and safe"), L("Отчёт с источниками и подсветкой. Работы учеников попадают в базу только с согласия.", "Manbalar va belgilangan joylar bilan hisobot. Oʻquvchilar ishlari bazaga faqat rozilik bilan tushadi.", "A report with sources and highlighting. Pupils’ work enters the database only with consent.")],
        ]}
      />
      <LeadSection
        type="school"
        title={L("Заявка для школы", "Maktab uchun ariza", "Request for your school")}
        lead={L("Оставьте контакты — подберём тариф и подключим пилот.", "Aloqa maʼlumotlarini qoldiring — tarifni tanlaymiz va pilotni ulaymiz.", "Leave your contacts and we’ll pick a plan and set up a pilot.")}
      />
    </>
  );
}

export function BusinessView() {
  const { L, locale, num } = useT();
  const config = useConfig();
  const limits = config.limits ?? DEFAULT_CONFIG.limits!;
  const sum = L("сум", "soʻm", "UZS");
  const problem = [
    L("Нужно проверять много текстов — вручную это долго и дорого.", "Koʻp matnlarni tekshirish kerak — qoʻlda bu uzoq va qimmat.", "You have to check lots of texts, and doing it by hand is slow and expensive."),
    L("Обычные детекторы плохо понимают узбекский язык, особенно латиницу.", "Oddiy detektorlar oʻzbek tilini, ayniqsa lotin yozuvini yaxshi tushunmaydi.", "Common detectors handle Uzbek badly, especially Latin script."),
    L("Нужен результат в вашей системе, а не ещё один сайт.", "Natija sizning tizimingizda kerak, yana bir sayt emas.", "You need results inside your own system, not yet another website."),
  ];
  const solution = [
    L("ИИ-детектор и антиплагиат, которые понимают узбекский, русский и английский.", "Oʻzbek, rus va ingliz tillarini tushunadigan SI detektori va antiplagiat.", "An AI detector and plagiarism check that understand Uzbek, Russian and English."),
    L("Один API-запрос — готовый отчёт: проценты, источники, флаги обхода.", "Bitta API soʻrovi — tayyor hisobot: foizlar, manbalar, chetlab oʻtish belgilari.", "One API request returns a finished report: percentages, sources and bypass flags."),
  ];
  const features: [IconName, string, string][] = [
    ["server", "REST API", L("Отправляйте текст или файл — получайте JSON с результатом.", "Matn yoki fayl yuboring — natija bilan JSON oling.", "Send text or a file and get JSON back.")],
    ["upload", L("Пакетные проверки", "Paketli tekshiruvlar", "Batch checks"), L("Загружайте сотни работ подряд, отчёты собираются в очереди.", "Yuzlab ishni ketma-ket yuklang, hisobotlar navbatda tayyorlanadi.", "Upload hundreds of papers in a row; reports are built in a queue.")],
    ["activity", L("Вебхуки", "Vebxuklar", "Webhooks"), L("Сообщим вашей системе, когда отчёт готов — не нужно опрашивать API.", "Hisobot tayyor boʻlganda tizimingizga xabar beramiz — API ni soʻrab turish shart emas.", "We notify your system when a report is ready, so there’s no polling.")],
  ];
  return (
    <>
      <PageHero
        title={L("Markly для бизнеса", "Biznes uchun Markly", "Markly for business")}
        lead={L(
          "Проверка текстов на ИИ и плагиат через API — для образовательных платформ, HR, издательств и агентств.",
          "Matnlarni SI va plagiatga API orqali tekshirish — taʼlim platformalari, HR, nashriyotlar va agentliklar uchun.",
          "AI and plagiarism checks through an API, for education platforms, HR, publishers and agencies.",
        )}
      >
        <Link href="/login?next=%2Fdeveloper" className="btn btn-primary h-10 px-5">{L("Получить тестовый ключ", "Test kalitini olish", "Get a test key")}</Link>
        <a href="#lead" className="btn btn-secondary h-10 px-5">{L("Оставить заявку", "Ariza qoldirish", "Request access")}</a>
      </PageHero>
      <Section>
        <div className="grid md:grid-cols-2 gap-4 max-w-5xl mx-auto">
          <Card className="p-6">
            <p className="font-pixel text-xs text-gray-500">{L("Проблема", "Muammo", "The problem")}</p>
            <ul className="mt-4 space-y-3">{problem.map((x) => <Check key={x}>{x}</Check>)}</ul>
          </Card>
          <Card className="p-6">
            <p className="font-pixel text-xs text-gray-500">{L("Решение", "Yechim", "The solution")}</p>
            <ul className="mt-4 space-y-3">{solution.map((x) => <Check key={x}>{x}</Check>)}</ul>
          </Card>
        </div>
      </Section>
      <Section className="!pt-0">
        <SectionHead title={L("Что получаете", "Nimalar olasiz", "What you get")} />
        <div className="grid md:grid-cols-3 gap-4">
          {features.map(([icon, title, text]) => (
            <Card key={title} className="p-6">
              <Icon name={icon} className="text-blue-600" />
              <p className="mt-4 text-lg font-semibold">{title}</p>
              <p className="mt-2 text-sm text-gray-600">{text}</p>
            </Card>
          ))}
        </div>
      </Section>
      <Section className="!pt-0">
        <SectionHead
          title={L("Цены", "Narxlar", "Pricing")}
          lead={L(
            `Платите только за запросы. Тестовый ключ — ${num(limits.api_test_free_checks)} запросов бесплатно.`,
            `Faqat soʻrovlar uchun toʻlaysiz. Test kaliti — ${num(limits.api_test_free_checks)} ta soʻrov bepul.`,
            `Pay only per request. A test key includes ${num(limits.api_test_free_checks)} free requests.`,
          )}
        />
        <div className="grid sm:grid-cols-3 gap-3 max-w-4xl mx-auto">
          {API_BUNDLES.map((b) => (
            <Card key={b.code} className="p-5">
              <p className="text-[15px] font-medium">{apiBundleName(b.code, L)}</p>
              <p className="mt-2 text-sm text-gray-600 min-h-[40px]">{b.services.map((c) => apiServiceName(c, L)).join(" · ")}</p>
              <p className="mt-3 flex items-baseline gap-1.5">
                <span className="font-pixel text-[30px] leading-none tabular">{formatSum(b.price, locale)}</span>
                <span className="text-sm text-gray-500">{sum} / {L("запрос", "soʻrov", "request")}</span>
              </p>
            </Card>
          ))}
        </div>
        <p className="mt-5 text-center text-sm">
          <Link href="/api" className="link">{L("Собрать свой набор услуг на странице API →", "API sahifasida oʻz xizmatlar toʻplamingizni yigʻing →", "Build your own set on the API page →")}</Link>
        </p>
      </Section>
      <LeadSection
        type="business"
        title={L("Заявка или тестовый ключ", "Ariza yoki test kaliti", "Request or test key")}
        lead={L("Опишите задачу — подберём набор услуг. Или сразу возьмите тестовый ключ.", "Vazifani yozing — xizmatlar toʻplamini tanlaymiz. Yoki darhol test kalitini oling.", "Describe your task and we’ll pick the services, or grab a test key right away.")}
      />
    </>
  );
}

/* ── API ──────────────────────────────────────────────────────────────── */

const API_BASE = BASE_URL;

type LFn = (ru: string, uz: string, en: string) => string;

function apiServiceName(code: ApiServiceCode, L: LFn) {
  const map: Record<ApiServiceCode, string> = {
    ai: L("ИИ-детектор", "SI detektori", "AI detector"),
    bypass: L("Попытки обхода", "Chetlab oʻtish", "Bypass flags"),
    plagiarism: L("Антиплагиат", "Antiplagiat", "Plagiarism check"),
    pdf: L("PDF-отчёт", "PDF hisobot", "PDF report"),
  };
  return map[code];
}

function apiServiceDesc(code: ApiServiceCode, L: LFn) {
  const map: Record<ApiServiceCode, string> = {
    ai: L("Доля ИИ во всём тексте и по разделам", "Butun matn va boʻlimlardagi SI ulushi", "Share of AI in the text and in each section"),
    bypass: L("Подмена букв, скрытый текст, машинный перевод", "Harf almashtirish, yashirin matn, mashina tarjimasi", "Swapped letters, hidden text, machine translation"),
    plagiarism: L("Совпадения с нашей базой текстов и веб-страниц", "Matnlar va veb-sahifalar bazamiz bilan mosliklar", "Matches with our database of texts and web pages"),
    pdf: L("Готовый файл с QR-кодом подлинности", "Haqiqiylik QR-kodi bilan tayyor fayl", "A ready file with a QR authenticity code"),
  };
  return map[code];
}

function apiBundleName(code: ApiBundleCode, L: LFn) {
  const map: Record<ApiBundleCode, string> = {
    essay: L("Эссе", "Esse", "Essay"),
    antiplagiat: L("Антиплагиат", "Antiplagiat", "Anti-plagiarism"),
    full: L("Полный отчёт", "Toʻliq hisobot", "Full report"),
  };
  return map[code];
}

/** Шаг калькулятора: номер, вопрос и варианты */
function CalcStep({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-3 flex items-center gap-2.5 text-base font-semibold">
        <span className="w-6 h-6 rounded-full bg-gray-200 text-xs font-medium flex items-center justify-center tabular">{n}</span>
        {title}
      </h3>
      {children}
    </section>
  );
}

export function ApiView() {
  const { L, locale, num } = useT();
  const sum = L("сум", "soʻm", "UZS");

  const [picked, setPicked] = useState<ApiServiceCode[]>(["ai", "bypass"]);
  const [volume, setVolume] = useState<(typeof API_VOLUME_OPTIONS)[number]>(1000);

  const active = matchBundle(picked);
  const perCheck = priceForServices(picked);
  const monthly = perCheck * volume;
  const needsAsync = picked.includes("plagiarism");
  const param = active
    ? `bundle=${active.code}`
    : `services=${picked.length ? picked.join(",") : "ai"}`;
  const curl = needsAsync
    ? `curl -X POST ${API_BASE}/api/v1/checks \\\n  -H "X-API-Key: mk_…" \\\n  -F "file=@work.docx" \\\n  -F "${param}" \\\n  -F "webhook_url=https://example.uz/hook"`
    : `curl -X POST ${API_BASE}/api/v1/checks \\\n  -H "X-API-Key: mk_…" \\\n  -F "text_content=…" \\\n  -F "${param}"`;

  function applyBundle(code: ApiBundleCode) {
    const b = API_BUNDLES.find((x) => x.code === code);
    if (b) setPicked([...b.services]);
  }

  function toggle(code: ApiServiceCode) {
    setPicked((prev) => {
      const on = prev.includes(code);
      const next = on ? prev.filter((c) => c !== code) : [...prev, code];
      return next;
    });
  }

  // Комбо «Антиплагиат» в калькуляторе не показываем: его можно собрать из услуг
  const presets = API_BUNDLES.filter((b) => b.code !== "antiplagiat");
  const tile = (on: boolean) => `h-full w-full rounded-[12px] p-4 text-left transition-colors ${on ? "bg-blue-100" : "bg-gray-100 hover:bg-gray-200"}`;

  return (
    <>
      <Section id="pricing" className="!pt-12">
        <SectionHead
          title={L("Рассчитайте стоимость API", "API narxini hisoblang", "Estimate your API cost")}
          lead={L(
            "Выберите, что проверять и сколько запросов отправите. Платите только за них.",
            "Nimani tekshirish va nechta soʻrov yuborishni tanlang. Faqat ular uchun toʻlaysiz.",
            "Choose what to check and how many requests you’ll send. You only pay for those.",
          )}
        />

        <div className="grid lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-3">
          <div className="bg-surface rounded-[20px] p-5 md:p-6 space-y-8">
            <CalcStep n={1} title={L("Возьмите готовый набор", "Tayyor toʻplamni oling", "Pick a ready-made set")}>
              <div className="grid sm:grid-cols-2 gap-2">
                {presets.map((b) => {
                  const on = active?.code === b.code;
                  return (
                    <button key={b.code} type="button" aria-pressed={on} onClick={() => applyBundle(b.code)} className={`${tile(on)} flex flex-col`}>
                      <span className="w-full flex items-baseline justify-between gap-3">
                        <span className="text-sm font-semibold">{apiBundleName(b.code, L)}</span>
                        <span className="shrink-0 text-sm font-medium tabular">
                          {formatSum(b.price, locale)} {sum}
                        </span>
                      </span>
                      <span className="block mt-1 text-sm text-gray-600">{b.services.map((c) => apiServiceName(c, L)).join(" + ")}</span>
                    </button>
                  );
                })}
              </div>
            </CalcStep>

            <CalcStep n={2} title={L("Или соберите свой", "Yoki oʻzingiz yigʻing", "Or build your own")}>
              <ul className="grid sm:grid-cols-2 sm:auto-rows-fr gap-2">
                {API_SERVICES.map((s) => {
                  const on = picked.includes(s.code);
                  return (
                    <li key={s.code}>
                      <button type="button" role="checkbox" aria-checked={on} onClick={() => toggle(s.code)} className={`${tile(on)} flex items-start gap-3`}>
                        <span className={`mt-0.5 w-4 h-4 shrink-0 rounded-[5px] flex items-center justify-center ${on ? "bg-blue-600 text-white" : "bg-surface"}`}>
                          {on && (
                            <svg viewBox="0 0 12 12" width={10} height={10} fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                              <path d="M2.5 6.5 5 9l4.5-6" />
                            </svg>
                          )}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex items-baseline justify-between gap-3">
                            <span className="text-sm font-semibold">{apiServiceName(s.code, L)}</span>
                            <span className="shrink-0 text-sm font-medium tabular">
                              {formatSum(s.price, locale)} {sum}
                            </span>
                          </span>
                          <span className="block mt-1 text-sm text-gray-600">{apiServiceDesc(s.code, L)}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </CalcStep>

            <CalcStep n={3} title={L("Сколько запросов в месяц", "Oyiga nechta soʻrov", "Requests per month")}>
              <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                {API_VOLUME_OPTIONS.map((v) => (
                  <button
                    key={v}
                    type="button"
                    aria-pressed={volume === v}
                    onClick={() => setVolume(v)}
                    className={`h-11 rounded-[12px] text-sm font-medium tabular transition-colors ${volume === v ? "bg-blue-100" : "bg-gray-100 hover:bg-gray-200"}`}
                  >
                    {num(v)}
                  </button>
                ))}
              </div>
            </CalcStep>
          </div>

          <aside className="flex flex-col gap-3 min-w-0">
            <div className="bg-surface rounded-[20px] p-5 md:p-6" aria-live="polite">
              <h3 className="text-base font-semibold">{L("Примерно в месяц", "Oyiga taxminan", "Estimated per month")}</h3>
              <p className="mt-3 flex flex-wrap items-baseline gap-x-2">
                <span className="font-pixel text-[40px] leading-none tabular">{formatSum(monthly, locale)}</span>
                <span className="text-sm text-gray-600">{sum}</span>
              </p>
              <dl className="mt-5 space-y-2 text-sm">
                {[
                  [L("Набор", "Toʻplam", "Set"), active ? apiBundleName(active.code, L) : L("Свой", "Oʻzingizniki", "Custom")],
                  [L("Один запрос", "Bitta soʻrov", "One request"), `${formatSum(perCheck, locale)} ${sum}`],
                  [L("Запросов в месяц", "Oyiga soʻrovlar", "Requests per month"), num(volume)],
                ].map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-4">
                    <dt className="text-gray-600">{k}</dt>
                    <dd className="font-medium tabular text-right">{v}</dd>
                  </div>
                ))}
              </dl>
              {picked.length === 0 && (
                <p className="mt-4 text-sm text-amber-700">
                  {L("Выберите хотя бы одну услугу", "Kamida bitta xizmatni tanlang", "Pick at least one service")}
                </p>
              )}
              <Link href="/login?next=%2Fdeveloper" className="btn btn-primary w-full h-11 mt-5">
                {L("Получить API-ключ", "API kalitini olish", "Get an API key")}
              </Link>
            </div>

            <div className="flex-1 flex flex-col bg-[#17181b] text-gray-100 rounded-[20px] p-5 md:p-6 min-w-0">
              <h3 className="text-base font-semibold">{L("Пример запроса", "Soʻrov namunasi", "Sample request")}</h3>
              <p className="mt-1 text-sm text-gray-300">
                {needsAsync
                  ? L("Результат придёт на ваш сервер через вебхук", "Natija vebxuk orqali serveringizga keladi", "The result is sent to your server by webhook")
                  : L("Результат придёт сразу в ответе", "Natija darhol javobda keladi", "The result comes back in the response")}
              </p>
              <pre className="mt-4 flex-1 text-[12px] leading-5 font-mono whitespace-pre-wrap break-words">{curl}</pre>
              <a href={`${API_BASE}/docs`} target="_blank" rel="noreferrer" className="mt-4 self-start text-sm font-medium text-gray-300 hover:text-white">
                {L("Документация API →", "API hujjatlari →", "API documentation →")}
              </a>
            </div>
          </aside>
        </div>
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
        "Узбекская латиница, разные апострофы в «oʻ» и «gʻ», русские вставки — всё приводим к одному виду перед сравнением.",
        "Oʻzbek lotin yozuvi, «oʻ» va «gʻ» dagi turli apostroflar, ruscha qoʻshimchalar — solishtirishdan oldin hammasini bir koʻrinishga keltiramiz.",
        "Uzbek Latin script, the different apostrophes in “oʻ” and “gʻ”, Russian inserts: we normalise it all before comparing.",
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
                  "Markly — сервис проверки письменных работ для Узбекистана. Мы делаем антиплагиат и детектор ИИ, которые по-настоящему понимают узбекский язык (латиница) и русский.",
                  "Markly — Oʻzbekiston uchun yozma ishlarni tekshirish xizmati. Biz oʻzbek (lotin) va rus tillarini chinakam tushunadigan antiplagiat va SI detektorini yaratamiz.",
                  "Markly checks written work for Uzbekistan. We build a plagiarism checker and an AI detector that genuinely understand Uzbek (Latin script) and Russian.",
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
            <div className="bg-[#17181b] text-white rounded-[15px] p-6 md:p-8 flex flex-col justify-between gap-8">
              <p className="text-sm text-gray-400">{L("Языки проверки", "Tekshiruv tillari", "Languages we check")}</p>
              <ul className="font-pixel text-[26px] md:text-[30px] leading-[1.25]">
                <li>Oʻzbek</li>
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
    ["Telegram", `@${CONTACTS.telegram}`, contactLinks.telegram],
    ["Instagram", `@${CONTACTS.instagram}`, contactLinks.instagram],
    [L("Телефон", "Telefon", "Phone"), CONTACTS.phone, contactLinks.phone],
    ["Email", CONTACTS.email, contactLinks.email],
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
      : L("Публичная оферта", "Ommaviy oferta", "Public offer");
  const lawyer = L(
    "Черновик. На проверку юристу. Текст не является окончательным и может измениться.",
    "Qoralama. Yurist tekshiruvi uchun. Matn yakuniy emas va oʻzgarishi mumkin.",
    "Draft. For lawyer review. This text is not final and may change.",
  );
  return (
    <>
      <PageHero title={title} lead={lawyer} />
      <Section className="!pt-8">
        <p className="max-w-3xl mx-auto mb-6 px-4 py-3 rounded-[12px] bg-amber-50 text-sm text-amber-950">
          {lawyer}
        </p>
        <Prose>
          {kind === "privacy" ? (
            <>
              <h2>{L("1. Кто обрабатывает данные", "1. Maʼlumotlarni kim qayta ishlaydi", "1. Who processes the data")}</h2>
              <p>{L("Сервис Markly проверяет тексты на заимствования и признаки генерации ИИ. Оператор сервиса будет указан после регистрации юридического лица в Узбекистане.", "Markly xizmati matnlarni koʻchirma va SI belgilari boʻyicha tekshiradi. Operator Oʻzbekistonda yuridik shaxs roʻyxatdan oʻtgach koʻrsatiladi.", "Markly checks texts for copied passages and signs of AI generation. The operator will be named after a legal entity is registered in Uzbekistan.")}</p>
              <h2>{L("2. Какие данные собираем", "2. Qanday maʼlumot yigʻamiz", "2. What we collect")}</h2>
              <p>{L("При входе: номер телефона, данные аккаунта Telegram или Google, имя. При проверке: загруженный файл или текст, язык, результат. Технические данные: дата, устройство, журналы ошибок.", "Kirishda: telefon raqami, Telegram yoki Google akkaunti, ism. Tekshiruvda: yuklangan fayl yoki matn, til, natija. Texnik maʼlumot: sana, qurilma, xato jurnallari.", "On sign-in: phone number, Telegram or Google account data, name. On a check: the uploaded file or text, language and result. Technical data: date, device and error logs.")}</p>
              <h2>{L("3. Зачем", "3. Nima uchun", "3. Why")}</h2>
              <p>{L("Чтобы создать аккаунт, выполнить проверку, показать отчёт, вести баланс проверок и отвечать на обращения. Бесплатный ИИ-детектор на главной доступен без входа.", "Akkaunt yaratish, tekshiruv oʻtkazish, hisobot koʻrsatish, tekshiruv balansini yuritish va murojaatlarga javob berish uchun. Bosh sahifadagi bepul SI detektori kirishsiz ishlaydi.", "To create an account, run a check, show a report, keep a check balance and answer requests. The free AI detector on the homepage works without signing in.")}</p>
              <h2>{L("4. Хранение работ", "4. Ishlarni saqlash", "4. How papers are stored")}</h2>
              <p>{L("Тексты, проверенные бесплатно без входа, не сохраняются: мы храним только служебные данные (дата, язык, процент).", "Kirishsiz bepul tekshirilgan matnlar saqlanmaydi: faqat xizmat maʼlumotlari (sana, til, foiz) saqlanadi.", "Texts checked for free without signing in aren’t stored. We keep only service data: the date, language and percentage.")}</p>
              <p>{L("Работы, проверенные пользователями для себя, не добавляются в базу сравнения.", "Foydalanuvchilar oʻzi uchun tekshirgan ishlar solishtirish bazasiga qoʻshilmaydi.", "Papers users check for themselves aren’t added to the comparison database.")}</p>
              <p>{L("Работы, загруженные преподавателем или вузом, попадают в базу только при включённом согласии.", "Oʻqituvchi yoki OTM yuklagan ishlar faqat rozilik yoqilgan boʻlsa bazaga tushadi.", "Papers uploaded by a teacher or institution go into the database only when consent is turned on.")}</p>
              <h2>{L("5. Передача третьим лицам", "5. Uchinchi shaxslarga berish", "5. Sharing with third parties")}</h2>
              <p>{L("SMS-коды планируется отправлять через Eskiz. Онлайн-оплату подключим после регистрации ООО. До этого реальные SMS и списания не выполняются. Мы не продаём персональные данные.", "SMS kodlar Eskiz orqali yuborilishi rejalashtirilgan. Onlayn toʻlov MChJ roʻyxatdan oʻtgach ulanadi. Ungacha haqiqiy SMS va yechimlar boʻlmaydi. Shaxsiy maʼlumotlarni sotmaymiz.", "SMS codes are planned via Eskiz. Online payment will be connected after the company is registered. Until then no real SMS or charges are made. We do not sell personal data.")}</p>
              <h2>{L("6. Права пользователя", "6. Foydalanuvchi huquqlari", "6. User rights")}</h2>
              <p>{L("Можно запросить доступ, исправление или удаление данных аккаунта через контакты на сайте. Срок хранения отчётов и платежей будет уточнён юристом.", "Saytdagi kontaktlar orqali akkaunt maʼlumotlariga kirish, tuzatish yoki oʻchirishni soʻrash mumkin. Hisobot va toʻlovlarni saqlash muddatini yurist aniqlaydi.", "You can ask to access, correct or delete account data via the contacts on the site. How long reports and payments are kept will be set after lawyer review.")}</p>
            </>
          ) : (
            <>
              <h2>{L("1. Предмет", "1. Predmet", "1. Subject")}</h2>
              <p>{L("Настоящий документ — черновик публичной оферты сервиса Markly: проверка работ на плагиат и признаки ИИ. Акцепт — регистрация или оплата пакета после подключения оплаты.", "Ushbu hujjat — Markly xizmatining ommaviy oferta qoralamasi: ishlarni plagiat va SI belgilari boʻyicha tekshirish. Aksept — roʻyxatdan oʻtish yoki toʻlov ulangach paketni toʻlash.", "This document is a draft public offer for Markly: checking papers for plagiarism and signs of AI. Acceptance is registration, or paying for a package once payment is connected.")}</p>
              <h2>{L("2. Что входит в услугу", "2. Xizmatga nima kiradi", "2. What the service includes")}</h2>
              <p>{L("Бесплатно на главной: процент ИИ для короткого текста, без входа. В кабинете: загрузка работы, отчёт, история и баланс проверок. Результат носит вероятностный характер и не является доказательством нарушения.", "Bosh sahifada bepul: qisqa matn uchun SI foizi, kirishsiz. Kabinetda: ish yuklash, hisobot, tarix va tekshiruv balansi. Natija ehtimoliy va qoidabuzarlik isboti emas.", "Free on the homepage: an AI percentage for a short text, without signing in. In the cabinet: upload, report, history and check balance. The result is probabilistic and is not proof of a violation.")}</p>
              <h2>{L("3. Лимиты и цены", "3. Limitlar va narxlar", "3. Limits and prices")}</h2>
              <p>{L("Преподаватель после подтверждения статуса получает 10 полных проверок в неделю. Платные пакеты: 1 проверка — 20 000 сум, 3 — 50 000 сум, 10 — 140 000 сум. Купленные проверки действуют 12 месяцев с даты оплаты.", "Maqomi tasdiqlangan oʻqituvchi haftasiga 10 ta toʻliq tekshiruv oladi. Pullik paketlar: 1 ta — 20 000 soʻm, 3 ta — 50 000 soʻm, 10 ta — 140 000 soʻm. Sotib olingan tekshiruvlar toʻlov sanasidan 12 oy amal qiladi.", "A verified teacher gets 10 full checks a week. Paid packages: 1 check for 20,000 UZS, 3 for 50,000 UZS, 10 for 140,000 UZS. Purchased checks are valid for 12 months from payment.")}</p>
              <h2>{L("4. Оплата", "4. Toʻlov", "4. Payment")}</h2>
              <p>{L("Онлайн-оплату подключим после регистрации ООО. До этого страница покупки показывает пакеты и тестовую кассу без списания денег.", "Onlayn toʻlov MChJ roʻyxatdan oʻtgach ulanadi. Ungacha xarid sahifasi paketlarni va pulsiz test kassasini koʻrsatadi.", "Online payment will be connected after the company is registered. Until then the purchase page shows packages and a test checkout that does not charge money.")}</p>
              <h2>{L("5. Вход", "5. Kirish", "5. Sign-in")}</h2>
              <p>{L("Основной вход — Telegram. Также Google и SMS-код. Отправка SMS через Eskiz пока не подключена: локально код показывается без реальной отправки.", "Asosiy kirish — Telegram. Google va SMS kodi ham bor. Eskiz orqali SMS hozircha ulanmagan: mahalliy rejimda kod haqiqiy yuborishsiz koʻrsatiladi.", "Telegram is the main sign-in. Google and an SMS code are also available. Eskiz SMS is not connected yet: locally the code is shown without a real send.")}</p>
              <h2>{L("6. Ответственность", "6. Javobgarlik", "6. Liability")}</h2>
              <p>{L("Пользователь сам решает, как использовать отчёт. Сервис не заменяет решение преподавателя или комиссии. Ограничения ответственности и порядок возврата будут уточнены юристом.", "Hisobotdan qanday foydalanishni foydalanuvchi oʻzi hal qiladi. Xizmat oʻqituvchi yoki komissiya qarorini almashtirmaydi. Javobgarlik cheklovi va qaytarish tartibini yurist aniqlaydi.", "The user decides how to use the report. The service does not replace a teacher’s or committee’s decision. Liability limits and refunds will be set after lawyer review.")}</p>
            </>
          )}
        </Prose>
      </Section>
    </>
  );
}
