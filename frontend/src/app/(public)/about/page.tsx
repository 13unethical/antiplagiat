import type { Metadata } from "next";
import { AboutView } from "../views";

export const metadata: Metadata = { title: "О нас · Biz haqimizda — Markly" };

export default function Page() {
  return <AboutView />;
}
