#!/usr/bin/env python3
"""
MT-wash аугментация ИИ-текстов (SPEC §4): прогон через переводные цепочки.

Финальный язык только ru / uz-Latn. Пивот может быть en/zh/ru/uz.
Результат → data/ai_v2/wash-<chain>/<lang_folder>/*.txt (+ .meta.json).
make_dataset_v2 читает их как отдельный generator=wash-*.

Пример:
  python wash_ai.py --ai data/ai_v2 --per-lang 800 --chains all
  python wash_ai.py --ai data/ai_v2 --per-lang 200 --langs uz-Latn --chains uz-en-uz
"""
from __future__ import annotations

import argparse
import json
import os
import random
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import certifi

random.seed(42)
_SSL = ssl.create_default_context(cafile=certifi.where())

LANG_FOLDER = {"ru": "ru", "uz-Latn": "uz_latin"}
FOLDER_LANG = {"ru": "ru", "uz_latin": "uz-Latn"}
GTX_NAME = {
    "uz": "Uzbek (Latin)",
    "en": "English",
    "ru": "Russian",
    "zh-CN": "Chinese",
}

# (name, [lang codes for Google gtx], final Markly lang)
CHAINS: dict[str, tuple[list[str], str]] = {
    "uz-en-uz": (["uz", "en", "uz"], "uz-Latn"),
    "uz-ru-uz": (["uz", "ru", "uz"], "uz-Latn"),
    "uz-zh-uz": (["uz", "zh-CN", "uz"], "uz-Latn"),
    "ru-en-ru": (["ru", "en", "ru"], "ru"),
    "ru-uz-ru": (["ru", "uz", "ru"], "ru"),
    "ru-zh-ru": (["ru", "zh-CN", "ru"], "ru"),
}


def _load_dotenv() -> None:
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _gtx(text: str, src: str, tgt: str, timeout: float = 30.0) -> str:
    """Google Translate unofficial endpoint (client=gtx)."""
    q = urllib.parse.urlencode(
        {"client": "gtx", "sl": src, "tl": tgt, "dt": "t", "q": text}
    )
    url = f"https://translate.googleapis.com/translate_a/single?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 MarklyWash/1.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    # data[0] = [[translated, original, ...], ...]
    parts = []
    for chunk in data[0] or []:
        if chunk and chunk[0]:
            parts.append(chunk[0])
    return "".join(parts).strip()


def _openrouter_translate(text: str, src: str, tgt: str, timeout: float = 90.0) -> str:
    key = os.environ.get("OPENROUTER_API_KEY") or ""
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY missing")
    src_n = GTX_NAME.get(src, src)
    tgt_n = GTX_NAME.get(tgt, tgt)
    payload = {
        "model": os.environ.get("WASH_OPENROUTER_MODEL", "google/gemini-2.5-flash-lite"),
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    f"Translate the user text from {src_n} to {tgt_n}. "
                    "Return only the translation, no quotes or commentary."
                ),
            },
            {"role": "user", "content": text},
        ],
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://markly.study",
            "X-Title": "MarklyWash",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data["choices"][0]["message"]["content"] or "").strip()


def _translate_hop(text: str, src: str, tgt: str, backend: str) -> str:
    if backend == "openrouter":
        return _openrouter_translate(text, src, tgt)
    if backend == "gtx":
        return _gtx(text, src, tgt)
    # auto: gtx first, openrouter on 429
    try:
        return _gtx(text, src, tgt)
    except Exception as exc:
        if "429" not in str(exc) and "Too Many" not in str(exc):
            raise
        print(f"      gtx 429 → openrouter {src}->{tgt}", flush=True)
        return _openrouter_translate(text, src, tgt)


def _translate_chain(text: str, codes: list[str], sleep: float, backend: str) -> str:
    cur = text
    for i in range(len(codes) - 1):
        src, tgt = codes[i], codes[i + 1]
        for attempt in range(5):
            try:
                cur = _translate_hop(cur, src, tgt, backend)
                break
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, IndexError, RuntimeError, KeyError) as exc:
                wait = sleep * (attempt + 1) * 4
                if "429" in str(exc):
                    wait = max(wait, 10.0 * (attempt + 1))
                print(f"      retry {src}->{tgt}: {exc} sleep={wait:.1f}s", flush=True)
                time.sleep(wait)
        else:
            raise RuntimeError(f"translate failed {src}->{tgt}")
        time.sleep(sleep)
    return cur


def _collect_sources(ai_dir: Path, lang: str, limit: int) -> list[tuple[str, Path]]:
    """Список (generator, path) исходных AI .txt без wash-*."""
    folder = LANG_FOLDER[lang]
    items: list[tuple[str, Path]] = []
    for gen_dir in sorted(p for p in ai_dir.iterdir() if p.is_dir()):
        if gen_dir.name.startswith("wash-"):
            continue
        lang_dir = gen_dir / folder
        if not lang_dir.is_dir():
            continue
        for path in sorted(lang_dir.glob("*.txt")):
            if path.name.startswith("w_"):
                continue
            items.append((gen_dir.name, path))
    random.shuffle(items)
    return items[:limit]


def _wash_one(
    src_path: Path,
    generator: str,
    chain_name: str,
    codes: list[str],
    out_dir: Path,
    sleep: float,
    backend: str,
) -> bool:
    stem = f"{generator}_{src_path.stem}"
    out_txt = out_dir / f"{stem}.txt"
    out_meta = out_dir / f"{stem}.meta.json"
    if out_txt.is_file() and out_txt.stat().st_size > 40:
        return False  # already done
    text = src_path.read_text(encoding="utf-8").strip()
    if len(text.split()) < 40:
        return False
    # Google gtx ~5k chars safe
    chunk = text if len(text) < 4500 else " ".join(text.split()[:700])
    washed = _translate_chain(chunk, codes, sleep, backend)
    if len(washed.split()) < 30:
        print(f"      skip short result {stem}")
        return False
    out_txt.write_text(washed + "\n", encoding="utf-8")
    meta = {
        "source_generator": generator,
        "source_file": str(src_path),
        "attack": "mt_wash",
        "chain": chain_name,
        "codes": codes,
        "backend": backend,
        "label": 1,
    }
    out_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description="MT-wash AI texts for detector training")
    ap.add_argument("--ai", default="data/ai_v2")
    ap.add_argument("--per-lang", type=int, default=800, help="исходников на язык (на все цепочки)")
    ap.add_argument("--per-chain", type=int, default=0, help="если >0 — лимит на цепочку вместо деления")
    ap.add_argument("--langs", nargs="+", default=["ru", "uz-Latn"])
    ap.add_argument(
        "--chains",
        default="all",
        help="all | comma list: uz-en-uz,uz-ru-uz,uz-zh-uz,ru-en-ru,ru-uz-ru,ru-zh-ru",
    )
    ap.add_argument("--sleep", type=float, default=0.35, help="пауза между hop перевода")
    ap.add_argument(
        "--backend",
        choices=("auto", "gtx", "openrouter"),
        default="auto",
        help="auto: gtx, при 429 — OpenRouter",
    )
    args = ap.parse_args()
    _load_dotenv()

    ai_dir = Path(args.ai)
    if not ai_dir.is_dir():
        raise SystemExit(f"Нет {ai_dir}")
    if args.backend in ("auto", "openrouter") and not os.environ.get("OPENROUTER_API_KEY"):
        if args.backend == "openrouter":
            raise SystemExit("Нужен OPENROUTER_API_KEY в backend/ml/.env")
        print("WARN: OPENROUTER_API_KEY нет — auto упадёт на чистый gtx", flush=True)

    if args.chains.strip() == "all":
        chain_names = list(CHAINS.keys())
    else:
        chain_names = [c.strip() for c in args.chains.split(",") if c.strip()]
        for c in chain_names:
            if c not in CHAINS:
                raise SystemExit(f"Unknown chain {c}; known={list(CHAINS)}")

    # фильтр цепочек по целевому языку
    wanted_langs = set(args.langs)
    selected = [(n, CHAINS[n]) for n in chain_names if CHAINS[n][1] in wanted_langs]
    if not selected:
        raise SystemExit("Нет цепочек под выбранные языки")

    print(f"Wash → {ai_dir}")
    print(
        f"chains={[n for n,_ in selected]} langs={sorted(wanted_langs)} "
        f"per_lang={args.per_lang} backend={args.backend}",
        flush=True,
    )

    total_new = 0
    for lang in sorted(wanted_langs):
        lang_chains = [(n, codes) for n, (codes, fl) in selected if fl == lang]
        if not lang_chains:
            continue
        n_per = args.per_chain or max(50, args.per_lang // max(1, len(lang_chains)))
        sources = _collect_sources(ai_dir, lang, n_per * len(lang_chains))
        print(f"\n=== {lang}: {len(sources)} sources, {len(lang_chains)} chains × ~{n_per}")
        # round-robin источники по цепочкам
        idx = 0
        for chain_name, codes in lang_chains:
            out_dir = ai_dir / f"wash-{chain_name}" / LANG_FOLDER[lang]
            out_dir.mkdir(parents=True, exist_ok=True)
            done = sum(1 for _ in out_dir.glob("*.txt"))
            need = max(0, n_per - done)
            print(f"  {chain_name}: have={done} need={need} → {out_dir}")
            made = 0
            while made < need and idx < len(sources):
                gen, path = sources[idx]
                idx += 1
                try:
                    if _wash_one(path, gen, chain_name, codes, out_dir, args.sleep, args.backend):
                        made += 1
                        total_new += 1
                        if made % 10 == 0:
                            print(f"    +{made}/{need}", flush=True)
                except Exception as exc:  # noqa: BLE001
                    print(f"    fail {path.name}: {exc}", flush=True)
                    time.sleep(2)
            print(f"  {chain_name}: newly={made}")

    print(f"\nГотово. new={total_new}")
    print("Дальше: python make_dataset_v3.py --human data/human --ai data/ai_v2 --out data/v4 --per-lang 4000")


if __name__ == "__main__":
    main()
