import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { HomeView } from "./home";

export function generateMetadata(): Metadata {
  return pageMeta("/");
}

export default function Home() {
  return <HomeView mode="ai" />;
}
