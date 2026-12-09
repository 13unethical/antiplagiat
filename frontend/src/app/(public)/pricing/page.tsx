import type { Metadata } from "next";
import { PricingView } from "../views";

export const metadata: Metadata = { title: "Цены · Narxlar — Markly" };

export default function Page() {
  return <PricingView />;
}
