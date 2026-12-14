"use client";

import Link from "next/link";
import { useT } from "@/lib/i18n";
import { Icon, Logo } from "../(app)/ui";
import { DetectorTool } from "./tool";
import { BlogTeaser, Faq, ReportSample } from "./sections";

export function HomeView({ mode }: { mode: "ai" | "antiplagiat" }) {
  const { L } = useT();
  const title =
    mode === "ai"
      ? L("Проверьте текст на ИИ — бесплатно", "Matnni SI ga tekshiring — bepul", "Check your text for AI, free")
      : L("Антиплагиат и детектор ИИ для узбекских и русских работ", "Oʻzbek va rus ishlari uchun antiplagiat va SI detektori", "Plagiarism and AI checks for Uzbek and Russian papers");
  // Короткий заголовок главной держим в одну строку на планшете и десктопе
  const oneLine = mode === "ai";
  const lead =
    mode === "ai"
      ? L(
          "Вставьте текст или загрузите файл — покажем, какая часть похожа на ИИ.",
          "Matnni joylashtiring yoki fayl yuklang — qaysi qismi SI ga oʻxshashini koʻrsatamiz.",
          "Paste your text or upload a file to see how much of it looks AI-generated.",
        )
      : L(
          "Сверяем работу с интернетом, научными публикациями и узбекскими источниками, находим перевод с русского и попытки обхода. Начните с бесплатной проверки на ИИ.",
          "Ishni internet, ilmiy nashrlar va oʻzbek manbalari bilan solishtiramiz, rus tilidan tarjima va chetlab oʻtish urinishlarini topamiz. SI boʻyicha bepul tekshiruvdan boshlang.",
          "We compare the paper with the web, academic publications and Uzbek sources, and catch translation from Russian and bypass tricks. Start with a free AI check.",
        );

  return (
    <>
      <div
        id="hero"
        className="hero-shell [--hero-chrome:470px] dark:[--hero-chrome:490px] dark:-mt-14 dark:pt-14 dark:text-white md:dark:min-h-[100svh] md:dark:flex md:dark:flex-col md:dark:justify-center"
      >
        <div id="check" className="relative w-full max-w-4xl mx-auto px-4 pt-10 md:pt-14 pb-12 md:pb-16 dark:pt-14 md:dark:pt-20 dark:pb-14 md:dark:pb-20 scroll-mt-20">
          <p className="mx-auto w-fit flex items-center gap-2 h-8 px-3.5 rounded-full bg-surface font-pixel text-sm text-gray-700 dark:bg-white/10 dark:backdrop-blur dark:text-white/90">
            <span className="w-1.5 h-1.5 rounded-full bg-blue-600 dark:bg-[#ff8a3d]" />
            Oʻzbek · Ўзбек · Русский · English
          </p>
          <h1
            className={`mt-5 text-[32px] md:text-[42px] lg:text-[46px] leading-[1.08] font-medium tracking-[-0.04em] text-center dark:text-[34px] dark:leading-[1.04] ${
              oneLine ? "md:whitespace-nowrap md:dark:text-[44px] lg:dark:text-[56px] lg:dark:-mx-16" : "md:dark:text-[56px]"
            }`}
          >
            {title}
          </h1>
          <p className="mt-4 mb-8 text-base md:text-lg text-gray-600 dark:text-white/70 text-center max-w-2xl mx-auto">{lead}</p>
          <DetectorTool mode={mode} />
        </div>
      </div>
      <ReportSample />
      <Faq />
      <ClosingCta />
      <BlogTeaser />
    </>
  );
}

function ClosingCta() {
  const { L } = useT();
  return (
    <section className="max-w-6xl mx-auto px-4 pb-14 md:pb-20">
      <div className="theme-light relative md:mt-24 bg-[#17181b] text-white rounded-[20px] px-6 py-8 md:px-10 md:py-12 lg:pr-[460px] flex flex-col items-start gap-6">
        <PhoneMock />
        <div className="max-w-xl">
          <h2 className="font-pixel text-[26px] md:text-[34px] leading-[1.15]">
            {L("Узнайте за минуту, похож ли текст на ИИ", "Matn SI ga oʻxshaydimi — bir daqiqada bilib oling", "Find out in a minute if a text looks AI-written")}
          </h2>
          <p className="mt-3 text-base leading-7 text-gray-300">
            {L(
              "Бесплатно и без регистрации. Если нужны источники и разбор по разделам — закажите глубокий отчёт.",
              "Bepul va roʻyxatdan oʻtmasdan. Manbalar va boʻlimlar boʻyicha tahlil kerak boʻlsa — chuqur hisobot buyurtma qiling.",
              "Free, no sign-up. Need sources and a section-by-section breakdown? Order the full report.",
            )}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a href="#check" className="btn h-10 px-5 bg-surface text-gray-900 hover:bg-gray-200">{L("Проверить текст", "Matnni tekshirish", "Check a text")}</a>
          <Link href="/universities" className="btn h-10 px-5 bg-white/10 text-white hover:bg-white/15">
            {L("Подключить вуз или школу", "OTM yoki maktabni ulash", "Set up for your institution")}
          </Link>
        </div>
      </div>
    </section>
  );
}

// Телефон с мобильной версией сайта: момент после проверки
function PhoneMock() {
  const { L } = useT();
  const c = 2 * Math.PI * 30;
  return (
    <div aria-hidden className="hidden lg:block absolute right-8 -top-24 bottom-0 w-[440px] [clip-path:inset(-80px_-80px_0_-80px)] pointer-events-none select-none">
      <div className="absolute -right-3 top-[104px] w-[180px] h-[230px] rounded-[20px] bg-[#3a3b41] rotate-[9deg] p-4 pl-16 flex flex-col items-end text-right text-white shadow-[0_24px_60px_rgba(0,0,0,0.35)]">
        <Logo className="h-4 invert" />
        <p className="mt-auto text-[17px] leading-tight font-medium tracking-[-0.03em]">{L("Глубокий отчёт", "Chuqur hisobot", "Full report")}</p>
        <div className="mt-3 w-full flex items-end justify-between gap-2">
          <span className="text-[9px] text-gray-400 leading-tight">PDF · QR<br />{L("подлинность", "haqiqiylik", "authenticity")}</span>
          <span className="grid grid-cols-5 gap-[2px]">
            {[1,0,1,1,1, 0,1,0,1,0, 1,1,0,0,1, 0,1,1,0,1, 1,0,1,1,1].map((v, i) => (
              <span key={i} className={`w-[5px] h-[5px] ${v ? "bg-surface" : "bg-transparent"}`} />
            ))}
          </span>
        </div>
      </div>
      <div className="absolute left-[100px] top-0 rotate-[5deg] w-[230px] h-[470px] rounded-[42px] bg-[#2a2b2f] p-[7px] shadow-[0_24px_60px_rgba(0,0,0,0.45)]">
        <div className="relative w-full h-full rounded-[38px] bg-canvas overflow-hidden text-gray-900">
          <div className="absolute top-2.5 left-1/2 -translate-x-1/2 w-[76px] h-[22px] rounded-full bg-black" />
          <div className="flex justify-between px-6 pt-3.5 text-[10px] font-semibold tabular">
            <span>9:41</span>
            <span className="flex gap-1 items-center">
              <span className="w-3.5 h-2 rounded-[2px] border border-gray-900/70" />
            </span>
          </div>
          <div className="flex items-center justify-between px-4 pt-4">
            <Logo className="h-4" />
            <span className="h-5 px-2 rounded-[6px] bg-blue-600 text-white text-[8px] font-medium grid place-items-center">
              {L("Кабинет", "Kabinet", "Sign in")}
            </span>
          </div>
          <p className="mt-4 px-4 text-[15px] leading-[1.1] font-medium tracking-[-0.04em] text-center">
            {L("Проверьте текст на ИИ — бесплатно", "Matnni SI ga tekshiring — bepul", "Check your text for AI, free")}
          </p>
          <div className="mx-3 mt-3 bg-surface rounded-[14px] p-3 text-[8.5px] leading-[1.55] text-gray-700">
            <span className="bg-[#fde68a] rounded-[2px]">Kichik va oʻrta biznes mamlakat iqtisodiyotining asosiy harakatlantiruvchi kuchi hisoblanadi.</span>{" "}
            Ularning barqaror rivojlanishi uchun aniq hisobot ham zarur.
            <div className="mt-2.5 flex items-center justify-between">
              <span className="text-[8px] text-gray-500 tabular">214 / 1000 {L("слов", "soʻz", "words")}</span>
              <span className="h-5 px-2 rounded-[6px] bg-blue-600 text-white text-[8px] font-medium grid place-items-center">
                {L("Проверить на ИИ", "SI ga tekshirish", "Check for AI")}
              </span>
            </div>
          </div>
          <div className="mx-3 mt-2 bg-surface rounded-[14px] p-3 flex items-center gap-3 shadow-[0_4px_20px_rgba(24,24,27,0.06)]">
            <div className="relative w-[68px] h-[68px] shrink-0">
              <svg viewBox="0 0 68 68" className="w-full h-full -rotate-90">
                <circle cx="34" cy="34" r="30" fill="none" stroke="#e6e6e9" strokeWidth="6" />
                <circle cx="34" cy="34" r="30" fill="none" stroke="#d08700" strokeWidth="6" strokeLinecap="round" strokeDasharray={`${c * 0.34} ${c}`} />
              </svg>
              <span className="absolute inset-0 grid place-items-center text-[17px] font-semibold tabular text-amber-700">34%</span>
            </div>
            <div className="min-w-0">
              <p className="text-[10.5px] font-semibold leading-tight">{L("Есть признаки ИИ-генерации", "SI belgilari bor", "Some signs of AI generation")}</p>
              <p className="mt-1 text-[8px] text-gray-500">Oʻzbek (lotin) · 214 {L("слов", "soʻz", "words")}</p>
            </div>
          </div>
        </div>
      </div>
      <div className="absolute left-0 top-[86px] -rotate-[4deg] bg-surface text-gray-900 rounded-[16px] p-3.5 w-[150px] shadow-[0_16px_40px_rgba(0,0,0,0.3)]">
        <span className="w-7 h-7 rounded-full bg-amber-100 text-amber-700 grid place-items-center">
          <Icon name="search" className="!w-3.5 !h-3.5" />
        </span>
        <p className="mt-2 text-[10px] text-gray-500">{L("Совпадения", "Mosliklar", "Matches")}</p>
        <p className="text-[22px] leading-none font-semibold tabular tracking-tight">18%</p>
        <p className="mt-1 text-[9px] text-gray-500">{L("3 источника", "3 ta manba", "3 sources")}</p>
      </div>
      <div className="absolute left-[28px] top-[226px] rotate-[2deg] bg-surface text-gray-900 rounded-[14px] px-3 py-2.5 flex items-center gap-2.5 shadow-[0_16px_40px_rgba(0,0,0,0.3)]">
        <span className="w-6 h-6 rounded-[7px] bg-[#fde68a]" />
        <span>
          <span className="block text-[10px] font-medium leading-tight">ziyonet.uz</span>
          <span className="block text-[9px] text-gray-500 tabular">9,4% {L("текста", "matn", "of text")}</span>
        </span>
      </div>
    </div>
  );
}

