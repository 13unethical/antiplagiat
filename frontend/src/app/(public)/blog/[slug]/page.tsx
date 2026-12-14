import type { Metadata } from "next";
import { POSTS } from "@/lib/blog";
import { pageMeta } from "@/lib/page-meta";
import { BlogPostView } from "../../views";

export function generateStaticParams() {
  return POSTS.map((p) => ({ slug: p.slug }));
}

export function generateMetadata({ params }: { params: { slug: string } }): Metadata {
  return pageMeta(`/blog/${params.slug}`);
}

export default function Page({ params }: { params: { slug: string } }) {
  return <BlogPostView slug={params.slug} />;
}
