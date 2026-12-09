import type { Metadata } from "next";
import { LegalView } from "../views";

export const metadata: Metadata = { title: "Конфиденциальность — Markly" };

export default function Page() {
  return <LegalView kind="privacy" />;
}
