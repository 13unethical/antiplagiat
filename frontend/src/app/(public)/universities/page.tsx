import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { UniversitiesView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/universities");
}

export default function Page() {
  return <UniversitiesView />;
}
