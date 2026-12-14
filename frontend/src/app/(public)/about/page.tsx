import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { AboutView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/about");
}

export default function Page() {
  return <AboutView />;
}
