"use client";

import { useT } from "@/lib/i18n";
import { DetectorTool } from "./tool";
import { AudienceBlocks, BlogTeaser, Faq, LanguagesAccuracy, ReportSample } from "./sections";

export function HomeView({ mode }: { mode: "ai" | "antiplagiat" }) {
  const { L } = useT();
  const title =
    mode === "ai"
      ? L("Проверьте текст на ИИ — бесплатно", "Matnni SI ga tekshiring — bepul", "Check your text for AI, free")
      : L("Антиплагиат и детектор ИИ для узбекских и русских работ", "Oʻzbek va rus ishlari uchun antiplagiat va SI detektori", "Plagiarism and AI checks for Uzbek and Russian papers");
  const lead =
    mode === "ai"
      ? L(
          "Узбекский (латиница и кириллица), русский и английский. Вставьте текст или загрузите файл — покажем, какая доля похожа на сгенерированную.",
          "Oʻzbek (lotin va kirill), rus va ingliz tillari. Matnni joylashtiring yoki fayl yuklang — qancha qismi generatsiyaga oʻxshashini koʻrsatamiz.",
          "Uzbek (Latin and Cyrillic), Russian and English. Paste your text or upload a file, and we’ll show how much of it looks generated.",
        )
      : L(
          "Сверяем работу с интернетом, научными публикациями и узбекскими источниками, находим перевод с русского и попытки обхода. Начните с бесплатной проверки на ИИ.",
          "Ishni internet, ilmiy nashrlar va oʻzbek manbalari bilan solishtiramiz, rus tilidan tarjima va chetlab oʻtish urinishlarini topamiz. SI boʻyicha bepul tekshiruvdan boshlang.",
          "We compare the paper with the web, academic publications and Uzbek sources, and catch translation from Russian and bypass tricks. Start with a free AI check.",
        );

  return (
    <>
      <div className="max-w-4xl mx-auto px-4 pt-10 md:pt-14 pb-12 md:pb-16">
        <h1 className="text-[32px] md:text-[46px] leading-[1.08] font-semibold tracking-tight text-center">{title}</h1>
        <p className="mt-4 mb-8 text-base md:text-lg text-gray-600 text-center max-w-2xl mx-auto">{lead}</p>
        <DetectorTool mode={mode} />
      </div>
      <ReportSample />
      <LanguagesAccuracy />
      <AudienceBlocks />
      <Faq />
      <BlogTeaser />
    </>
  );
}
