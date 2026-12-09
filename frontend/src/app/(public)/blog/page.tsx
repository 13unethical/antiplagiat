import type { Metadata } from "next";
import { BlogListView } from "../views";

export const metadata: Metadata = { title: "Блог · Blog — Markly" };

export default function Page() {
  return <BlogListView />;
}
