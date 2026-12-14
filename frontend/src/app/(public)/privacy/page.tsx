import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { LegalView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/privacy");
}

export default function Page() {
  return <LegalView kind="privacy" />;
}
