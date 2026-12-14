import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { HomeView } from "../home";

export function generateMetadata(): Metadata {
  return pageMeta("/antiplagiat");
}

export default function AntiplagiatPage() {
  return <HomeView mode="antiplagiat" />;
}
