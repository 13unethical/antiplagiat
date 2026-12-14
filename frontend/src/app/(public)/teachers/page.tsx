import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { TeachersView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/teachers");
}

export default function Page() {
  return <TeachersView />;
}
