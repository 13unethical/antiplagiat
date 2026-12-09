"use client";

import { useState } from "react";
import Link from "next/link";
import { useT } from "@/lib/i18n";
import { POSTS } from "@/lib/blog";
import { Icon } from "../(app)/ui";
import { Card, Section, SectionHead } from "./site";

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
  return (
    <Section id="report">
      <SectionHead
        title={L("Что внутри глубокого отчёта", "Chuqur hisobotda nima bor", "What’s in the full report")}
        lead={L(
          "Один отчёт — две проверки: откуда взят текст и где он похож на сгенерированный.",
          "Bitta hisobot — ikki tekshiruv: matn qayerdan olingan va qayerda generatsiyaga oʻxshaydi.",
          "One report, two checks: where the text came from and where it looks generated.",
        )}
      />
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 px-5 md:px-6 h-auto py-3 border-b">
          <span className="text-sm font-medium">{L("Пример отчёта", "Hisobot namunasi", "Sample report")}</span>
          <span className="text-xs text-gray-500">kurs_ishi_iqtisodiyot.docx · 6 120 {L("слов", "soʻz", "words")} · oʻzbek (lotin)</span>
        </div>
        <div className="grid lg:grid-cols-[1fr_1.15fr]">
          <div className="p-5 md:p-6 border-b lg:border-b-0 lg:border-r space-y-6">
            <dl className="grid grid-cols-2 gap-px bg-gray-200 border rounded-xl overflow-hidden">
              <div className="bg-white p-4">
                <dt className="text-xs text-gray-500">{L("Совпадения", "Mosliklar", "Matches")}</dt>
                <dd className="mt-1 text-[28px] font-semibold tracking-tight text-amber-700 tabular">18%</dd>
              </div>
              <div className="bg-white p-4">
                <dt className="text-xs text-gray-500">{L("Признаки ИИ", "SI belgilari", "AI signals")}</dt>
                <dd className="mt-1 text-[28px] font-semibold tracking-tight text-amber-700 tabular">34%</dd>
              </div>
            </dl>
            <div>
              <p className="text-xs font-medium text-gray-500 mb-2">{L("Источники", "Manbalar", "Sources")}</p>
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
              <p className="text-xs font-medium text-gray-500 mb-2">{L("ИИ по разделам", "Boʻlimlar boʻyicha SI", "AI by section")}</p>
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
          <div className="p-5 md:p-6 text-[15px] leading-7 text-gray-800 space-y-3">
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
            <p className="text-xs text-gray-500 pt-2">
              {L(
                "Подсветка совпадений по источникам. Флаги обхода (подмена букв, скрытый текст) — отдельным блоком.",
                "Mosliklar manbalar boʻyicha belgilanadi. Chetlab oʻtish belgilari (harf almashtirish, yashirin matn) — alohida blokda.",
                "Matches are highlighted by source. Bypass flags (swapped letters, hidden text) appear in a separate block.",
              )}
            </p>
          </div>
        </div>
      </Card>
    </Section>
  );
}

export function LanguagesAccuracy() {
  const { L } = useT();
  const langs = [
    ["Oʻzbek (lotin)", L("основной язык, ИИ и антиплагиат", "asosiy til, SI va antiplagiat", "primary language, AI and plagiarism")],
    ["Ўзбек (кирилл)", L("ИИ и антиплагиат", "SI va antiplagiat", "AI and plagiarism")],
    ["Русский", L("ИИ и антиплагиат", "SI va antiplagiat", "AI and plagiarism")],
    ["English", L("ИИ и антиплагиат, отдельная модель", "SI va antiplagiat, alohida model", "AI and plagiarism, separate model")],
  ];
  return (
    <Section className="!pt-0">
      <div className="grid lg:grid-cols-2 gap-4">
        <Card className="p-6 md:p-8">
          <h2 className="text-xl font-semibold">{L("Языки", "Tillar", "Languages")}</h2>
          <p className="mt-2 text-sm text-gray-600">
            {L(
              "Язык определяется автоматически — выбирать ничего не нужно. Смешанные тексты тоже проверяются.",
              "Til avtomatik aniqlanadi — hech narsani tanlash shart emas. Aralash matnlar ham tekshiriladi.",
              "We detect the language automatically, so there’s nothing to choose. Mixed texts are checked too.",
            )}
          </p>
          <ul className="mt-5 divide-y border-y">
            {langs.map(([name, note]) => (
              <li key={name} className="flex items-center justify-between gap-4 py-3 text-sm">
                <span className="font-medium">{name}</span>
                <span className="text-gray-500 text-right">{note}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="p-6 md:p-8">
          <h2 className="text-xl font-semibold">{L("Точность — честно", "Aniqlik — ochiq", "Accuracy, honestly")}</h2>
          <ul className="mt-4 space-y-3 text-sm text-gray-700">
            <li className="flex gap-3">
              <Icon name="check" className="text-green-600 mt-0.5" />
              {L(
                "Порог ИИ-детектора откалиброван на отложенной выборке узбекских и русских работ так, чтобы ложных обвинений было как можно меньше.",
                "SI detektori chegarasi oʻzbek va rus ishlarining alohida toʻplamida yolgʻon ayblovlar iloji boricha kam boʻladigan qilib sozlangan.",
                "The detector threshold is calibrated on a held-out set of Uzbek and Russian papers to keep false accusations as rare as possible.",
              )}
            </li>
            <li className="flex gap-3">
              <Icon name="check" className="text-green-600 mt-0.5" />
              {L(
                "Мы не обещаем 100%: любой детектор ошибается. Отчёт — повод для разговора, а не приговор.",
                "Biz 100% vaʼda qilmaymiz: har qanday detektor xato qiladi. Hisobot — hukm emas, suhbat uchun sabab.",
                "We don’t promise 100%: every detector makes mistakes. A report is a reason to talk, not a verdict.",
              )}
            </li>
            <li className="flex gap-3">
              <Icon name="check" className="text-green-600 mt-0.5" />
              {L(
                "Антиплагиат показывает конкретные источники и фрагменты — каждое совпадение можно проверить глазами.",
                "Antiplagiat aniq manbalar va boʻlaklarni koʻrsatadi — har bir moslikni oʻz koʻzingiz bilan tekshirish mumkin.",
                "The plagiarism check shows exact sources and passages, so you can verify every match yourself.",
              )}
            </li>
            <li className="flex gap-3">
              <Icon name="check" className="text-green-600 mt-0.5" />
              {L(
                "Работы, которые вы проверяете сами, никогда не попадают в базу сравнения.",
                "Oʻzingiz tekshirgan ishlar hech qachon solishtirish bazasiga tushmaydi.",
                "Papers you check for yourself are never added to the comparison database.",
              )}
            </li>
          </ul>
          <Link href="/blog/kak-rabotaet-detektor-ii" className="link inline-block mt-5">
            {L("Как работает детектор", "Detektor qanday ishlaydi", "How the detector works")} →
          </Link>
        </Card>
      </div>
    </Section>
  );
}

export function AudienceBlocks() {
  const { L } = useT();
  return (
    <Section className="!pt-0">
      <div className="grid md:grid-cols-2 gap-4">
        <Card className="p-6 md:p-8 flex flex-col">
          <Icon name="school" className="text-blue-600" />
          <h2 className="mt-4 text-xl font-semibold">{L("Для вузов и школ", "OTM va maktablar uchun", "For universities and schools")}</h2>
          <p className="mt-2 text-sm text-gray-600 flex-1">
            {L(
              "Кабинет администратора, до 10 преподавателей на организацию, собственный репозиторий работ, настройки проверок и отчёты с QR-подлинностью.",
              "Administrator kabineti, tashkilotga 10 tagacha oʻqituvchi, oʻz ishlar repozitoriysi, tekshiruv sozlamalari va QR-haqiqiylikka ega hisobotlar.",
              "An admin dashboard, up to 10 teachers per organisation, your own paper repository, check settings and reports with QR authenticity.",
            )}
          </p>
          <Link href="/universities" className="btn btn-secondary self-start mt-6">
            {L("Оставить заявку", "Ariza qoldirish", "Request access")}
          </Link>
        </Card>
        <Card className="p-6 md:p-8 flex flex-col">
          <Icon name="key" className="text-blue-600" />
          <h2 className="mt-4 text-xl font-semibold">{L("API для бизнеса", "Biznes uchun API", "API for business")}</h2>
          <p className="mt-2 text-sm text-gray-600 flex-1">
            {L(
              "Встройте проверку в LMS, электронную библиотеку или сервис для студентов. REST API, вебхуки, оплата за проверку, 100 тестовых проверок бесплатно.",
              "Tekshiruvni LMS, elektron kutubxona yoki talabalar servisiga joylang. REST API, vebxuklar, har bir tekshiruv uchun toʻlov, 100 ta test tekshiruvi bepul.",
              "Build checks into your LMS, digital library or student service. REST API, webhooks, pay per check, 100 test checks free.",
            )}
          </p>
          <Link href="/api" className="btn btn-secondary self-start mt-6">
            {L("Документация API", "API hujjatlari", "API docs")}
          </Link>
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
        "Да: без регистрации вы получаете общий процент ИИ для текста до 500 слов, 3 раза в день. Глубокий отчёт с антиплагиатом — платный.",
        "Ha: roʻyxatdan oʻtmasdan 500 tagacha soʻzli matn uchun umumiy SI foizini kuniga 3 marta olasiz. Antiplagiatli chuqur hisobot — pullik.",
        "Yes. Without signing up you get the overall AI percentage for up to 500 words, 3 times a day. The full report with the plagiarism check is paid.",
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
  const [open, setOpen] = useState<number | null>(0);
  return (
    <Section id="faq">
      <SectionHead title={L("Частые вопросы", "Koʻp beriladigan savollar", "FAQ")} />
      <div className="max-w-3xl border-t">
        {items.map(([q, a], i) => (
          <div key={q} className="border-b">
            <button
              type="button"
              onClick={() => setOpen(open === i ? null : i)}
              aria-expanded={open === i}
              className="w-full flex items-center justify-between gap-4 py-4 text-left text-base font-medium"
            >
              {q}
              <Icon name="chevron" className={`text-gray-400 transition-transform ${open === i ? "rotate-180" : ""}`} />
            </button>
            {open === i && <p className="pb-5 -mt-1 text-sm text-gray-600 max-w-2xl">{a}</p>}
          </div>
        ))}
      </div>
    </Section>
  );
}

export function BlogTeaser() {
  const { L, lang, date } = useT();
  return (
    <Section className="!pt-0">
      <div className="flex items-end justify-between gap-4 mb-6">
        <h2 className="text-[26px] md:text-[32px] leading-tight font-semibold tracking-tight">{L("Из блога", "Blogdan", "From the blog")}</h2>
        <Link href="/blog" className="link">
          {L("Все статьи", "Barcha maqolalar", "All posts")} →
        </Link>
      </div>
      <div className="grid md:grid-cols-3 gap-4">
        {POSTS.map((p) => (
          <Link key={p.slug} href={`/blog/${p.slug}`} className="group bg-white border rounded-2xl p-5 hover:border-gray-300 transition-colors">
            <p className="text-xs text-gray-500">
              {date(p.date, { day: "numeric", month: "long" })} · {p.minutes} {L("мин", "daq", "min")}
            </p>
            <p className="mt-2 text-base font-semibold group-hover:text-blue-700">{p.title[lang]}</p>
            <p className="mt-2 text-sm text-gray-600">{p.excerpt[lang]}</p>
          </Link>
        ))}
      </div>
    </Section>
  );
}
