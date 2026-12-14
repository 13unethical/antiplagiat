"use client";

import { useState } from "react";
import Link from "next/link";
import { useT } from "@/lib/i18n";
import { POSTS } from "@/lib/blog";
import { Icon } from "../(app)/ui";
import { BlogCard, Card, Section, SectionHead } from "./site";

export function ReportSample() {
  const { L } = useT();
  const sources = [
    ["ziyonet.uz", 9.4, "bg-[#fde68a]"],
    [L("Научная статья, 2021", "Ilmiy maqola, 2021", "Journal article, 2021"), 5.1, "bg-[#bfdbfe]"],
    [L("Перевод с русского", "Rus tilidan tarjima", "Translated from Russian"), 3.6, "bg-[#ddd6fe]"],
  ] as const;
  const sections = [
    [L("Введение", "Kirish", "Introduction"), 12],
    [L("Глава 1", "1-bob", "Chapter 1"), 8],
    [L("Глава 2", "2-bob", "Chapter 2"), 46],
    [L("Заключение", "Xulosa", "Conclusion"), 61],
  ] as const;
  const langs = [
    ["Oʻzbek (lotin)", L("основной язык, ИИ и антиплагиат", "asosiy til, SI va antiplagiat", "primary language, AI and plagiarism")],
    ["Ўзбек (кирилл)", L("ИИ и антиплагиат", "SI va antiplagiat", "AI and plagiarism")],
    ["Русский", L("ИИ и антиплагиат", "SI va antiplagiat", "AI and plagiarism")],
    ["English", L("ИИ и антиплагиат, отдельная модель", "SI va antiplagiat, alohida model", "AI and plagiarism, separate model")],
  ];
  const accuracy = [
    L(
      "Порог ИИ-детектора откалиброван на отложенной выборке узбекских и русских работ так, чтобы ложных обвинений было как можно меньше.",
      "SI detektori chegarasi oʻzbek va rus ishlarining alohida toʻplamida yolgʻon ayblovlar iloji boricha kam boʻladigan qilib sozlangan.",
      "The detector threshold is calibrated on a held-out set of Uzbek and Russian papers to keep false accusations as rare as possible.",
    ),
    L(
      "Мы не обещаем 100%: любой детектор ошибается. Отчёт — повод для разговора, а не приговор.",
      "Biz 100% vaʼda qilmaymiz: har qanday detektor xato qiladi. Hisobot — hukm emas, suhbat uchun sabab.",
      "We don’t promise 100%: every detector makes mistakes. A report is a reason to talk, not a verdict.",
    ),
    L(
      "Антиплагиат показывает конкретные источники и фрагменты — каждое совпадение можно проверить глазами.",
      "Antiplagiat aniq manbalar va boʻlaklarni koʻrsatadi — har bir moslikni oʻz koʻzingiz bilan tekshirish mumkin.",
      "The plagiarism check shows exact sources and passages, so you can verify every match yourself.",
    ),
    L(
      "Работы, которые вы проверяете сами, никогда не попадают в базу сравнения.",
      "Oʻzingiz tekshirgan ishlar hech qachon solishtirish bazasiga tushmaydi.",
      "Papers you check for yourself are never added to the comparison database.",
    ),
  ];
  const cardTitle = "text-xl md:text-[22px] leading-tight font-medium tracking-[-0.03em]";
  return (
    <Section id="report">
      <SectionHead
        title={L("Что внутри полного отчёта", "Toʻliq hisobotda nima bor", "What’s in the full report")}
        lead={L(
          "Один отчёт — две проверки: откуда взят текст и где он похож на сгенерированный.",
          "Bitta hisobot — ikki tekshiruv: matn qayerdan olingan va qayerda generatsiyaga oʻxshaydi.",
          "One report, two checks: where the text came from and where it looks generated.",
        )}
      />
      <div className="grid lg:grid-cols-3 gap-3">
        <Card className="lg:col-span-3 p-2">
          <div className="grid lg:grid-cols-[1fr_1.15fr] gap-2">
            <div className="p-4 md:p-6 space-y-6">
              <div>
                <h3 className={cardTitle}>{L("Пример отчёта", "Hisobot namunasi", "Sample report")}</h3>
                <p className="mt-1 text-xs text-gray-500">kurs_ishi_iqtisodiyot.docx · 6 120 {L("слов", "soʻz", "words")} · oʻzbek (lotin)</p>
              </div>
              <dl className="grid grid-cols-2 gap-2">
                <div className="bg-gray-100 rounded-[12px] p-4">
                  <dt className="text-xs text-gray-500">{L("Совпадения", "Mosliklar", "Matches")}</dt>
                  <dd className="mt-1 text-[28px] font-semibold tracking-tight text-amber-700 tabular">18%</dd>
                </div>
                <div className="bg-gray-100 rounded-[12px] p-4">
                  <dt className="text-xs text-gray-500">{L("Признаки ИИ", "SI belgilari", "AI signals")}</dt>
                  <dd className="mt-1 text-[28px] font-semibold tracking-tight text-amber-700 tabular">34%</dd>
                </div>
              </dl>
              <div>
                <p className="font-pixel text-xs text-gray-500 mb-2">{L("Источники", "Manbalar", "Sources")}</p>
                <ul className="space-y-2">
                  {sources.map(([name, v, c]) => (
                    <li key={name} className="flex items-center gap-3 text-sm">
                      <span className={`w-3 h-3 rounded ${c}`} />
                      <span className="flex-1 truncate">{name}</span>
                      <span className="tabular text-gray-600">{v}%</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="font-pixel text-xs text-gray-500 mb-2">{L("ИИ по разделам", "Boʻlimlar boʻyicha SI", "AI by section")}</p>
                <ul className="space-y-2">
                  {sections.map(([name, v]) => (
                    <li key={name} className="grid grid-cols-[96px_1fr_40px] items-center gap-3 text-sm">
                      <span>{name}</span>
                      <span className="h-2 rounded-full bg-gray-200 overflow-hidden">
                        <span className="block h-full bg-blue-500" style={{ width: `${v}%` }} />
                      </span>
                      <span className="text-right tabular text-gray-600">{v}%</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <div className="bg-gray-50 rounded-[14px] p-5 md:p-8 flex flex-col justify-center">
              <div className="bg-surface rounded-[12px] shadow-[0_8px_32px_rgba(24,24,27,0.06)] p-5 md:p-6 text-[15px] leading-7 text-gray-800 space-y-3">
                <p>
                  Kichik va oʻrta biznes —{" "}
                  <mark className="bg-[#fde68a] rounded px-0.5">mamlakat iqtisodiyotining asosiy harakatlantiruvchi kuchi hisoblanadi</mark>.
                  Ularning barqaror rivojlanishi uchun faqat moliyaviy resurslar emas, balki aniq hisobot ham zarur.
                </p>
                <p>
                  <mark className="bg-[#ddd6fe] rounded px-0.5">Xalqaro standartlarga oʻtish kadrlar tayyorlash, vaqt va resurslarni talab qiladi</mark>.
                  Ushbu tadqiqotda standartni amalda joriy etishga toʻsqinlik qiluvchi institutsional omillar koʻrib chiqiladi.
                </p>
                <p>
                  <mark className="bg-[#bfdbfe] rounded px-0.5">Standart kichik kompaniyalar uchun hisobni soddalashtiradi</mark> va hisobot tayyorlash xarajatlarini kamaytiradi.
                </p>
              </div>
              <p className="text-xs text-gray-500 mt-4">
                {L(
                  "Подсветка совпадений по источникам. Флаги обхода (подмена букв, скрытый текст) — отдельным блоком.",
                  "Mosliklar manbalar boʻyicha belgilanadi. Chetlab oʻtish belgilari (harf almashtirish, yashirin matn) — alohida blokda.",
                  "Matches are highlighted by source. Bypass flags (swapped letters, hidden text) appear in a separate block.",
                )}
              </p>
            </div>
          </div>
        </Card>

        <div className="theme-light lg:row-span-2 bg-[#17181b] text-white rounded-[20px] p-6 md:p-8 flex flex-col">
          <h3 className={cardTitle}>{L("Точность — честно", "Aniqlik — ochiq", "Accuracy, honestly")}</h3>
          <ul className="mt-5 space-y-4 text-sm leading-6 text-gray-300 flex-1">
            {accuracy.map((t) => (
              <li key={t} className="flex gap-3">
                <Icon name="check" className="text-gray-500 mt-1 shrink-0" />
                {t}
              </li>
            ))}
          </ul>
          <Link href="/blog/kak-rabotaet-detektor-ii" className="btn bg-surface text-gray-900 hover:bg-gray-200 self-start mt-6">
            {L("Как работает детектор", "Detektor qanday ishlaydi", "How the detector works")}
          </Link>
        </div>

        <Card className="lg:col-span-2 p-2">
          <div className="grid md:grid-cols-[1fr_1.1fr] gap-2 h-full">
            <div className="p-4 md:p-6">
              <h3 className={cardTitle}>{L("Языки", "Tillar", "Languages")}</h3>
              <p className="mt-2 text-sm leading-6 text-gray-600">
                {L(
                  "Язык определяется автоматически — выбирать ничего не нужно. Смешанные тексты тоже проверяются.",
                  "Til avtomatik aniqlanadi — hech narsani tanlash shart emas. Aralash matnlar ham tekshiriladi.",
                  "We detect the language automatically, so there’s nothing to choose. Mixed texts are checked too.",
                )}
              </p>
            </div>
            <ul className="bg-gray-50 rounded-[14px] p-3 md:p-4 space-y-1.5">
              {langs.map(([name, note], i) => (
                <li
                  key={name}
                  className={`flex items-center justify-between gap-4 px-4 py-3 rounded-[10px] text-sm ${i === 0 ? "bg-gray-900 text-canvas" : "bg-surface"}`}
                >
                  <span className="font-medium whitespace-nowrap">{name}</span>
                  <span className={`text-right text-xs ${i === 0 ? "text-gray-300" : "text-gray-500"}`}>{note}</span>
                </li>
              ))}
            </ul>
          </div>
        </Card>

        <Card className="p-2 flex flex-col">
          <div className="bg-gray-50 rounded-[14px] p-5 space-y-2.5">
            <div className="flex items-baseline justify-between text-sm">
              <span className="font-medium">{L("Вуз", "OTM", "University")}</span>
              <span className="text-xs text-gray-500">{L("преподавателей — без лимита", "oʻqituvchilar — limitsiz", "unlimited teachers")}</span>
            </div>
            <div className="grid grid-cols-10 gap-1.5">
              {Array.from({ length: 10 }, (_, i) => <span key={i} className="h-5 rounded-[6px] bg-gray-900" />)}
            </div>
            <div className="flex items-baseline justify-between text-sm pt-1">
              <span className="font-medium">{L("Школа", "Maktab", "School")}</span>
              <span className="text-xs text-gray-500">{L("до 10 учителей", "10 tagacha oʻqituvchi", "up to 10 teachers")}</span>
            </div>
            <div className="grid grid-cols-10 gap-1.5">
              {Array.from({ length: 10 }, (_, i) => <span key={i} className={`h-5 rounded-[6px] ${i < 7 ? "bg-gray-900" : "bg-surface"}`} />)}
            </div>
          </div>
          <div className="p-4 md:p-6 flex flex-col flex-1">
            <h3 className={cardTitle}>{L("Для вузов и школ", "OTM va maktablar uchun", "For universities and schools")}</h3>
            <p className="mt-2 text-sm leading-6 text-gray-600 flex-1">
              {L(
                "Кабинет администратора, собственный репозиторий работ, настройки проверок и отчёты с QR-подлинностью. Вуз — без лимита преподавателей, школа — до 10 учителей.",
                "Administrator kabineti, oʻz ishlar repozitoriysi, tekshiruv sozlamalari va QR-haqiqiylikka ega hisobotlar. OTM — oʻqituvchilar limitisiz, maktab — 10 tagacha oʻqituvchi.",
                "An admin dashboard, your own paper repository, check settings and reports with QR authenticity. Universities have unlimited teachers; schools get up to 10.",
              )}
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              <Link href="/universities" className="btn btn-secondary">{L("Для вузов", "OTMlar uchun", "Universities")}</Link>
              <Link href="/schools" className="btn btn-secondary">{L("Для школ", "Maktablar uchun", "Schools")}</Link>
            </div>
          </div>
        </Card>

        <Card className="p-2 flex flex-col">
          <div className="bg-gray-50 rounded-[14px] p-5 font-mono text-[13px] leading-6 text-gray-600 overflow-hidden">
            <div className="whitespace-nowrap"><span className="text-blue-600">POST</span> /api/v1/checks</div>
            <div className="whitespace-nowrap text-gray-400">→ 200</div>
            <div className="whitespace-nowrap">{"{ "}<span className="text-gray-900">&quot;matches&quot;</span>: 18, <span className="text-gray-900">&quot;ai&quot;</span>: 34 {"}"}</div>
          </div>
          <div className="p-4 md:p-6 flex flex-col flex-1">
            <h3 className={cardTitle}>{L("API для бизнеса", "Biznes uchun API", "API for business")}</h3>
            <p className="mt-2 text-sm leading-6 text-gray-600 flex-1">
              {L(
                "Встройте проверку в LMS, электронную библиотеку или сервис для студентов. REST API, вебхуки, оплата за проверку, 100 тестовых проверок бесплатно.",
                "Tekshiruvni LMS, elektron kutubxona yoki talabalar servisiga joylang. REST API, vebxuklar, har bir tekshiruv uchun toʻlov, 100 ta test tekshiruvi bepul.",
                "Build checks into your LMS, digital library or student service. REST API, webhooks, pay per check, 100 test checks free.",
              )}
            </p>
            <Link href="/api" className="btn btn-secondary self-start mt-6">
              {L("Документация API", "API hujjatlari", "API docs")}
            </Link>
          </div>
        </Card>
      </div>
    </Section>
  );
}

export function Faq() {
  const { L } = useT();
  const items = [
    [
      L("Бесплатная проверка правда бесплатная?", "Bepul tekshiruv rostdan bepulmi?", "Is the free check really free?"),
      L(
        "Да: без регистрации вы получаете общий процент ИИ для текста до 1000 слов, 3 раза в день. Полный отчёт с антиплагиатом — платный.",
        "Ha: roʻyxatdan oʻtmasdan 1000 tagacha soʻzli matn uchun umumiy SI foizini kuniga 3 marta olasiz. Antiplagiatli toʻliq hisobot — pullik.",
        "Yes. Without signing up you get the overall AI percentage for up to 1000 words, 3 times a day. The full report with the plagiarism check is paid.",
      ),
    ],
    [
      L("Попадёт ли моя работа в базу?", "Ishim bazaga tushadimi?", "Will my paper end up in the database?"),
      L(
        "Нет. Работы, которые вы проверяете сами — бесплатно или за деньги, — никогда не добавляются в базу сравнения. В базу попадают только работы, загруженные преподавателем или вузом с согласия.",
        "Yoʻq. Oʻzingiz tekshirgan ishlar — bepul yoki pullik — hech qachon solishtirish bazasiga qoʻshilmaydi. Bazaga faqat oʻqituvchi yoki OTM rozilik bilan yuklagan ishlar tushadi.",
        "No. Papers you check yourself, free or paid, are never added to the comparison database. Only papers uploaded by a teacher or institution with consent go there.",
      ),
    ],
    [
      L("Какие форматы поддерживаются?", "Qaysi formatlar qoʻllab-quvvatlanadi?", "Which file formats work?"),
      L(
        "DOCX, PDF (включая сканы) и TXT, либо просто вставьте текст.",
        "DOCX, PDF (skanlar ham) va TXT yoki shunchaki matnni joylashtiring.",
        "DOCX, PDF (including scans) and TXT, or just paste the text.",
      ),
    ],
    [
      L("Сколько стоит проверка?", "Tekshiruv qancha turadi?", "How much does a check cost?"),
      L(
        "Одна проверка — 20 000 сум, пакеты дешевле. Работа до 25 000 слов — одна проверка, больше — две. Проверки действуют 12 месяцев.",
        "Bitta tekshiruv — 20 000 soʻm, paketlar arzonroq. 25 000 soʻzgacha ish — bitta tekshiruv, undan koʻp — ikkita. Tekshiruvlar 12 oy amal qiladi.",
        "One check is 20,000 UZS, and packages cost less per check. A paper up to 25,000 words uses one check; anything longer uses two. Checks are valid for 12 months.",
      ),
    ],
    [
      L("Как получить бесплатные проверки преподавателю?", "Oʻqituvchi bepul tekshiruvlarni qanday oladi?", "How do teachers get free checks?"),
      L(
        "Зарегистрируйтесь как преподаватель и подтвердите статус: через почту вуза — сразу, через фото удостоверения — после ручной проверки, или по приглашению коллеги.",
        "Oʻqituvchi sifatida roʻyxatdan oʻting va maqomingizni tasdiqlang: OTM pochtasi orqali — darhol, guvohnoma surati orqali — qoʻlda tekshirilgandan keyin yoki hamkasb taklifi bilan.",
        "Sign up as a teacher and verify your status: instantly with a university email, after a manual review with a photo of your ID, or through a colleague’s invitation.",
      ),
    ],
  ];
  const groups: [string, number[]][] = [
    [L("Проверка", "Tekshiruv", "Checking"), [0, 2]],
    [L("Данные", "Maʼlumotlar", "Your data"), [1]],
    [L("Оплата", "Toʻlov", "Payment"), [3, 4]],
  ];
  const [open, setOpen] = useState<number | null>(0);
  let n = 0;
  return (
    <Section id="faq">
      <SectionHead
        title={L("Частые вопросы", "Koʻp beriladigan savollar", "Frequently asked questions")}
        lead={L("Коротко о проверке, ваших данных и оплате.", "Tekshiruv, maʼlumotlaringiz va toʻlov haqida qisqacha.", "The short version on checks, your data and payment.")}
      />
      <div className="max-w-3xl mx-auto space-y-6">
        {groups.map(([title, idx]) => (
          <div key={title}>
            <p className="font-pixel text-xs text-gray-500 mb-2 px-1">{title}</p>
            <div className="space-y-2">
              {idx.map((i) => {
                const [q, a] = items[i];
                const num = String(++n).padStart(2, "0");
                const isOpen = open === i;
                return (
                  <div key={q} className="bg-surface rounded-[20px]">
                    <button
                      type="button"
                      onClick={() => setOpen(isOpen ? null : i)}
                      aria-expanded={isOpen}
                      className="w-full flex items-center gap-4 px-5 md:px-6 py-4 md:py-5 text-left"
                    >
                      <span className="font-pixel text-sm text-gray-400 tabular w-6 shrink-0">{num}</span>
                      <span className={`flex-1 text-base ${isOpen ? "text-gray-900 font-medium" : "text-gray-700"}`}>{q}</span>
                      <Icon name="plus" className={`!w-[18px] !h-[18px] shrink-0 transition-transform duration-200 ${isOpen ? "rotate-45 text-gray-900" : "text-gray-400"}`} />
                    </button>
                    <div className={`grid transition-[grid-template-rows] duration-300 ease-out ${isOpen ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
                      <div className="overflow-hidden">
                        <p className="pl-[60px] md:pl-[64px] pr-5 md:pr-12 pb-5 md:pb-6 -mt-1 text-sm leading-6 text-gray-600">{a}</p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </Section>
  );
}

export function BlogTeaser() {
  const { L } = useT();
  return (
    <Section className="!pt-0">
      <SectionHead
        title={L("Из блога", "Blogdan", "From the blog")}
        lead={L("Об академической честности, ИИ и проверке работ.", "Akademik halollik, SI va ishlarni tekshirish haqida.", "On academic integrity, AI and checking written work.")}
      />
      <div className="grid md:grid-cols-3 gap-3">
        {POSTS.map((p, i) => (
          <BlogCard key={p.slug} post={p} dark={i === 0} />
        ))}
      </div>
      <div className="mt-8 text-center">
        <Link href="/blog" className="btn btn-secondary h-10 px-5">
          {L("Все статьи", "Barcha maqolalar", "All posts")}
          <span aria-hidden>→</span>
        </Link>
      </div>
    </Section>
  );
}
