#!/usr/bin/env python3
"""Регрессия ИИ-детектора на 40 текстах common_holdout (ru, uz-Latn).

Падает, если средний % ИИ на ИИ-текстах < 60 или на человеческих > 20.
Считает тот же %, что шапка отчёта: report_ai_spans + покрытие слов.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIXTURE = ROOT / "tests" / "fixtures" / "ai_holdout_gate.jsonl"
DEFAULT_MODEL = ROOT / "app" / "ml_model_v6_xlmr_int8"
AI_MEAN_MIN = 60.0
HUMAN_MEAN_MAX = 20.0


def _model_dir() -> Path:
    env = (os.environ.get("AI_MODEL_DIR") or "").strip()
    if env:
        return Path(env)
    return DEFAULT_MODEL


def load_rows() -> list[dict]:
    if not FIXTURE.is_file():
        raise SystemExit(f"нет фикстуры {FIXTURE}")
    rows = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) != 40:
        raise SystemExit(f"ожидалось 40 текстов, в фикстуре {len(rows)}")
    return rows


def score_rows(rows: list[dict]) -> dict:
    model_dir = _model_dir()
    if not (model_dir / "model.onnx").is_file():
        raise SystemExit(f"нет модели {model_dir / 'model.onnx'}")

    os.environ["AI_MODEL_DIR"] = str(model_dir)
    from app.config import settings

    settings.AI_MODEL_DIR = str(model_dir)

    import app.services.ai_model as model

    model._loaded = False
    model._available = False
    model._session = None

    from app.services.ai_detector import report_ai_spans
    from app.services.ai_model import doc_threshold_for_lang, get_model_info
    from app.services.language import detect_language
    from app.services.match_rules import span_coverage_percent
    from app.services.normalizer import normalize_text

    info = get_model_info()
    if not info.available:
        raise SystemExit("ONNX-модель не загрузилась")

    scored = []
    for row in rows:
        text = normalize_text(row.get("text") or "")
        lang = detect_language(text)
        spans, base = report_ai_spans(text, lang)
        pct = float(span_coverage_percent(base, spans))
        scored.append(
            {
                "id": row.get("id"),
                "label": int(row.get("label", 0)),
                "lang": row.get("lang"),
                "detected": lang,
                "ai_percent": pct,
                "threshold": doc_threshold_for_lang(lang),
            }
        )

    ai = [r["ai_percent"] for r in scored if r["label"] == 1]
    human = [r["ai_percent"] for r in scored if r["label"] == 0]
    ai_mean = sum(ai) / len(ai)
    human_mean = sum(human) / len(human)
    return {
        "model_dir": str(model_dir),
        "version": info.version,
        "threshold_ru": doc_threshold_for_lang("ru"),
        "threshold_uz": doc_threshold_for_lang("uz-Latn"),
        "ai_n": len(ai),
        "human_n": len(human),
        "ai_mean": round(ai_mean, 2),
        "human_mean": round(human_mean, 2),
        "rows": scored,
        "ok": ai_mean >= AI_MEAN_MIN and human_mean <= HUMAN_MEAN_MAX,
    }


def main() -> int:
    result = score_rows(load_rows())
    print(
        "AI_GATE "
        f"model={result['version']} "
        f"thr_ru={result['threshold_ru']} thr_uz={result['threshold_uz']} "
        f"ai_mean={result['ai_mean']} human_mean={result['human_mean']}"
    )
    if result["ai_mean"] < AI_MEAN_MIN:
        print(f"AI_GATE_FAIL ai_mean {result['ai_mean']} < {AI_MEAN_MIN}")
        return 1
    if result["human_mean"] > HUMAN_MEAN_MAX:
        print(f"AI_GATE_FAIL human_mean {result['human_mean']} > {HUMAN_MEAN_MAX}")
        return 1
    print("AI_GATE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
