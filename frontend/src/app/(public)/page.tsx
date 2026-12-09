import type { Metadata } from "next";
import { HomeView } from "./home";

export const metadata: Metadata = {
  title: "Markly — детектор ИИ и антиплагиат · SI detektori va antiplagiat",
  description:
    "Бесплатная проверка текста на ИИ на узбекском, русском и английском. Глубокий отчёт с антиплагиатом по интернету, научным и узбекским источникам.",
};

export default function Home() {
  return <HomeView mode="ai" />;
}
