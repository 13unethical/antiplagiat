"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { getUser, type AuthUser } from "@/lib/auth";
import { LangSwitch, useT } from "@/lib/i18n";
import { Icon, Logo } from "../(app)/ui";
import { homeFor } from "../login/auth-flow";
import { DEMO } from "@/lib/demo";

export function SiteHeader() {
  const { L } = useT();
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

  const nav = [
    { href: "/", label: L("Детектор ИИ", "SI detektori", "AI detector") },
    { href: "/antiplagiat", label: L("Антиплагиат", "Antiplagiat", "Plagiarism") },
    { href: "/pricing", label: L("Цены", "Narxlar", "Pricing") },
    { href: "/teachers", label: L("Преподавателям", "Oʻqituvchilarga", "For teachers") },
    { href: "/universities", label: L("Вузам и школам", "OTM va maktablarga", "For institutions") },
    { href: "/api", label: "API" },
    { href: "/blog", label: L("Блог", "Blog", "Blog") },
  ];

  const active = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));

  return (
    <header className="sticky top-0 z-30 bg-canvas/90 backdrop-blur border-b">
      <div className="max-w-6xl mx-auto h-14 px-4 flex items-center gap-6">
        <Link href="/" aria-label="Markly" className="shrink-0">
          <Logo className="h-7" />
        </Link>
        <nav className="hidden lg:flex items-center gap-1 flex-1">
          {nav.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              aria-current={active(n.href) ? "page" : undefined}
              className={`h-8 px-2.5 inline-flex items-center rounded-lg text-sm font-medium transition-colors ${
                active(n.href) ? "bg-[#e7e7ea] text-gray-900" : "text-gray-600 hover:text-gray-900 hover:bg-[#ededf0]"
              }`}
            >
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <LangSwitch className="hidden sm:grid w-[156px]" />
          {user ? (
            <Link href={homeFor(user)} className="btn btn-primary">
              {L("Кабинет", "Kabinet", "Dashboard")}
            </Link>
          ) : (
            <Link href="/login" className="btn btn-primary">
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
            {nav.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                className={`h-10 flex items-center text-base ${active(n.href) ? "font-semibold" : "text-gray-700"}`}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <LangSwitch className="sm:hidden w-full" />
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
        ["/teachers", L("Преподавателям", "Oʻqituvchilarga", "Teachers")],
        ["/universities", L("Вузам и школам", "OTM va maktablarga", "Universities and schools")],
        ["/register", L("Студентам", "Talabalarga", "Students")],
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
        ["/privacy", L("Конфиденциальность", "Maxfiylik", "Privacy")],
        ["/terms", L("Условия использования", "Foydalanish shartlari", "Terms of use")],
      ],
    },
  ];
  return (
    <footer className="border-t bg-white">
      <div className="max-w-6xl mx-auto px-4 py-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-[1.4fr_repeat(4,1fr)]">
        <div className="space-y-3">
          <Logo className="h-7" />
          <p className="text-sm text-gray-500 max-w-xs">
            {L(
              "Проверка работ на ИИ и плагиат на узбекском и русском языках.",
              "Ishlarni oʻzbek va rus tillarida SI va plagiatga tekshirish.",
              "AI and plagiarism checks for Uzbek and Russian texts.",
            )}
          </p>
        </div>
        {cols.map((c) => (
          <div key={c.title}>
            <p className="text-xs font-medium text-gray-500 mb-3">{c.title}</p>
            <ul className="space-y-2">
              {c.links.map(([href, label]) => (
                <li key={href}>
                  <Link href={href} className="text-sm text-gray-700 hover:text-gray-900">
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t">
        <p className="max-w-6xl mx-auto px-4 h-12 flex items-center text-xs text-gray-500">© {new Date().getFullYear()} Markly</p>
      </div>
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
    <div className="max-w-2xl mb-8 md:mb-10">
      <h2 className="text-[26px] md:text-[32px] leading-[1.15] font-semibold tracking-tight">{title}</h2>
      {lead && <p className="mt-3 text-base text-gray-600">{lead}</p>}
    </div>
  );
}

export function PageHero({ title, lead, children }: { title: React.ReactNode; lead?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="max-w-6xl mx-auto px-4 pt-12 md:pt-16 pb-4">
      <h1 className="text-[32px] md:text-[44px] leading-[1.1] font-semibold tracking-tight max-w-3xl">{title}</h1>
      {lead && <p className="mt-4 text-base md:text-lg text-gray-600 max-w-2xl">{lead}</p>}
      {children && <div className="mt-6 flex flex-wrap gap-2">{children}</div>}
    </div>
  );
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`bg-white border rounded-2xl ${className}`}>{children}</div>;
}

export function Prose({ children }: { children: React.ReactNode }) {
  return (
    <div className="max-w-3xl space-y-4 text-base text-gray-700 [&_h2]:text-xl [&_h2]:font-semibold [&_h2]:text-gray-900 [&_h2]:pt-4 [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:space-y-1.5">
      {children}
    </div>
  );
}
