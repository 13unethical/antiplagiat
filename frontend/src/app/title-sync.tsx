"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { useT } from "@/lib/i18n";
import { metaFor } from "@/lib/titles";

/** При смене языка без перезагрузки — заголовок вкладки сразу на выбранном языке. */
export function TitleSync() {
  const { lang } = useT();
  const pathname = usePathname();
  useEffect(() => {
    const m = metaFor(pathname, lang);
    if (m.title !== "Markly") document.title = m.title;
  }, [pathname, lang]);
  return null;
}
