import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { PricingView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/pricing");
}

export default function Page() {
  return <PricingView />;
}
