import type { Metadata } from "next";
import { ApiView } from "../views";

export const metadata: Metadata = { title: "API антиплагиата и детектора ИИ — Markly" };

export default function Page() {
  return <ApiView />;
}
