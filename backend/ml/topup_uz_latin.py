#!/usr/bin/env python3
"""Добор human uz-Latn (Wikipedia / Wikisource / CyberLeninka) → Desktop/human_corpus."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import certifi

BASE = Path.home() / "Desktop" / "human_corpus"
_SSL = ssl.create_default_context(cafile=certifi.where())
DIRS = {"uz_latin": BASE / "uz_latin"}
TARGETS = {"uz_latin": 10000}
MANIFEST = BASE / "manifest.jsonl"

WIKI_HEADERS = {
    "User-Agent": "MarklyCorpusBot/1.0 (https://markly.study; contact@markly.study)"
}

UZ_LAT = re.compile(
    r"\b(va|uchun|bilan|hamda|bo['‘’]?lib|qilish|etish|asosiy|tizimi|haqida|davlat|ta['‘’]?lim)\b",
    re.I,
)

seen_hashes: set[str] = set()
counts = {k: 0 for k in DIRS}


def disk_ok() -> bool:
    return shutil.disk_usage(str(BASE)).free >= 2 * 1024**3


def load_existing() -> None:
    # Только uz_latin: полный обход ru (~30k) слишком долгий для добора.
    d = DIRS["uz_latin"]
    files = sorted(d.glob("*.txt")) if d.is_dir() else []
    counts["uz_latin"] = len(files)
    print(f"[START] hashing {len(files)} uz_latin…", flush=True)
    for i, f in enumerate(files, 1):
        t = f.read_text(encoding="utf-8", errors="ignore").strip()
        if t:
            seen_hashes.add(hashlib.sha256(t.encode("utf-8")).hexdigest())
        if i % 1000 == 0:
            print(f"  hashed {i}/{len(files)}", flush=True)
    print(f"[START] Existing counts: {counts}", flush=True)


def classify_uz(text: str) -> str | None:
    cyr = len(re.findall(r"[а-яА-ЯёЁўқғҳЎҚҒҲ]", text))
    lat = len(re.findall(r"[a-zA-Z]", text))
    if lat > cyr * 2 and len(UZ_LAT.findall(text)) >= 2:
        return "uz_latin"
    return None


def save_doc(bucket: str, text: str, meta: dict) -> bool:
    if counts[bucket] >= TARGETS[bucket]:
        return False
    clean = re.sub(r"\n{3,}", "\n\n", text).strip()
    words = len(clean.split())
    if words < 40:
        return False
    h = hashlib.sha256(clean.encode("utf-8")).hexdigest()
    if h in seen_hashes:
        return False
    seen_hashes.add(h)
    counts[bucket] += 1
    fname = f"{counts[bucket]:05d}.txt"
    (DIRS[bucket] / fname).write_text(clean + "\n", encoding="utf-8")
    rec = {"file": f"{bucket}/{fname}", "bucket": bucket, "words": words, **meta}
    with MANIFEST.open("a", encoding="utf-8") as mf:
        mf.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if counts[bucket] % 100 == 0:
        print(f"[COUNTS] {counts}", flush=True)
    return True


def clean_wikitext(raw: str) -> str:
    txt = re.sub(r"<ref[^>]*>.*?</ref>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<ref[^/]*/>", " ", txt, flags=re.I)
    txt = re.sub(r"\{\|.*?\|\}", " ", txt, flags=re.S)
    for _ in range(3):
        txt = re.sub(r"\{\{[^{}]*\}\}", " ", txt)
    txt = re.sub(r"\[\[(?:File|Image|Turkum|Category|Файл|Категория):[^\]]+\]\]", " ", txt, flags=re.I)
    txt = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", txt)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"={2,}[^=\n]+=+", "\n\n", txt)
    txt = re.sub(r"'{2,}", "", txt)
    paras = []
    for line in txt.splitlines():
        s = re.sub(r"\s+", " ", line).strip()
        if not s or s.startswith(("*", "#", "|", "!", ":")):
            continue
        if len(s.split()) >= 10:
            paras.append(s)
    return "\n\n".join(paras)


def _http_json(url: str, headers: dict, timeout: float = 20.0) -> dict:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as resp:
        return json.loads(resp.read().decode("utf-8"))


def collect_wiki_fast() -> None:
    cont = None
    while disk_ok() and counts["uz_latin"] < TARGETS["uz_latin"]:
        params = {
            "action": "query",
            "generator": "allpages",
            "gapnamespace": "0",
            "gaplimit": "50",
            "prop": "revisions",
            "rvprop": "content|timestamp",
            "rvslots": "main",
            "format": "json",
        }
        if cont:
            params["gapcontinue"] = cont
        url = "https://uz.wikisource.org/w/api.php?" + urllib.parse.urlencode(params)
        try:
            data = _http_json(url, WIKI_HEADERS)
        except Exception as e:
            print(f"[wikisource err] {e}", flush=True)
            break
        for pg in data.get("query", {}).get("pages", {}).values():
            revs = pg.get("revisions") or []
            if not revs:
                continue
            ts = revs[0].get("timestamp", "")
            if ts >= "2022-10-01T00:00:00Z":
                continue
            wikitext = revs[0].get("slots", {}).get("main", {}).get("*", "")
            if "#REDIRECT" in wikitext[:40].upper() or "#ЙЎНАЛТИРИШ" in wikitext[:40].upper():
                continue
            txt = clean_wikitext(wikitext)
            b = classify_uz(txt)
            if b:
                save_doc(b, txt, {"source": "uz.wikisource.org", "year": ts[:4], "title": pg.get("title", "")})
        cont = data.get("continue", {}).get("gapcontinue")
        if not cont:
            break
        time.sleep(0.25)

    wiki_queries = [
        "o'zbekiston", "tarixi", "adabiyot", "iqtisodiyot", "madaniyat", "jamiyat",
        "davlat", "milliy", "ilmiy", "ta'lim", "san'at", "falsafa", "huquq", "siyosat",
        "shahar", "tuman", "qishloq", "xalq", "fan", "asarlari", "hayoti", "qonun",
        "iqtisod", "pedagogika", "psixologiya", "biologiya", "kimyo", "fizika",
        "matematika", "geografiya", "sotsiologiya", "tilshunoslik",
        "universitet", "maktab", "talaba", "o'qituvchi", "fanlar", "texnika",
        "sanoat", "transport", "energetika", "ekologiya",
    ]
    # Полный обход uz.wikipedia (allpages) — больше покрытия, чем search-запросы
    print(f"[wiki-allpages] start have={counts['uz_latin']}", flush=True)
    cont = None
    pages_seen = 0
    while disk_ok() and counts["uz_latin"] < TARGETS["uz_latin"]:
        params = {
            "action": "query",
            "generator": "allpages",
            "gapnamespace": "0",
            "gaplimit": "50",
            "prop": "revisions",
            "rvprop": "content|timestamp",
            "rvslots": "main",
            "format": "json",
        }
        if cont:
            params["gapcontinue"] = cont
        url = "https://uz.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
        try:
            data = _http_json(url, WIKI_HEADERS)
        except Exception as e:
            print(f"[wiki-allpages err] {e}", flush=True)
            break
        for pg in data.get("query", {}).get("pages", {}).values():
            pages_seen += 1
            revs = pg.get("revisions") or []
            if not revs:
                continue
            ts = revs[0].get("timestamp", "")
            # Wikipedia uz-Latn сильно выросла после 2022 — берём до mid-2024
            if ts >= "2024-07-01T00:00:00Z":
                continue
            wikitext = revs[0].get("slots", {}).get("main", {}).get("*", "")
            if "#REDIRECT" in wikitext[:40].upper() or "#ЙЎНАЛТИРИШ" in wikitext[:40].upper():
                continue
            txt = clean_wikitext(wikitext)
            b = classify_uz(txt)
            if b:
                save_doc(b, txt, {"source": "uz.wikipedia.org", "year": ts[:4], "title": pg.get("title", "")})
        if pages_seen % 500 == 0:
            print(f"[wiki-allpages] scanned={pages_seen} have={counts['uz_latin']}", flush=True)
        cont = data.get("continue", {}).get("gapcontinue")
        if not cont:
            break
        time.sleep(0.2)
    print(f"[wiki-allpages] done scanned={pages_seen} have={counts['uz_latin']}", flush=True)

    print(f"[wiki] starting {len(wiki_queries)} queries, have={counts['uz_latin']}", flush=True)
    for qi, q in enumerate(wiki_queries):
        print(f"[wiki] query {qi+1}/{len(wiki_queries)}: {q} have={counts['uz_latin']}", flush=True)
        if not disk_ok() or counts["uz_latin"] >= TARGETS["uz_latin"]:
            break
        for offset in range(0, 3000, 50):
            if not disk_ok() or counts["uz_latin"] >= TARGETS["uz_latin"]:
                break
            params = {
                "action": "query",
                "generator": "search",
                "gsrsearch": q,
                "gsrnamespace": "0",
                "gsrlimit": "50",
                "gsroffset": str(offset),
                "prop": "revisions",
                "rvprop": "content|timestamp",
                "rvslots": "main",
                "format": "json",
            }
            url = "https://uz.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
            try:
                data = _http_json(url, WIKI_HEADERS)
            except Exception as exc:
                print(f"[wiki err] {q}@{offset}: {exc}", flush=True)
                time.sleep(1)
                break
            pages = data.get("query", {}).get("pages", {})
            if not pages:
                break
            for pg in pages.values():
                revs = pg.get("revisions") or []
                if not revs:
                    continue
                ts = revs[0].get("timestamp", "")
                if ts >= "2024-07-01T00:00:00Z":
                    continue
                wikitext = revs[0].get("slots", {}).get("main", {}).get("*", "")
                if "#REDIRECT" in wikitext[:40].upper() or "#ЙЎНАЛТИРИШ" in wikitext[:40].upper():
                    continue
                txt = clean_wikitext(wikitext)
                b = classify_uz(txt)
                if b:
                    save_doc(b, txt, {"source": "uz.wikipedia.org", "year": ts[:4], "title": pg.get("title", "")})
            time.sleep(0.2)


if __name__ == "__main__":
    try:
        DIRS["uz_latin"].mkdir(parents=True, exist_ok=True)
        load_existing()
        print("[phase] wikipedia/wikisource", flush=True)
        collect_wiki_fast()
        print(f"[DONE] Final counts: {counts}", flush=True)
    except Exception as exc:
        print(f"[FATAL] {type(exc).__name__}: {exc}", flush=True)
        raise
