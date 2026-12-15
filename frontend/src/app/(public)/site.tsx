"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { getUser, type AuthUser } from "@/lib/auth";
import { LangSwitch, useT } from "@/lib/i18n";
import { Icon, Logo } from "../(app)/ui";
import { homeFor } from "../login/auth-flow";
import { CONTACTS, contactLinks } from "@/lib/contacts";
import { DEMO } from "@/lib/demo";
import type { Post } from "@/lib/blog";
import { DEFAULT_CONFIG, getPublicConfig, type PublicConfig } from "@/lib/public";

export function useConfig() {
  const [config, setConfig] = useState<PublicConfig>(DEFAULT_CONFIG);
  useEffect(() => {
    getPublicConfig().then(setConfig);
  }, []);
  return config;
}

export function SmoothScroll() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (!window.matchMedia("(pointer: fine)").matches) return;
    const root = document.documentElement;
    let target = window.scrollY;
    let current = window.scrollY;
    let raf = 0;
    const max = () => root.scrollHeight - window.innerHeight;
    const scrollable = (el: EventTarget | null, dy: number) => {
      for (let n = el instanceof HTMLElement ? el : null; n && n !== document.body; n = n.parentElement) {
        const st = getComputedStyle(n);
        if (/(auto|scroll)/.test(st.overflowY) && n.scrollHeight > n.clientHeight) {
          if ((dy < 0 && n.scrollTop > 0) || (dy > 0 && n.scrollTop + n.clientHeight < n.scrollHeight)) return true;
        }
      }
      return false;
    };
    const tick = () => {
      current += (target - current) * 0.1;
      if (Math.abs(target - current) < 0.5) current = target;
      window.scrollTo(0, current);
      raf = current === target ? 0 : requestAnimationFrame(tick);
    };
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.defaultPrevented || scrollable(e.target, e.deltaY)) return;
      e.preventDefault();
      if (!raf) current = target = window.scrollY;
      const dy = e.deltaMode === 1 ? e.deltaY * 40 : e.deltaMode === 2 ? e.deltaY * window.innerHeight : e.deltaY;
      target = Math.max(0, Math.min(max(), target + dy));
      if (!raf) raf = requestAnimationFrame(tick);
    };
    const onScroll = () => {
      if (!raf) current = target = window.scrollY;
    };
    const stop = () => {
      cancelAnimationFrame(raf);
      raf = 0;
      current = target = window.scrollY;
    };
    window.addEventListener("wheel", onWheel, { passive: false });
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("keydown", stop);
    window.addEventListener("pointerdown", stop);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("wheel", onWheel);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("keydown", stop);
      window.removeEventListener("pointerdown", stop);
    };
  }, []);
  return null;
}

export function SiteHeader() {
  const { L, num } = useT();
  const weekly = (useConfig().limits ?? DEFAULT_CONFIG.limits!).teacher_free_weekly;
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    // В демо getUser() подставляет демо-учителя — шапка должна уметь показать «Войти»
    if (!DEMO) return setUser(getUser());
    try {
      const raw = localStorage.getItem("user");
      setUser(raw ? (JSON.parse(raw) as AuthUser) : null);
    } catch {
      setUser(null);
    }
  }, []);
  useEffect(() => setOpen(false), [pathname]);

  // 0 — страница наверху (шапка без фона), 1 — прокрутили на 120px и больше (полный блюр)
  const [scrollP, setScrollP] = useState(0);
  useEffect(() => {
    const update = () => setScrollP(Math.min(1, Math.max(0, window.scrollY / 120)));
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, [pathname]);

  const solutions = [
    { href: "/universities", label: L("Вузам", "OTMlar uchun", "Universities"), hint: L("Кабинет и своя база работ", "Kabinet va oʻz ishlar bazasi", "A dashboard and your own paper database") },
    { href: "/schools", label: L("Школам", "Maktablar uchun", "Schools"), hint: L("До 10 учителей", "10 tagacha oʻqituvchi", "Up to 10 teachers") },
    { href: "/teachers", label: L("Преподавателям", "Oʻqituvchilar uchun", "Teachers"), hint: L(`${num(weekly)} проверок в неделю бесплатно`, `Haftasiga ${num(weekly)} ta tekshiruv bepul`, `${num(weekly)} free checks a week`) },
    { href: "/business", label: L("Бизнесу", "Biznes uchun", "Business"), hint: L("Проверка текстов через API", "Matnlarni API orqali tekshirish", "Text checks through the API") },
  ];
  const nav = [
    { href: "/", label: L("Проверка", "Tekshiruv", "Check") },
    { href: "#solutions", label: L("Для кого", "Kimlar uchun", "Who it’s for") },
    { href: "/pricing", label: L("Цены", "Narxlar", "Pricing") },
    { href: "/api", label: "API" },
    { href: "/blog", label: L("Блог", "Blog", "Blog") },
  ];

  const active = (href: string) =>
    href === "/"
      ? pathname === "/" || pathname === "/antiplagiat" || pathname === "/deep"
      : href === "#solutions"
        ? solutions.some((x) => pathname.startsWith(x.href))
        : pathname.startsWith(href);

  const [solOpen, setSolOpen] = useState(false);
  useEffect(() => setSolOpen(false), [pathname]);
  const loginHref = pathname && pathname !== "/" && !pathname.startsWith("/login") ? `/login?next=${encodeURIComponent(pathname)}` : "/login";
  const itemCls = (on: boolean) =>
    `h-9 px-3 inline-flex items-center gap-1 rounded-[12px] text-sm font-medium transition-colors ${
      on ? "bg-gray-200 text-gray-900" : "text-gray-600 hover:text-gray-900 hover:bg-gray-200/60"
    }`;

  return (
    <header
      className={`sticky top-0 z-30 transition-colors duration-200 ${open ? "bg-canvas" : ""}`}
      style={
        open
          ? undefined
          : {
              // Наверху страницы шапка без фона, при прокрутке фон и блюр появляются плавно
              backgroundColor: `rgb(var(--canvas) / ${0.9 * scrollP})`,
              backdropFilter: scrollP > 0 ? `blur(${12 * scrollP}px)` : undefined,
              WebkitBackdropFilter: scrollP > 0 ? `blur(${12 * scrollP}px)` : undefined,
            }
      }
    >
      <div className="max-w-6xl mx-auto h-14 px-4 flex lg:grid lg:grid-cols-[1fr_auto_1fr] items-center gap-6">
        <Link href="/" aria-label="Markly" className="shrink-0 justify-self-start">
          <Logo className="h-7" />
        </Link>
        <nav className="hidden lg:flex items-center gap-1">
          {nav.map((n) =>
            n.href === "#solutions" ? (
              <div
                key={n.href}
                className="relative"
                onMouseEnter={() => setSolOpen(true)}
                onMouseLeave={() => setSolOpen(false)}
                onKeyDown={(e) => e.key === "Escape" && setSolOpen(false)}
              >
                <button type="button" aria-expanded={solOpen} aria-haspopup="menu" onClick={() => setSolOpen(!solOpen)} className={itemCls(active(n.href))}>
                  {n.label}
                  <Icon name="chevron" className={`!w-3.5 !h-3.5 transition-transform ${solOpen ? "rotate-180" : ""}`} />
                </button>
                {solOpen && (
                  <div role="menu" className="absolute left-0 top-full pt-1.5 z-40">
                    <div className="w-[280px] p-1.5 bg-surface rounded-2xl shadow-[0_0_0_1px_rgba(24,24,27,0.05),0_8px_24px_rgba(24,24,27,0.10)]">
                      {solutions.map((x) => (
                        <Link
                          key={x.href}
                          href={x.href}
                          role="menuitem"
                          aria-current={pathname.startsWith(x.href) ? "page" : undefined}
                          className={`block px-3 py-2 rounded-[10px] transition-colors ${pathname.startsWith(x.href) ? "bg-gray-100" : "hover:bg-gray-100"}`}
                        >
                          <span className="block text-sm font-medium text-gray-900">{x.label}</span>
                          <span className="block mt-0.5 text-xs text-gray-500">{x.hint}</span>
                        </Link>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <Link key={n.href} href={n.href} aria-current={active(n.href) ? "page" : undefined} className={itemCls(active(n.href))}>
                {n.label}
              </Link>
            ),
          )}
        </nav>
        <div className="ml-auto justify-self-end flex items-center gap-2">
          <LangSwitch className="hidden sm:block" />
          {user ? (
            <Link href={homeFor(user)} className="btn btn-primary">
              {L("Кабинет", "Kabinet", "Dashboard")}
            </Link>
          ) : (
            <Link href={loginHref} className="btn btn-primary">
              {L("Войти", "Kirish", "Sign in")}
            </Link>
          )}
          <button
            type="button"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            aria-label={L("Меню", "Menyu", "Menu")}
            className="lg:hidden p-2 -mr-2 text-gray-700"
          >
            <Icon name={open ? "close" : "menu"} />
          </button>
        </div>
      </div>
      {open && (
        <div className="lg:hidden border-t bg-canvas px-4 pb-4">
          <nav className="py-2 grid">
            {nav.map((n) =>
              n.href === "#solutions" ? (
                <div key={n.href}>
                  <p className="h-10 flex items-center text-base text-gray-500">{n.label}</p>
                  <div className="grid pl-3 border-l ml-1">
                    {solutions.map((x) => (
                      <Link key={x.href} href={x.href} className="block py-2">
                        <span className={`block text-base ${pathname.startsWith(x.href) ? "font-semibold" : "text-gray-700"}`}>{x.label}</span>
                        <span className="block text-sm text-gray-500">{x.hint}</span>
                      </Link>
                    ))}
                  </div>
                </div>
              ) : (
                <Link key={n.href} href={n.href} className={`h-10 flex items-center text-base ${active(n.href) ? "font-semibold" : "text-gray-700"}`}>
                  {n.label}
                </Link>
              ),
            )}
          </nav>
          <div className="sm:hidden flex gap-2">
            <LangSwitch className="flex-1" />
          </div>
        </div>
      )}
    </header>
  );
}

export function SiteFooter() {
  const { L } = useT();
  const cols = [
    {
      title: L("Продукт", "Mahsulot", "Product"),
      links: [
        ["/", L("Детектор ИИ", "SI detektori", "AI detector")],
        ["/antiplagiat", L("Антиплагиат", "Antiplagiat", "Plagiarism check")],
        ["/pricing", L("Цены", "Narxlar", "Pricing")],
        ["/api", "API"],
      ],
    },
    {
      title: L("Для кого", "Kimlar uchun", "Who it’s for"),
      links: [
        ["/universities", L("Вузам", "OTMlar uchun", "Universities")],
        ["/schools", L("Школам", "Maktablar uchun", "Schools")],
        ["/teachers", L("Преподавателям", "Oʻqituvchilar uchun", "Teachers")],
        ["/business", L("Бизнесу", "Biznes uchun", "Business")],
      ],
    },
    {
      title: "Markly",
      links: [
        ["/about", L("О нас", "Biz haqimizda", "About")],
        ["/blog", L("Блог", "Blog", "Blog")],
        ["/contacts", L("Контакты", "Aloqa", "Contacts")],
      ],
    },
    {
      title: L("Документы", "Hujjatlar", "Legal"),
      links: [
        ["/terms", L("Оферта и условия", "Oferta va shartlar", "Terms of use")],
        ["/privacy", L("Конфиденциальность", "Maxfiylik", "Privacy")],
      ],
    },
  ];
  const contacts: [string, string, string][] = [
    ["Telegram", `@${CONTACTS.telegram}`, contactLinks.telegram],
    ["Instagram", `@${CONTACTS.instagram}`, contactLinks.instagram],
    [L("Телефон", "Telefon", "Phone"), CONTACTS.phone, contactLinks.phone],
    ["Email", CONTACTS.email, contactLinks.email],
  ];
  return (
    <footer className="bg-[#17181b] text-gray-300 overflow-hidden">
      <div className="max-w-6xl mx-auto px-4 pt-14 md:pt-20 grid gap-10 md:grid-cols-[1.3fr_2fr]">
        <div className="space-y-4">
          <Link href="/" aria-label="Markly" className="inline-block">
            <Logo className="h-8 invert" />
          </Link>
          <p className="text-[22px] md:text-[26px] leading-tight font-medium tracking-[-0.04em] text-white max-w-sm">
            {L(
              "Проверка работ на ИИ и плагиат",
              "Ishlarni SI va plagiatga tekshirish",
              "AI and plagiarism checks for student work",
            )}
          </p>
          <p className="text-sm text-gray-400 max-w-xs">
            {L("На узбекском, русском и английском.", "Oʻzbek, rus va ingliz tillarida.", "In Uzbek, Russian and English.")}
          </p>
          <ul className="space-y-1.5 pt-1">
            {contacts.map(([label, value, href]) => (
              <li key={label} className="text-sm">
                <span className="text-gray-500 inline-block w-20">{label}</span>
                <a href={href} target={href.startsWith("http") ? "_blank" : undefined} rel="noreferrer" className="text-gray-300 hover:text-white transition-colors">
                  {value}
                </a>
              </li>
            ))}
          </ul>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-8">
          {cols.map((c) => (
            <div key={c.title}>
              <p className="font-pixel text-xs text-gray-500 mb-4">{c.title}</p>
              <ul className="space-y-2.5">
                {c.links.map(([href, label]) => (
                  <li key={href}>
                    <Link href={href} className="text-sm text-gray-300 hover:text-white transition-colors">
                      {label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
      <div className="max-w-6xl mx-auto px-4 mt-14 md:mt-20 flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500">
        <span>© {new Date().getFullYear()} Markly</span>
      </div>
      <div aria-hidden className="footer-wordmark select-none pointer-events-none">Markly</div>
    </footer>
  );
}

export function Section({ id, children, className = "" }: { id?: string; children: React.ReactNode; className?: string }) {
  return (
    <section id={id} className={`max-w-6xl mx-auto px-4 py-14 md:py-20 ${className}`}>
      {children}
    </section>
  );
}

export function SectionHead({ title, lead }: { title: React.ReactNode; lead?: React.ReactNode }) {
  return (
    <div className="max-w-2xl mx-auto mb-8 md:mb-10 text-center">
      <h2 className="text-[26px] md:text-[32px] leading-[1.15] font-medium tracking-[-0.04em]">{title}</h2>
      {lead && <p className="mt-3 text-base text-gray-600">{lead}</p>}
    </div>
  );
}

export function PageHero({ title, lead, children }: { title: React.ReactNode; lead?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="max-w-6xl mx-auto px-4 pt-12 md:pt-16 pb-4 text-center">
      <h1 className="text-[32px] md:text-[44px] leading-[1.1] font-medium tracking-[-0.04em] max-w-3xl mx-auto">{title}</h1>
      {lead && <p className="mt-4 text-base md:text-lg text-gray-600 max-w-2xl mx-auto">{lead}</p>}
      {children && <div className="mt-6 flex flex-wrap justify-center gap-2">{children}</div>}
    </div>
  );
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`bg-surface rounded-[20px] ${className}`}>{children}</div>;
}

export function Prose({ children }: { children: React.ReactNode }) {
  return (
    <div className="max-w-3xl space-y-4 text-base leading-7 text-gray-700 [&_h2]:text-[22px] [&_h2]:leading-tight [&_h2]:font-medium [&_h2]:tracking-[-0.03em] [&_h2]:text-gray-900 [&_h2]:pt-4 [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:space-y-1.5">
      {children}
    </div>
  );
}

export function BlogCard({ post, dark = false }: { post: Post; dark?: boolean }) {
  const { L, lang, date } = useT();
  return (
    <Link
      href={`/blog/${post.slug}`}
      className={`group flex flex-col p-2 rounded-[20px] transition-[box-shadow,background-color] ${dark ? "bg-[#17181b] text-white" : "bg-surface hover:shadow-[0_8px_32px_rgba(24,24,27,0.08)]"}`}
    >
      <div className={`relative aspect-[16/10] rounded-[14px] overflow-hidden grid place-items-center ${dark ? "bg-white/[0.06]" : "bg-gray-100"}`}>
        <span className={`h-6 px-2.5 inline-flex items-center rounded-full text-xs font-medium absolute top-3 left-3 ${dark ? "bg-surface text-gray-900" : "bg-surface text-gray-700"}`}>
          {post.category[lang]}
        </span>
        <span aria-hidden className={`font-pixel text-[56px] md:text-[64px] leading-none tracking-tight transition-transform duration-300 group-hover:scale-105 ${dark ? "text-white/80" : "text-gray-300"}`}>
          {post.cover}
        </span>
      </div>
      <div className="px-3 pt-4 pb-3 flex flex-col flex-1">
        <p className="text-[17px] leading-snug font-medium tracking-[-0.02em]">{post.title[lang]}</p>
        <p className={`mt-2 text-sm leading-6 flex-1 ${dark ? "text-gray-400" : "text-gray-600"}`}>{post.excerpt[lang]}</p>
        <p className={`mt-4 text-xs tabular ${dark ? "text-gray-500" : "text-gray-500"}`}>
          {date(post.date, { day: "numeric", month: "long" })} · {post.minutes} {L("мин", "daq", "min")}
        </p>
      </div>
    </Link>
  );
}
