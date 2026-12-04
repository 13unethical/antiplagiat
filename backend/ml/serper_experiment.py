#!/usr/bin/env python3
"""Тест Serper (Google) теми же запросами варианта (б), что и Brave.

Запуск НА ПРОДЕ (ключ SERPER_API_KEY читается из backend/.env, в чат/лог не попадает):
  cd /root/markly/backend && .venv/bin/python /tmp/serper_experiment.py \
      --queries /tmp/serper_queries.json --out /tmp/web_exp_serper.json
Вход: [{i, sentence, query}] — те же 40 запросов, что уходили в Brave.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from urllib.parse import urlparse

TARGETS = ["stat.uz", "cbu.uz", "anhor.uz", "sqb.uz", "api.ziyonet.uz", "euromoney.com"]


def load_key(env_path: str) -> str:
    for line in Path(env_path).read_text().splitlines():
        if line.startswith("SERPER_API_KEY="):
            v = line.split("=", 1)[1].strip().strip('"')
            if v:
                return v
    raise SystemExit("SERPER_API_KEY empty")


def host_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def target_of(url: str) -> str | None:
    h = host_of(url)
    for t in TARGETS:
        if h == t or h.endswith("." + t):
            return t
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--env", default="/root/markly/backend/.env")
    args = ap.parse_args()

    import httpx
    key = load_key(args.env)
    rows = json.loads(Path(args.queries).read_text(encoding="utf-8"))
    out_rows = []
    calls = 0
    for row in rows:
        q = row["query"]
        resp = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": key, "Content-Type": "application/json"},
            json={"q": q, "num": 10, "gl": "uz", "hl": "ru"},
            timeout=30,
        )
        calls += 1
        if resp.status_code != 200:
            print(f"[{row['i']}] HTTP {resp.status_code}", flush=True)
            out_rows.append({"i": row["i"], "query": q, "error": resp.status_code, "targets": {}})
            time.sleep(1)
            continue
        data = resp.json()
        organic = data.get("organic", []) or []
        found: dict[str, dict] = {}
        top_urls = []
        for r in organic:
            link = r.get("link", "")
            top_urls.append(link)
            t = target_of(link)
            if t and t not in found:
                found[t] = {"rank": r.get("position"), "url": link}
        out_rows.append({"i": row["i"], "query": q, "n_results": len(organic),
                         "targets": found, "top_urls": top_urls[:5]})
        print(f"[{row['i']}] results={len(organic)} targets={list(found)}", flush=True)
        time.sleep(0.5)

    Path(args.out).write_text(json.dumps(
        {"sentences": out_rows, "calls": calls}, ensure_ascii=False, indent=1), encoding="utf-8")
    allt: set[str] = set()
    hits = 0
    for r in out_rows:
        if r.get("targets"):
            hits += 1
            allt.update(r["targets"])
    print(f"calls={calls} sentences_with_targets={hits}/40 domains={sorted(allt)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
