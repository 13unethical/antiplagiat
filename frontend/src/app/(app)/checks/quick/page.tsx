"use client";

import Link from "next/link";
import { useT } from "@/lib/i18n";
import { PageHeader } from "../../ui";
import { QuickAiCheck } from "../../quick-ai";

export default function QuickAiPage() {
  const { L } = useT();
  return (
    <>
      <PageHeader title={L("Быстрая проверка ИИ", "Tezkor SI tekshiruvi", "Quick AI check")} />
      <div className="px-4 md:px-6 py-6 grid gap-4 max-w-4xl">
        <p className="text-sm text-gray-600">
          {L(
            "Вставьте текст или загрузите файл — сразу увидите процент ИИ и фрагменты, похожие на ИИ. Кредиты не списываются. Для полного отчёта с антиплагиатом и сохранением в истории используйте",
            "Matnni joylashtiring yoki fayl yuklang — SI foizi va SI ga oʻxshash joylar darhol koʻrinadi. Kreditlar yechilmaydi. Antiplagiat va tarixga saqlash bilan toʻliq hisobot uchun",
            "Paste text or upload a file to see the AI percentage and AI-like passages instantly. No credits are spent. For a full report with plagiarism check saved to history, use",
          )}{" "}
          <Link href="/checks/new" className="link">
            {L("«Новую проверку»", "«Yangi tekshiruv»dan", "“New check”")}
          </Link>
          .
        </p>
        <QuickAiCheck />
      </div>
    </>
  );
}
