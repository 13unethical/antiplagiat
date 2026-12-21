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
    "Oʻzbek (lotin)",
    "Русский",
    "English",
  ];
  const accuracy = [
    L(
      "Детектор настроен на узбекских и русских работах так, чтобы как можно реже обвинять зря.",
      "Detektor oʻzbek va rus ishlarida imkon qadar kam nohaq ayblaydigan qilib sozlangan.",
      "The detector is tuned on Uzbek and Russian papers to keep false accusations as rare as possible.",
    ),
    L(
      "Любой детектор ошибается. Отчёт — повод для разговора, а не приговор.",
      "Har qanday detektor xato qiladi. Hisobot — hukm emas, suhbat uchun sabab.",
      "Every detector makes mistakes. A report is a reason to talk, not a verdict.",
    ),
    L(
      "У каждого совпадения есть источник и фрагмент — их легко проверить самому.",
      "Har bir moslikning manbasi va parchasi bor — ularni oʻzingiz oson tekshirasiz.",
      "Every match comes with its source and passage, so you can check it yourself.",
    ),
  ];
  const cardTitle = "text-xl md:text-[22px] leading-tight font-medium tracking-[-0.03em]";
  return (
    <Section id="report">
      <SectionHead
        title={L("Что внутри полного отчёта", "Toʻliq hisobotda nima bor", "What’s in the full report")}
        lead={L(
          "Откуда взят текст и какие разделы похожи на ИИ.",
          "Matn qayerdan olingan va qaysi boʻlimlar SI ga oʻxshaydi.",
          "Where the text came from and which sections look like AI.",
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
                  <dt className="text-xs text-gray-500">{L("Похоже на ИИ", "SI ga oʻxshaydi", "Looks like AI")}</dt>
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
                  "Цвет показывает источник совпадения. Подмену букв и скрытый текст отчёт отмечает отдельно.",
                  "Rang moslik manbasini koʻrsatadi. Harf almashtirish va yashirin matn hisobotda alohida belgilanadi.",
                  "The color shows where a match comes from. Swapped letters and hidden text are reported separately.",
                )}
              </p>
            </div>
          </div>
        </Card>

        <div className="lg:row-span-2 bg-[#17181b] text-white rounded-[20px] p-6 md:p-8 flex flex-col">
          <h3 className={cardTitle}>{L("Насколько это точно", "Bu qanchalik aniq", "How accurate is it")}</h3>
          <ul className="mt-6 space-y-5 text-base leading-7 text-gray-300 flex-1">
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
                  "ИИ и антиплагиат проверяем на всех трёх. Язык определяем сами, смешанные тексты тоже подходят.",
                  "Uchala tilda ham SI va antiplagiatni tekshiramiz. Tilni oʻzimiz aniqlaymiz, aralash matnlar ham boʻladi.",
                  "AI and plagiarism checks work in all three. We detect the language for you, and mixed texts are fine.",
                )}
              </p>
            </div>
            <ul className="bg-gray-50 rounded-[14px] p-3 md:p-4 space-y-1.5">
              {langs.map((name) => (
                <li key={name} className="px-4 py-3 rounded-[10px] bg-surface text-sm font-medium">
                  {name}
                </li>
              ))}
            </ul>
          </div>
        </Card>

        <Card className="p-2 flex flex-col">
          <div className="bg-gray-50 rounded-[14px] p-5 space-y-2.5">
            <div className="flex items-baseline justify-between text-sm">
              <span className="font-medium">{L("Вуз", "OTM", "University")}</span>
              <span className="text-xs text-gray-500">{L("сколько угодно преподавателей", "oʻqituvchilar soni cheklanmagan", "unlimited teachers")}</span>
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
            <h3 className={cardTitle}>{L("Вузам и школам", "OTM va maktablar uchun", "For universities and schools")}</h3>
            <p className="mt-2 text-sm leading-6 text-gray-600 flex-1">
              {L(
                "Кабинет администратора, своя база работ и отчёты с QR-кодом, по которому видно, что отчёт настоящий.",
                "Administrator kabineti, oʻz ishlar bazasi va haqiqiyligini QR-kod orqali tekshirsa boʻladigan hisobotlar.",
                "An admin dashboard, your own paper database and reports with a QR code that proves they’re genuine.",
              )}
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              <Link href="/universities" className="btn btn-secondary">{L("Вузам", "OTMlar uchun", "Universities")}</Link>
              <Link href="/schools" className="btn btn-secondary">{L("Школам", "Maktablar uchun", "Schools")}</Link>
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
                "Встройте проверку в свою платформу, библиотеку или сервис. Первые 100 проверок бесплатно, дальше — оплата за каждую.",
                "Tekshiruvni platformangiz, kutubxonangiz yoki servisingizga joylang. Dastlabki 100 ta tekshiruv bepul, keyin har biri uchun toʻlaysiz.",
                "Add checks to your platform, library or service. The first 100 are free, then you pay per check.",
              )}
            </p>
            <Link href="/api" className="btn btn-secondary self-start mt-6">
              {L("Рассчитать стоимость", "Narxni hisoblash", "Estimate the cost")}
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
      L("Что входит в бесплатную проверку?", "Bepul tekshiruvga nima kiradi?", "What does the free check include?"),
      L(
        "Процент ИИ для текста до 3 000 слов, 5 раз в день. Результат помечен как бета. Антиплагиат и разбор по разделам — в платном отчёте.",
        "3 000 tagacha soʻzli matn uchun SI foizi, kuniga 5 marta. Natija beta deb belgilangan. Antiplagiat va boʻlimlar boʻyicha tahlil — pullik hisobotda.",
        "The AI percentage for up to 3,000 words, 5 times a day. The result is marked as beta. The plagiarism check and section breakdown are in the paid report.",
      ),
    ],
    [
      L("Попадёт ли моя работа в базу?", "Ishim bazaga tushadimi?", "Will my paper end up in the database?"),
      L(
        "Нет, если вы проверяете её сами — бесплатно или за деньги. В базу попадают только работы, которые с согласия загрузил преподаватель или вуз.",
        "Yoʻq, agar uni oʻzingiz tekshirsangiz — bepul yoki pullik. Bazaga faqat oʻqituvchi yoki OTM rozilik bilan yuklagan ishlar tushadi.",
        "Not if you check it yourself, free or paid. Only papers uploaded with consent by a teacher or institution go there.",
      ),
    ],
    [
      L("Какие файлы можно загрузить?", "Qanday fayllarni yuklash mumkin?", "Which files can I upload?"),
      L(
        "DOCX, PDF (в том числе сканы) и TXT. Или просто вставьте текст.",
        "DOCX, PDF (skanlar ham) va TXT yoki shunchaki matnni joylashtiring.",
        "DOCX, PDF (including scans) and TXT, or just paste the text.",
      ),
    ],
    [
      L("Сколько стоит проверка?", "Tekshiruv qancha turadi?", "How much does a check cost?"),
      L(
        "20 000 сум за одну проверку, в пакетах 3 и 10 — дешевле. Работа длиннее 25 000 слов считается за две проверки. Купленные проверки действуют 12 месяцев.",
        "Bitta tekshiruv 20 000 soʻm, 3 va 10 talik paketlarda arzonroq. 25 000 soʻzdan uzun ish ikkita tekshiruv hisoblanadi. Sotib olingan tekshiruvlar 12 oy amal qiladi.",
        "20,000 UZS for one check, less in packs of 3 and 10. A paper longer than 25,000 words counts as two checks. Purchased checks are valid for 12 months.",
      ),
    ],
    [
      L("Как преподавателю проверять бесплатно?", "Oʻqituvchi qanday bepul tekshiradi?", "How do teachers check for free?"),
      L(
        "Загрузите справку с работы или подтвердите корпоративную почту вуза. Заявку одобряет администратор. До одобрения доступен обычный бесплатный режим. По приглашению коллеги статус подтверждается сразу.",
        "Ish joyidan maʼlumotnoma yuklang yoki OTM korporativ pochtasini tasdiqlang. Arizani administrator tasdiqlaydi. Tasdiqlanguncha oddiy bepul rejim ishlaydi. Hamkasb taklifi bilan maqom darhol tasdiqlanadi.",
        "Upload a work certificate or confirm a university email. An administrator reviews the request. Until then you stay in the regular free mode. A colleague’s invitation verifies you straight away.",
      ),
    ],
  ];
  const [open, setOpen] = useState<number | null>(0);
  return (
    <Section id="faq">
      <SectionHead
        title={L("Частые вопросы", "Koʻp beriladigan savollar", "Frequently asked questions")}
      />
      <div className="max-w-3xl mx-auto space-y-2">
        {items.map(([q, a], i) => {
          const isOpen = open === i;
          return (
            <div key={q} className="bg-surface rounded-[20px]">
              <button
                type="button"
                onClick={() => setOpen(isOpen ? null : i)}
                aria-expanded={isOpen}
                className="w-full flex items-center gap-4 px-5 md:px-6 py-4 md:py-5 text-left"
              >
                <span className={`flex-1 text-base ${isOpen ? "text-gray-900 font-medium" : "text-gray-700"}`}>{q}</span>
                <Icon name="plus" className={`!w-[18px] !h-[18px] shrink-0 transition-transform duration-200 ${isOpen ? "rotate-45 text-gray-900" : "text-gray-400"}`} />
              </button>
              <div className={`grid transition-[grid-template-rows] duration-300 ease-out ${isOpen ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
                <div className="overflow-hidden">
                  <p className="pl-5 md:pl-6 pr-5 md:pr-12 pb-5 md:pb-6 -mt-1 text-sm leading-6 text-gray-600">{a}</p>
                </div>
              </div>
            </div>
          );
        })}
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
