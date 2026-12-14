import { POSTS } from "./blog";
import type { Lang } from "./i18n";

type Meta = { title: Record<Lang, string>; description?: Record<Lang, string> };

// Заголовок вкладки и описание — только на выбранном языке
export const PAGE_META: Record<string, Meta> = {
  "/": {
    title: {
      ru: "Markly — детектор ИИ и антиплагиат",
      uz: "Markly — SI detektori va antiplagiat",
      en: "Markly — AI detector and plagiarism checker",
    },
    description: {
      ru: "Бесплатная проверка текста на ИИ на узбекском, русском и английском. Полный отчёт с антиплагиатом по интернету, научным и узбекским источникам.",
      uz: "Matnni oʻzbek, rus va ingliz tillarida SI ga bepul tekshirish. Internet, ilmiy va oʻzbek manbalari boʻyicha antiplagiatli toʻliq hisobot.",
      en: "Free AI check for Uzbek, Russian and English text. A full report with plagiarism checks against the web, academic and Uzbek sources.",
    },
  },
  "/antiplagiat": {
    title: {
      ru: "Антиплагиат онлайн для узбекских и русских работ — Markly",
      uz: "Oʻzbek va rus ishlari uchun onlayn antiplagiat — Markly",
      en: "Online plagiarism check for Uzbek and Russian papers — Markly",
    },
    description: {
      ru: "Проверка курсовых, дипломов и статей на плагиат: интернет, научные публикации, узbekские источники, перевод с русского.",
      uz: "Kurs ishlari, diplomlar va maqolalarni plagiatga tekshirish: internet, ilmiy nashrlar, oʻzbek manbalari, rus tilidan tarjima.",
      en: "Plagiarism checks for coursework, theses and articles: the web, academic publications, Uzbek sources and translation from Russian.",
    },
  },
  "/pricing": { title: { ru: "Цены — Markly", uz: "Narxlar — Markly", en: "Pricing — Markly" } },
  "/teachers": { title: { ru: "Преподавателям — Markly", uz: "Oʻqituvchilarga — Markly", en: "For teachers — Markly" } },
  "/universities": { title: { ru: "Вузам — Markly", uz: "OTMlar uchun — Markly", en: "For universities — Markly" } },
  "/schools": { title: { ru: "Школам — Markly", uz: "Maktablar uchun — Markly", en: "For schools — Markly" } },
  "/business": { title: { ru: "Бизнесу — Markly", uz: "Biznes uchun — Markly", en: "For business — Markly" } },
  "/api": {
    title: {
      ru: "API антиплагиата и детектора ИИ — Markly",
      uz: "Antiplagiat va SI detektori API — Markly",
      en: "Plagiarism and AI detector API — Markly",
    },
  },
  "/blog": { title: { ru: "Блог — Markly", uz: "Blog — Markly", en: "Blog — Markly" } },
  "/contacts": { title: { ru: "Контакты — Markly", uz: "Aloqa — Markly", en: "Contacts — Markly" } },
  "/about": { title: { ru: "О Markly", uz: "Markly haqida", en: "About Markly" } },
  "/privacy": { title: { ru: "Конфиденциальность — Markly", uz: "Maxfiylik — Markly", en: "Privacy — Markly" } },
  "/terms": { title: { ru: "Оферта и условия — Markly", uz: "Oferta va shartlar — Markly", en: "Terms of use — Markly" } },
  "/login": { title: { ru: "Вход — Markly", uz: "Kirish — Markly", en: "Sign in — Markly" } },
};

export function metaFor(path: string, lang: Lang): { title: string; description?: string } {
  const slug = path.startsWith("/blog/") ? path.slice(6) : null;
  if (slug) {
    const post = POSTS.find((p) => p.slug === slug);
    if (post) return { title: `${post.title[lang]} — Markly`, description: post.excerpt[lang] };
  }
  const m = PAGE_META[path] ?? PAGE_META[path.replace(/\/$/, "")];
  if (m) return { title: m.title[lang], description: m.description?.[lang] };
  return { title: "Markly" };
}
