import type { Metadata } from "next";
import { TeachersView } from "../views";

export const metadata: Metadata = { title: "Преподавателям · Oʻqituvchilarga — Markly" };

export default function Page() {
  return <TeachersView />;
}
