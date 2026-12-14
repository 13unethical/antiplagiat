import { cookies } from "next/headers";
import type { Metadata } from "next";
import type { Lang } from "./i18n";
import { metaFor } from "./titles";

export function currentLang(): Lang {
  const saved = cookies().get("lang")?.value;
  return saved === "uz" || saved === "en" ? saved : "ru";
}

/** Metadata страницы на языке из cookie — без двуязычных заголовков. */
export function pageMeta(path: string): Metadata {
  return metaFor(path, currentLang());
}
