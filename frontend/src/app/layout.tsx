import type { Metadata } from "next";
import localFont from "next/font/local";
import { cookies } from "next/headers";
import { LangProvider, type Lang } from "@/lib/i18n";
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

export const metadata: Metadata = {
  title: "Markly",
  description: "Проверка работ на плагиат и ИИ · Plagiat va SI tekshiruvi · Plagiarism and AI checks",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const saved = cookies().get("lang")?.value;
  const lang: Lang = saved === "uz" || saved === "en" ? saved : "ru";
  const dark = cookies().get("theme")?.value === "dark";
  return (
    <html lang={lang} className={`${medeo.variable} ${medeoPixel.variable}${dark ? " dark" : ""}`}>
      <body className="bg-canvas text-gray-900 font-sans antialiased">
        <LangProvider initial={lang}>{children}</LangProvider>
      </body>
    </html>
  );
}
