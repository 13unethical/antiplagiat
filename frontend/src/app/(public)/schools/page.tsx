import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { SchoolsView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/schools");
}

export default function Page() {
  return <SchoolsView />;
}
