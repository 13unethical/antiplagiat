#!/usr/bin/env python3
"""Калибровка ИИ-детектора на до-ноябрь-2022 научных текстах (uz/ru).

Собирает тексты из открытых архивов / локального корпуса, гоняет детектор
с аннотациями и без, пишет JSON-сводку.

Запуск (локально, без прода):
  cd backend && .venv/bin/python scripts/calib_ai_pre2022.py \\
    --corpus reports/calib/pre2022_corpus.jsonl \\
    --out reports/calib/ai_pre2022_summary.json

Корпус: JSONL с полями id, lang, year, title, text, source_url.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# До импорта settings: калибровка на v6 (как прод), не на .env distilbert-v5
_v6 = ROOT / "app" / "ml_model_v6_xlmr_int8"
if _v6.is_dir() and (_v6 / "model.onnx").is_file():
    import os

    os.environ["AI_MODEL_DIR"] = str(_v6)

from app.services.text_structure import ai_exclude_spans, annotation_ai_spans  # noqa: E402


def _strip_annotations(text: str) -> str:
    excl = ai_exclude_spans(text)
    if not excl:
        return text
    chars = list(text)
    for s, e in excl:
        for i in range(s, min(e, len(chars))):
            if not chars[i].isspace():
                chars[i] = " "
    return "".join(chars)


def _score_text(text: str, lang: str) -> tuple[float, str]:
    from app.services.ai_detector import detect_ai

    r = detect_ai(text, lang)
    return float(r.ai_percent or 0.0), str(r.model_version or "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    rows = []
    with args.corpus.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    if args.limit:
        rows = rows[: args.limit]

    results = []
    for i, row in enumerate(rows, 1):
        text = (row.get("text") or "").strip()
        lang = row.get("lang") or "ru"
        year = int(row.get("year") or 0)
        if not text or year >= 2022 and year != 2022:
            # допускаем 2022 только если month < 11 — если нет month, year<=2021
            if year >= 2022:
                month = int(row.get("month") or 12)
                if year > 2022 or month >= 11:
                    continue
        if year and year > 2022:
            continue
        full, model_ver = _score_text(text, lang)
        body = _strip_annotations(text)
        body_score, _ = _score_text(body, lang) if body.strip() else (full, model_ver)
        ann = annotation_ai_spans(text)
        results.append({
            "id": row.get("id"),
            "lang": lang,
            "year": year,
            "title": row.get("title"),
            "source_url": row.get("source_url"),
            "words": len(text.split()),
            "has_annotation_blocks": bool(ann),
            "model_version": model_ver,
            "ai_full": round(full, 2),
            "ai_no_ann": round(body_score, 2),
            "ge50_full": full >= 50,
            "ge70_full": full >= 70,
            "ge50_no_ann": body_score >= 50,
            "ge70_no_ann": body_score >= 70,
        })
        if i % 10 == 0:
            print(f"… {i}/{len(rows)}", flush=True)

    def rate(key: str) -> float:
        if not results:
            return 0.0
        return round(100.0 * sum(1 for r in results if r[key]) / len(results), 1)

    by_lang: dict[str, list] = {}
    for r in results:
        by_lang.setdefault(r["lang"], []).append(r)

    summary = {
        "n": len(results),
        "cutoff": "published before 2022-11-01 (human-era texts)",
        "share_ge50_full_pct": rate("ge50_full"),
        "share_ge70_full_pct": rate("ge70_full"),
        "share_ge50_no_ann_pct": rate("ge50_no_ann"),
        "share_ge70_no_ann_pct": rate("ge70_no_ann"),
        "by_lang": {
            lang: {
                "n": len(items),
                "ge50_full": round(100.0 * sum(1 for x in items if x["ge50_full"]) / len(items), 1),
                "ge70_full": round(100.0 * sum(1 for x in items if x["ge70_full"]) / len(items), 1),
                "ge50_no_ann": round(100.0 * sum(1 for x in items if x["ge50_no_ann"]) / len(items), 1),
                "ge70_no_ann": round(100.0 * sum(1 for x in items if x["ge70_no_ann"]) / len(items), 1),
            }
            for lang, items in by_lang.items()
        },
        "recommendation": None,
        "results": results,
    }
    # Порог «научная статья», если ложные срабатывания высоки
    if summary["share_ge50_full_pct"] >= 25:
        summary["recommendation"] = {
            "mode": "scientific_article",
            "raise_threshold": True,
            "exclude_annotations_from_ai_pct": True,
            "suggested_headline_threshold": 70,
            "note": (
                "На до-2022 научных текстах ≥25% получают ИИ≥50%. "
                "Режим «научная статья»: аннотации вне общего %, "
                "в UI предупреждение и порог внимания 70%."
            ),
        }
    elif summary["share_ge50_full_pct"] >= 10:
        summary["recommendation"] = {
            "mode": "scientific_article_soft",
            "raise_threshold": False,
            "exclude_annotations_from_ai_pct": True,
            "suggested_headline_threshold": 60,
            "note": "Умеренный FPR: исключать аннотации; порог внимания 60%.",
        }
    else:
        summary["recommendation"] = {
            "mode": "default",
            "raise_threshold": False,
            "exclude_annotations_from_ai_pct": True,
            "note": "FPR низкий; всё равно исключать аннотации/refs из общего %.",
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in summary if k != "results"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
