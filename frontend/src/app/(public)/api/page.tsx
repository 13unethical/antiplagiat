import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { ApiView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/api");
}

export default function Page() {
  return <ApiView />;
}
