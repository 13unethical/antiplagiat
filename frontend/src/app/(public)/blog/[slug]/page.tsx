import type { Metadata } from "next";
import { POSTS, findPost } from "@/lib/blog";
import { BlogPostView } from "../../views";

export function generateStaticParams() {
  return POSTS.map((p) => ({ slug: p.slug }));
}

export function generateMetadata({ params }: { params: { slug: string } }): Metadata {
  const post = findPost(params.slug);
  return post ? { title: `${post.title.ru} — Markly`, description: post.excerpt.ru } : { title: "Markly" };
}

export default function Page({ params }: { params: { slug: string } }) {
  return <BlogPostView slug={params.slug} />;
}
