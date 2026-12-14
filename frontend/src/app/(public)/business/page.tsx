import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { BusinessView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/business");
}

export default function Page() {
  return <BusinessView />;
}
