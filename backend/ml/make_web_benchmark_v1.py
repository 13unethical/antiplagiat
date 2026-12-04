#!/usr/bin/env python3
"""Собрать эталон web_benchmark_v1: 40 работ с известными веб-вставками.

Основа — человеческие тексты из ml/data/human.
В каждую работу вставляются 3–6 фрагментов с реальных страниц:
  exact | paraphrase | number_paraphrase; половина работ — со сносками URL.

Выход: backend/ml/data/web_benchmark_v1/
  sources/*.json   — скачанные источники
  works/work_XX.txt
  ground_truth.json
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
HUMAN = ROOT / "ml" / "data" / "human"
OUT = ROOT / "ml" / "data" / "web_benchmark_v1"
sys.path.insert(0, str(ROOT))

SEED_URLS = [
    # Узбекистан
    "https://anhor.uz/ru/news/kredit-maliy-biznes-uzbekistan-2030",
    "https://cbu.uz/ru/statistics/bankstats/3326242/",
    "https://stat.uz/img/press-relizlar/kb_ru_p93241.pdf",
    "https://stat.uz/ru/ofitsialnaya-statistika/small-business-and-entrepreneurship",
    "https://lex.uz/docs/5737005",
    "https://gov.uz/ru/news/view/52345",
    "https://uza.uz/posts/721699",
    "https://kun.uz/ru/news/2024/01/15/ozbekistonda-kichik-biznes",
    "https://www.gazeta.uz/ru/2024/03/12/sme/",
    "https://daryo.uz/ru/2024/05/20/kreditlash",
    "https://sqb.uz/press-center/news-en/sqb-is-building-a-digital-bank-for-small-businesses/",
    "https://www.spot.uz/ru/2023/02/10/business-categories/",
    # ziyonet / образование
    "https://ziyonet.uz/",
    "https://library.ziyonet.uz/",
    # русские реферативные / научные
    "https://cyberleninka.ru/article/n/kreditovanie-malogo-biznesa",
    "https://cyberleninka.ru/article/n/the-practice-of-small-business-financing-in-uzbekistan",
    "https://www.cbr.ru/analytics/finstab/ofs/",
    "https://ru.wikipedia.org/wiki/Малое_и_среднее_предпринимательство",
]

SYNONYMS = [
    ("является", "представляет собой"),
    ("составляет", "равняется"),
    ("согласно", "по данным"),
    ("данные", "сведения"),
    ("рост", "увеличение"),
    ("снижение", "уменьшение"),
    ("банк", "кредитная организация"),
    ("предприятий", "компаний"),
    ("года", "г."),
    ("процентов", "%"),
    ("также", "кроме того"),
    ("однако", "тем не менее"),
]


def fetch_text(url: str) -> str | None:
    try:
        from app.services.web_search import _fetch_text
        return _fetch_text(url)
    except Exception as exc:
        print(f"  fetch fail {url}: {exc}")
        return None


def split_sents(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    out = []
    for p in parts:
        p = " ".join(p.split()).strip()
        if 60 <= len(p) <= 400 and re.search(r"[А-Яа-яA-Za-z]{4}", p):
            out.append(p)
    return out


def has_number(s: str) -> bool:
    return bool(re.search(r"\d", s))


def paraphrase(s: str) -> str:
    out = s
    for a, b in SYNONYMS:
        if a in out.lower():
            # case-insensitive replace first occurrence
            out = re.sub(re.escape(a), b, out, count=1, flags=re.I)
            break
    # лёгкая перестановка хвоста
    chunks = out.split(", ")
    if len(chunks) >= 3:
        chunks[1], chunks[2] = chunks[2], chunks[1]
        out = ", ".join(chunks)
    if out == s:
        out = "Как отмечается, " + s[0].lower() + s[1:] if s else s
    return out


def number_paraphrase(s: str) -> str:
    """Сохраняет все числа, меняет оболочку."""
    nums = re.findall(r"\d+(?:[.,]\d+)?\s*%?", s)
    base = paraphrase(s)
    # если числа потерялись — вернём исходник с префиксом
    for n in nums:
        if n.strip() and n not in base:
            base = f"По актуальным оценкам ({', '.join(nums[:4])}): " + paraphrase(
                re.sub(r"\d+(?:[.,]\d+)?\s*%?", "…", s)
            )
            # вставим числа обратно явно
            base = base.replace("…", nums[0] if nums else "…", 1)
            break
    return base


def load_bases(n: int = 40) -> list[tuple[str, str, str]]:
    """[(id, lang, text), ...]"""
    man = [json.loads(l) for l in HUMAN.joinpath("manifest.jsonl").read_text().splitlines() if l.strip()]
    # длинные человеческие, не wiki-stub
    cand = [m for m in man if m.get("words", 0) >= 800 and m.get("bucket") in ("ru", "uz_latin", "uz_cyrillic")]
    random.Random(42).shuffle(cand)
    out = []
    for m in cand:
        path = HUMAN / m["file"]
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").strip()
        if len(text) < 1500:
            continue
        # обрежем очень длинные для скорости бенчмарка (~3–6k слов достаточно)
        words = text.split()
        if len(words) > 2500:
            text = " ".join(words[:2500])
        out.append((m["file"].replace("/", "_").replace(".txt", ""), m["bucket"], text))
        if len(out) >= n:
            break
    return out


def host_of(url: str) -> str:
    h = (urlparse(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def main() -> int:
    random.seed(42)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sources").mkdir(exist_ok=True)
    (OUT / "works").mkdir(exist_ok=True)

    print("Fetching seed sources…")
    sources: list[dict] = []
    for url in SEED_URLS:
        cache = OUT / "sources" / (re.sub(r"[^a-zA-Z0-9]+", "_", host_of(url) + "_" + url[-40:])[:80] + ".json")
        if cache.exists():
            rec = json.loads(cache.read_text(encoding="utf-8"))
            if rec.get("text"):
                sources.append(rec)
                print(f"  cache {host_of(url)}")
                continue
        print(f"  fetch {url}")
        text = fetch_text(url)
        time.sleep(0.4)
        sents = split_sents(text or "")
        # предпочитаем предложения с цифрами
        sents.sort(key=lambda s: (0 if has_number(s) else 1, -len(s)))
        rec = {
            "url": url,
            "host": host_of(url),
            "ok": bool(sents),
            "sentences": sents[:12],
            "text": (text or "")[:20000],
        }
        cache.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        if sents:
            sources.append(rec)

    usable = [s for s in sources if s["sentences"]]
    print(f"usable sources: {len(usable)}/{len(SEED_URLS)}")
    if len(usable) < 8:
        print("Too few sources fetched; abort")
        return 1

    bases = load_bases(40)
    print(f"base texts: {len(bases)}")
    assert len(bases) == 40

    kinds_cycle = ["exact", "paraphrase", "number_paraphrase"]
    ground = {"version": "web_benchmark_v1", "works": []}

    for i, (wid, lang, base) in enumerate(bases):
        n_ins = 3 + (i % 4)  # 3..6
        with_footnotes = i % 2 == 0
        # берём источники с ротацией
        picks = [usable[(i * 3 + k) % len(usable)] for k in range(n_ins)]
        insertions = []
        blocks = []
        for j, src in enumerate(picks):
            kind = kinds_cycle[j % 3]
            # для number_paraphrase нужен фрагмент с цифрами
            pool = src["sentences"]
            if kind == "number_paraphrase":
                numbered = [s for s in pool if has_number(s)]
                frag = numbered[j % len(numbered)] if numbered else pool[j % len(pool)]
                inserted = number_paraphrase(frag)
            elif kind == "paraphrase":
                frag = pool[j % len(pool)]
                inserted = paraphrase(frag)
            else:
                frag = pool[j % len(pool)]
                inserted = frag
            note = ""
            if with_footnotes:
                note = f" [1] URL: {src['url']}"
            block = inserted + note
            blocks.append(block)
            insertions.append({
                "kind": kind,
                "source_url": src["url"],
                "source_host": src["host"],
                "original_fragment": frag,
                "inserted_text": inserted,
                "with_footnote": with_footnotes,
            })

        # вставляем блоки равномерно в базовый текст
        paras = [p for p in re.split(r"\n+", base) if p.strip()]
        if len(paras) < 4:
            paras = [base]
        step = max(1, len(paras) // (len(blocks) + 1))
        out_paras = []
        bi = 0
        for pi, para in enumerate(paras):
            out_paras.append(para)
            if bi < len(blocks) and (pi + 1) % step == 0:
                out_paras.append(blocks[bi])
                bi += 1
        while bi < len(blocks):
            out_paras.append(blocks[bi])
            bi += 1
        work_text = "\n\n".join(out_paras)
        if with_footnotes:
            work_text += "\n\nСписок литературы\n" + "\n".join(
                f"{k+1}. {ins['source_url']}" for k, ins in enumerate(insertions)
            )

        fname = f"work_{i:02d}.txt"
        (OUT / "works" / fname).write_text(work_text, encoding="utf-8")
        ground["works"].append({
            "id": f"work_{i:02d}",
            "file": f"works/{fname}",
            "base_id": wid,
            "lang": lang,
            "with_footnotes": with_footnotes,
            "n_insertions": n_ins,
            "expected_hosts": sorted({ins["source_host"] for ins in insertions}),
            "insertions": insertions,
        })

    (OUT / "ground_truth.json").write_text(
        json.dumps(ground, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    hosts = {}
    for w in ground["works"]:
        for h in w["expected_hosts"]:
            hosts[h] = hosts.get(h, 0) + 1
    print("done. works=40 hosts:", hosts)
    print("out:", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
