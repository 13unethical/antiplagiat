import type { Metadata } from "next";
import { HomeView } from "../home";

export const metadata: Metadata = {
  title: "Антиплагиат онлайн для узбекских и русских работ · Antiplagiat — Markly",
  description:
    "Проверка курсовых, дипломов и статей на плагиат: интернет, научные публикации, узбекские источники, перевод с русского. Oʻzbek tilidagi ishlar uchun antiplagiat.",
};

export default function AntiplagiatPage() {
  return <HomeView mode="antiplagiat" />;
}
