"use client";

import { useEffect, useState } from "react";

// Тема сайта: класс .dark на <html> + cookie, чтобы сервер отдавал нужную тему без мигания
export type Theme = "light" | "dark";

function current(): Theme {
  return document.documentElement.classList.contains("dark") ? "dark" : "light";
}

export function setTheme(t: Theme) {
  document.documentElement.classList.toggle("dark", t === "dark");
  document.cookie = `theme=${t}; path=/; max-age=31536000; samesite=lax`;
  window.dispatchEvent(new Event("markly-theme"));
}

export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, set] = useState<Theme>("light");
  useEffect(() => {
    const update = () => set(current());
    update();
    window.addEventListener("markly-theme", update);
    return () => window.removeEventListener("markly-theme", update);
  }, []);
  return [theme, setTheme];
}
