import type { Metadata } from "next";
import localFont from "next/font/local";
import { cookies } from "next/headers";
import { LangProvider, type Lang } from "@/lib/i18n";
import { TitleSync } from "./title-sync";
import "./globals.css";

const medeo = localFont({
  src: [
    { path: "./fonts/MedeoSansVariable.woff2", weight: "100 900", style: "normal" },
    { path: "./fonts/MedeoSansVariable-Italic.woff2", weight: "100 900", style: "italic" },
  ],
  variable: "--font-medeo",
  display: "swap",
});
const medeoPixel = localFont({ src: "./fonts/MedeoPixelVariable.woff", variable: "--font-pixel", display: "swap", preload: false });

export function generateMetadata(): Metadata {
  const saved = cookies().get("lang")?.value;
  const description =
    saved === "uz"
      ? "Ishlarni plagiat va SI ga tekshirish"
      : saved === "en"
        ? "Plagiarism and AI checks for student work"
        : "Проверка работ на плагиат и ИИ";
  return { title: "Markly", description };
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const saved = cookies().get("lang")?.value;
  const lang: Lang = saved === "uz" || saved === "en" ? saved : "ru";
  const dark = cookies().get("theme")?.value === "dark";
  return (
    <html lang={lang} className={`${medeo.variable} ${medeoPixel.variable}${dark ? " dark" : ""}`}>
      <body className="bg-canvas text-gray-900 font-sans antialiased">
        <LangProvider initial={lang}>
          <TitleSync />
          {children}
        </LangProvider>
      </body>
    </html>
  );
}
