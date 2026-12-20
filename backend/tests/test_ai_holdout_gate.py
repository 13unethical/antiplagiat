"""40 текстов common_holdout: средний ИИ ≥ 60%, человеческие ≤ 20%."""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.ai_regression_gate import AI_MEAN_MIN, HUMAN_MEAN_MAX, load_rows, score_rows

MODEL = Path(__file__).resolve().parents[1] / "app" / "ml_model_v6_xlmr_int8" / "model.onnx"


def test_holdout_fixture_has_twenty_ai_and_twenty_human():
    rows = load_rows()
    assert sum(int(r["label"]) == 1 for r in rows) == 20
    assert sum(int(r["label"]) == 0 for r in rows) == 20
    assert {r["lang"] for r in rows} <= {"ru", "uz-Latn"}


@pytest.mark.skipif(not MODEL.is_file(), reason="нет ml_model_v6_xlmr_int8")
def test_holdout_ai_mean_and_human_mean():
    result = score_rows(load_rows())
    assert result["ai_mean"] >= AI_MEAN_MIN, result
    assert result["human_mean"] <= HUMAN_MEAN_MAX, result
