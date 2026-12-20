#!/usr/bin/env python3
"""Собрать 150–200 до-2022 научных текстов uz/ru из открытых архивов (stdlib+httpx)."""
from __future__ import annotations

import argparse
import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import httpx

UA = "MarklyCalib/1.0 (+https://markly.uz; research calibration)"

INLIBRARY_ISSUES = [
    "https://inlibrary.uz/index.php/archive/issue/view/307",
    "https://inlibrary.uz/index.php/archive/issue/view/301",
    "https://inlibrary.uz/index.php/archive/issue/view/300",
    "https://inlibrary.uz/index.php/archive/issue/view/299",
    "https://inlibrary.uz/index.php/archive/issue/view/298",
    "https://inlibrary.uz/index.php/archive/issue/view/297",
]

CYBER_JOURNALS = [
    "https://cyberleninka.ru/journal/n/innovatsion-tehnologiyalar",
    "https://cyberleninka.ru/journal/n/xxi-vek-voprosy-nauki-i-obrazovaniya",
]


class _LinkCollector(HTMLParser):
    def __init__(self, must_contain: str):
        super().__init__()
        self.must = must_contain
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if href and self.must in href:
            self._href = href
            self._buf = []

    def handle_data(self, data):
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            title = " ".join("".join(self._buf).split())
            self.links.append((self._href, title))
            self._href = None
            self._buf = []


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header"}

    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._skip:
            return
        t = data.strip()
        if t:
            self.parts.append(t)


def _visible_text(html: str) -> str:
    p = _TextExtractor()
    try:
        p.feed(html)
    except Exception:
        return re.sub(r"<[^>]+>", " ", html)
    return "\n".join(p.parts)


def _detect_lang(text: str) -> str:
    cyr = sum(1 for c in text if "а" <= c.lower() <= "я" or c.lower() in "ёўқғҳ")
    lat = sum(1 for c in text if "a" <= c.lower() <= "z")
    return "ru" if cyr > lat * 1.2 else "uz-Latn"


def _year_month(*parts: str) -> tuple[int, int]:
    blob = " ".join(p for p in parts if p)
    m = re.search(r"\b(19\d{2}|20[01]\d|2022)\b", blob)
    year = int(m.group(1)) if m else 0
    return year, 1


def _ok_year(y: int, month: int = 1) -> bool:
    if not y or y > 2022:
        return False
    if y == 2022 and month >= 11:
        return False
    return True


def fetch(client: httpx.Client, url: str) -> str:
    r = client.get(url, follow_redirects=True, timeout=45.0)
    r.raise_for_status()
    return r.text


def article_links(html: str, base: str, must: str) -> list[tuple[str, str]]:
    c = _LinkCollector(must)
    try:
        c.feed(html)
    except Exception:
        return []
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, title in c.links:
        url = urljoin(base, href)
        if url in seen or len(title) < 10:
            continue
        seen.add(url)
        out.append((url, title))
    return out


def harvest_article(client: httpx.Client, url: str, title: str, fallback_year: int) -> dict | None:
    try:
        html = fetch(client, url)
    except Exception:
        return None
    text = _visible_text(html)
    # убрать навигацию: берём середину
    words = text.split()
    if len(words) < 100:
        return None
    # обрезать шапку/подвал
    core = " ".join(words[40 : min(len(words), 3500)])
    if len(core.split()) < 80:
        core = " ".join(words[:3500])
    y, m = _year_month(title, text[:800], str(fallback_year))
    y = y or fallback_year
    if not _ok_year(y, m):
        return None
    return {
        "id": f"art-{abs(hash(url)) % 10**10}",
        "lang": _detect_lang(core),
        "year": y,
        "month": m,
        "title": title[:200] or url,
        "text": core[:50000],
        "source_url": url,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--target", type=int, default=180)
    args = ap.parse_args()

    rows: list[dict] = []
    seen: set[str] = set()
    with httpx.Client(headers={"User-Agent": UA}, http2=False) as client:
        for issue in INLIBRARY_ISSUES:
            if len(rows) >= args.target:
                break
            try:
                html = fetch(client, issue)
            except Exception as e:
                print("issue fail", issue, e)
                continue
            y, _ = _year_month(html[:1500], issue)
            links = article_links(html, issue, "/article/view/")
            print(f"issue {issue}: {len(links)} links year={y}")
            for url, title in links:
                if len(rows) >= args.target:
                    break
                if url in seen:
                    continue
                row = harvest_article(client, url, title, y or 2021)
                time.sleep(0.3)
                if not row:
                    continue
                seen.add(url)
                rows.append(row)
            print(f"  total={len(rows)}")

        for jurl in CYBER_JOURNALS:
            if len(rows) >= args.target:
                break
            try:
                html = fetch(client, jurl)
            except Exception as e:
                print("journal fail", jurl, e)
                continue
            links = article_links(html, jurl, "/article/n/")
            print(f"cyber {jurl}: {len(links)} links")
            for url, title in links:
                if len(rows) >= args.target:
                    break
                if url in seen:
                    continue
                row = harvest_article(client, url, title, 2020)
                time.sleep(0.35)
                if not row:
                    continue
                seen.add(url)
                rows.append(row)
            print(f"  total={len(rows)}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows[: args.target]:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {min(len(rows), args.target)} → {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
