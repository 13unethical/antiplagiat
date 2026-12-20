#!/usr/bin/env python3
"""Гейт v7: на научных статьях до 2022-11 ложных срабатываний ≤ 2%.

Ложное срабатывание: шапка ИИ ≥ 50%. Нужно не меньше 50 статей.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_CORPUS = ROOT / "ml" / "data" / "v7_collect" / "science_human.jsonl"
DEFAULT_MODEL = ROOT / "app" / "ml_model_v6_xlmr_int8"
FP_PERCENT = 50.0
MAX_FPR = 0.02
MIN_N = 50


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=str(DEFAULT_CORPUS))
    ap.add_argument("--model", default=os.environ.get("AI_MODEL_DIR") or str(DEFAULT_MODEL))
    args = ap.parse_args()
    corpus = Path(args.corpus)
    if not corpus.is_file():
        print(f"SCIENCE_GATE_FAIL нет корпуса {corpus}")
        return 1
    rows = [json.loads(line) for line in corpus.read_text(encoding="utf-8").splitlines() if line.strip()]
    kept = []
    for r in rows:
        published = str(r.get("published") or "")
        year = int(r.get("year") or 0)
        month = int(r.get("month") or 1)
        if not r.get("human") or len((r.get("text") or "").split()) < 200:
            continue
        if published and published > "2022-10-31":
            continue
        if not year or year > 2022 or (year == 2022 and month >= 11):
            continue
        kept.append(r)
    rows = kept
    if len(rows) < MIN_N:
        print(f"SCIENCE_GATE_FAIL статей {len(rows)} < {MIN_N}")
        return 1

    model_dir = Path(args.model)
    if not (model_dir / "model.onnx").is_file():
        print(f"SCIENCE_GATE_FAIL нет модели {model_dir}")
        return 1
    os.environ["AI_MODEL_DIR"] = str(model_dir)
    from app.config import settings

    settings.AI_MODEL_DIR = str(model_dir)
    import app.services.ai_model as model

    model._loaded = False
    model._available = False
    model._session = None

    from app.services.ai_detector import report_ai_spans
    from app.services.language import detect_language
    from app.services.match_rules import span_coverage_percent
    from app.services.normalizer import normalize_text

    fp = 0
    scored = 0
    for row in rows:
        text = normalize_text(row.get("text") or "")
        lang = row.get("lang") or detect_language(text)
        spans, base = report_ai_spans(text, lang)
        pct = float(span_coverage_percent(base, spans))
        scored += 1
        if pct >= FP_PERCENT:
            fp += 1
            print(f"FP {pct:.1f} {lang} {row.get('year')} {row.get('title', '')[:80]}")
    fpr = fp / scored if scored else 1.0
    print(f"SCIENCE_GATE n={scored} fp={fp} fpr={fpr:.4f} max={MAX_FPR}")
    if fpr > MAX_FPR:
        print("SCIENCE_GATE_FAIL")
        return 1
    print("SCIENCE_GATE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
