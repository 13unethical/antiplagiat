import type { Metadata } from "next";
import { pageMeta } from "@/lib/page-meta";
import { BlogListView } from "../views";

export function generateMetadata(): Metadata {
  return pageMeta("/blog");
}

export default function Page() {
  return <BlogListView />;
}
