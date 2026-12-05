#!/usr/bin/env python3
"""Прогон web_benchmark_v1: prod / v2+Brave / v2+Serper.

Метрики: recall источников (по host), ложные host'ы, время —
в целом, по типу вставки и по сайту.

  WEB_SEARCH_V2_ENABLED=… WEB_SEARCH_V2_ENGINE=… \
    .venv/bin/python ml/eval_web_benchmark_v1.py --mode v2_brave --limit 40
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "ml" / "data" / "web_benchmark_v1"
sys.path.insert(0, str(ROOT))


def host_of(url: str) -> str:
    h = (urlparse(url or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def run_one(text: str, mode: str, lang: str = "ru"):
    # режим через env уже должен быть выставлен до импорта settings — перезагружаем
    from importlib import reload
    import app.config as cfg
    reload(cfg)
    import app.services.web_search as ws
    reload(ws)
    from app.services.match_rules import drop_boilerplate_matches
    t0 = time.perf_counter()
    res = ws.run_web_search(text, lang)
    matches = drop_boilerplate_matches(text, res.matches)
    dt = time.perf_counter() - t0
    found_hosts = set()
    match_hosts = []
    for m in matches:
        h = host_of(m.source_url)
        found_hosts.add(h)
        match_hosts.append({"host": h, "kind": m.match_kind, "score": m.score, "url": m.source_url})
    return {
        "status": res.status,
        "queries": res.queries_count,
        "urls_fetched": res.urls_fetched,
        "matches": len(matches),
        "boilerplate_dropped": len(res.matches) - len(matches),
        "seconds": round(dt, 2),
        "found_hosts": sorted(found_hosts),
        "match_hosts": match_hosts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--mode",
        required=True,
        choices=["prod", "v2_brave", "v2_serper", "v2_both"],
    )
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument(
        "--footnotes",
        choices=["all", "with", "without"],
        default="all",
        help="Фильтр работ: all / только со сносками / только без",
    )
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    # выставляем флаги ДО импорта settings в run_one (reload)
    if args.mode == "prod":
        os.environ["WEB_SEARCH_V2_ENABLED"] = "false"
    elif args.mode == "v2_brave":
        os.environ["WEB_SEARCH_V2_ENABLED"] = "true"
        os.environ["WEB_SEARCH_V2_ENGINE"] = "brave"
    elif args.mode == "v2_both":
        os.environ["WEB_SEARCH_V2_ENABLED"] = "true"
        os.environ["WEB_SEARCH_V2_ENGINE"] = "both"
    else:
        os.environ["WEB_SEARCH_V2_ENABLED"] = "true"
        os.environ["WEB_SEARCH_V2_ENGINE"] = "serper"

    gt = json.loads((DATA / "ground_truth.json").read_text(encoding="utf-8"))
    works = gt["works"]
    if args.footnotes == "with":
        works = [w for w in works if w.get("with_footnotes")]
    elif args.footnotes == "without":
        works = [w for w in works if not w.get("with_footnotes")]
    works = works[: args.limit]
    rows = []
    # агрегаты
    exp_total = 0
    hit_total = 0
    false_hosts = 0
    times = []
    by_kind = defaultdict(lambda: {"exp": 0, "hit": 0})
    by_host = defaultdict(lambda: {"exp": 0, "hit": 0})
    by_fn = defaultdict(lambda: {"exp": 0, "hit": 0, "n": 0, "sec": 0.0})

    for w in works:
        text = (DATA / w["file"]).read_text(encoding="utf-8")
        print(f"[{args.mode}] {w['id']} fn={w['with_footnotes']} ins={w['n_insertions']}…", flush=True)
        r = run_one(text, args.mode, w.get("lang") or "ru")
        expected = set(w["expected_hosts"])
        found = set(r["found_hosts"])
        # recall: доля expected hosts, найденных среди match hosts
        hit = expected & found
        false = found - expected
        exp_total += len(expected)
        hit_total += len(hit)
        false_hosts += len(false)
        times.append(r["seconds"])

        # per insertion kind: host of that insertion found?
        for ins in w["insertions"]:
            by_kind[ins["kind"]]["exp"] += 1
            if ins["source_host"] in found:
                by_kind[ins["kind"]]["hit"] += 1
            by_host[ins["source_host"]]["exp"] += 1
            if ins["source_host"] in found:
                by_host[ins["source_host"]]["hit"] += 1

        key = "with_fn" if w["with_footnotes"] else "no_fn"
        by_fn[key]["exp"] += len(expected)
        by_fn[key]["hit"] += len(hit)
        by_fn[key]["n"] += 1
        by_fn[key]["sec"] += r["seconds"]

        rows.append({
            "id": w["id"],
            "with_footnotes": w["with_footnotes"],
            "expected_hosts": sorted(expected),
            "found_hosts": sorted(found),
            "hit_hosts": sorted(hit),
            "false_hosts": sorted(false),
            "recall": round(len(hit) / len(expected), 3) if expected else 0,
            **{k: r[k] for k in (
                "status", "queries", "urls_fetched", "matches", "boilerplate_dropped", "seconds"
            )},
        })
        print(f"  recall={rows[-1]['recall']} t={r['seconds']}s found={sorted(found)}", flush=True)

    summary = {
        "mode": args.mode,
        "n_works": len(works),
        "host_recall": round(hit_total / exp_total, 4) if exp_total else 0,
        "expected_host_slots": exp_total,
        "hit_host_slots": hit_total,
        "false_host_total": false_hosts,
        "avg_false_per_work": round(false_hosts / max(1, len(works)), 3),
        "time_avg_s": round(sum(times) / max(1, len(times)), 2),
        "time_max_s": round(max(times) if times else 0, 2),
        "time_p50_s": round(sorted(times)[len(times) // 2], 2) if times else 0,
        "by_kind": {k: {**v, "recall": round(v["hit"] / v["exp"], 3) if v["exp"] else 0}
                    for k, v in by_kind.items()},
        "by_host": {k: {**v, "recall": round(v["hit"] / v["exp"], 3) if v["exp"] else 0}
                    for k, v in sorted(by_host.items())},
        "never_found_hosts": sorted(k for k, v in by_host.items() if v["exp"] and not v["hit"]),
        "by_footnotes": {
            k: {
                "recall": round(v["hit"] / v["exp"], 3) if v["exp"] else 0,
                "avg_s": round(v["sec"] / max(1, v["n"]), 2),
                "n": v["n"],
            }
            for k, v in by_fn.items()
        },
        "works": rows,
    }
    out = Path(args.out) if args.out else DATA / f"eval_{args.mode}.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in (
        "mode", "host_recall", "avg_false_per_work", "time_avg_s", "time_max_s",
        "by_kind", "by_footnotes")}, ensure_ascii=False, indent=2))
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
