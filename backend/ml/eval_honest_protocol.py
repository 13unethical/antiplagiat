#!/usr/bin/env python3
"""
Честный протокол оценки ИИ-детектора (val → threshold, test → metrics).

1. Порог по языку: ТОЛЬКО на val humans, минимальный thr с FPR≤1%.
2. FPR / TPR / TPR-wash: ТОЛЬКО на test (+ wash) при этом пороге.
3. Clopper–Pearson 95% CI; при FPR=0 — верхняя граница.
4. Утечки train↔val/test: точный хэш, prefix-хэш, Jaccard 5-грамм, doc_id.
5. Bootstrap×1000 порога на val и FPR на test.
6. TPR по генераторам на test (без переобучения; полный LOGO = отдельный train).

Отчёт: ../reports/ai_accuracy_<slug>_<date>.md
Опционально: --write-calibration
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.ai_model import require_onnx  # noqa: E402

sys.path.insert(0, str(ROOT / "ml"))
import eval_on_archive as _eoa  # noqa: E402

LANGS = _eoa.LANGS
Sample = _eoa.Sample
Scored = _eoa.Scored
_norm_lang = _eoa._norm_lang
_parse_year = _eoa._parse_year
fpr_at = _eoa.fpr_at
load_wash_dir = _eoa.load_wash_dir
pct = _eoa.pct
recommend_threshold = _eoa.recommend_threshold
score_sample = _eoa.score_sample
tpr_at = _eoa.tpr_at
write_calibration_thresholds = _eoa.write_calibration_thresholds
write_pdf = _eoa.write_pdf

NEAR_DUP_JACCARD = 0.85
PREFIX_LEN = 280


# ─── Clopper–Pearson ─────────────────────────────────────────────────────────

def _betacf(a: float, b: float, x: float, max_iter: int = 200) -> float:
    """Continued fraction for incomplete beta (Numerical Recipes)."""
    tiny = 1e-30
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-8:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a,b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if a <= 0 or b <= 0:
        return float("nan")
    ln_beta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(math.log(max(x, 1e-300)) * a + math.log(max(1.0 - x, 1e-300)) * b - ln_beta)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _beta_ppf(p: float, a: float, b: float) -> float:
    """Inverse of regularized incomplete beta via bisection."""
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _betai(a, b, mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """95% CI for binomial proportion (Clopper–Pearson)."""
    if n <= 0:
        return float("nan"), float("nan")
    k = int(k)
    n = int(n)
    if k < 0 or k > n:
        return float("nan"), float("nan")
    if k == 0:
        return 0.0, 1.0 - (alpha / 2.0) ** (1.0 / n)
    if k == n:
        return (alpha / 2.0) ** (1.0 / n), 1.0
    lo = _beta_ppf(alpha / 2.0, k, n - k + 1)
    hi = _beta_ppf(1.0 - alpha / 2.0, k + 1, n - k)
    return lo, hi


def fmt_ci(k: int, n: int, rate: float | None = None) -> str:
    if n <= 0:
        return "н/д"
    if rate is None:
        rate = k / n
    lo, hi = clopper_pearson(k, n)
    return f"{100 * rate:.2f}% [{100 * lo:.2f}–{100 * hi:.2f}] (n={n}, k={k})"


# ─── Leakage ─────────────────────────────────────────────────────────────────

def _norm_text(t: str) -> str:
    t = (t or "").lower().replace("ё", "е")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def text_hash(t: str) -> str:
    return hashlib.sha256(_norm_text(t).encode("utf-8")).hexdigest()


def prefix_hash(t: str, n: int = PREFIX_LEN) -> str:
    return hashlib.sha256(_norm_text(t)[:n].encode("utf-8")).hexdigest()


def char_ngrams(t: str, n: int = 5) -> set[str]:
    s = _norm_text(t)
    if len(s) < n:
        return {s} if s else set()
    return {s[i : i + n] for i in range(len(s) - n + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / len(a | b)


@dataclass
class LeakReport:
    exact_train_val: int = 0
    exact_train_test: int = 0
    exact_val_test: int = 0
    prefix_train_val: int = 0
    prefix_train_test: int = 0
    near_train_val: int = 0
    near_train_test: int = 0
    doc_id_train_val: int = 0
    doc_id_train_test: int = 0
    removed_val: int = 0
    removed_test: int = 0
    notes: list[str] = field(default_factory=list)


def load_split(path: Path) -> list[Sample]:
    rows: list[Sample] = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        text = (r.get("text") or "").strip()
        if len(text) < 80:
            continue
        rows.append(
            Sample(
                text=text,
                lang=_norm_lang(r.get("lang")),
                label=int(r.get("label", 0)),
                generator=str(r.get("generator") or ("human" if int(r.get("label", 0)) == 0 else "unknown")),
                doc_id=str(r.get("doc_id") or ""),
                year=_parse_year(r.get("year")),
                source=str(path),
            )
        )
    return rows


def dedupe_within(rows: list[Sample]) -> list[Sample]:
    seen: set[str] = set()
    out: list[Sample] = []
    for r in rows:
        h = text_hash(r.text)
        if h in seen:
            continue
        seen.add(h)
        out.append(r)
    return out


def find_and_remove_leaks(
    train: list[Sample],
    val: list[Sample],
    test: list[Sample],
    *,
    check_near: bool = True,
) -> tuple[list[Sample], list[Sample], LeakReport]:
    """Убрать из val/test тексты, пересекающиеся с train (и val↔test точные)."""
    rep = LeakReport()
    train_h = {text_hash(s.text) for s in train}
    train_p = {prefix_hash(s.text) for s in train}
    train_docs = {s.doc_id for s in train if s.doc_id}
    train_grams: dict[str, list[tuple[str, set[str]]]] = defaultdict(list)
    if check_near:
        for s in train:
            ph = prefix_hash(s.text)[:8]
            train_grams[ph].append((text_hash(s.text), char_ngrams(s.text)))

    def clean(rows: list[Sample], *, vs_train: bool, other_exact: set[str] | None) -> list[Sample]:
        kept: list[Sample] = []
        for s in rows:
            th = text_hash(s.text)
            drop = False
            if vs_train and th in train_h:
                drop = True
            if other_exact is not None and th in other_exact:
                drop = True
            if vs_train and s.doc_id and s.doc_id in train_docs:
                drop = True
            if vs_train and prefix_hash(s.text) in train_p:
                # prefix collision — проверить Jaccard
                if check_near:
                    ph = prefix_hash(s.text)[:8]
                    grams = char_ngrams(s.text)
                    for _, tg in train_grams.get(ph, []):
                        if jaccard(grams, tg) >= NEAR_DUP_JACCARD:
                            drop = True
                            break
                else:
                    drop = True
            elif vs_train and check_near:
                ph = prefix_hash(s.text)[:8]
                grams = char_ngrams(s.text)
                for _, tg in train_grams.get(ph, []):
                    if jaccard(grams, tg) >= NEAR_DUP_JACCARD:
                        drop = True
                        break
            if not drop:
                kept.append(s)
        return kept

    # counts before removal
    val_h = {text_hash(s.text) for s in val}
    test_h = {text_hash(s.text) for s in test}
    rep.exact_train_val = len(train_h & val_h)
    rep.exact_train_test = len(train_h & test_h)
    rep.exact_val_test = len(val_h & test_h)
    val_p = {prefix_hash(s.text) for s in val}
    test_p = {prefix_hash(s.text) for s in test}
    rep.prefix_train_val = len(train_p & val_p)
    rep.prefix_train_test = len(train_p & test_p)
    rep.doc_id_train_val = len(train_docs & {s.doc_id for s in val if s.doc_id})
    rep.doc_id_train_test = len(train_docs & {s.doc_id for s in test if s.doc_id})

    # near counts (approximate: only report after scan)
    near_v = near_t = 0
    if check_near:
        for s in val:
            ph = prefix_hash(s.text)[:8]
            grams = char_ngrams(s.text)
            th = text_hash(s.text)
            if th in train_h:
                continue
            for _, tg in train_grams.get(ph, []):
                if jaccard(grams, tg) >= NEAR_DUP_JACCARD:
                    near_v += 1
                    break
        for s in test:
            ph = prefix_hash(s.text)[:8]
            grams = char_ngrams(s.text)
            th = text_hash(s.text)
            if th in train_h:
                continue
            for _, tg in train_grams.get(ph, []):
                if jaccard(grams, tg) >= NEAR_DUP_JACCARD:
                    near_t += 1
                    break
    rep.near_train_val = near_v
    rep.near_train_test = near_t

    n_val0, n_test0 = len(val), len(test)
    # remove train overlaps from val/test; also remove val↔test exact from test
    val2 = clean(val, vs_train=True, other_exact=None)
    test2 = clean(test, vs_train=True, other_exact={text_hash(s.text) for s in val2})
    rep.removed_val = n_val0 - len(val2)
    rep.removed_test = n_test0 - len(test2)
    if rep.exact_train_val or rep.exact_train_test:
        rep.notes.append(
            f"Точные дубликаты хэша: train∩val={rep.exact_train_val}, "
            f"train∩test={rep.exact_train_test}, val∩test={rep.exact_val_test} — удалены из val/test."
        )
    if rep.near_train_val or rep.near_train_test:
        rep.notes.append(
            f"Почти-дубликаты (Jaccard≥{NEAR_DUP_JACCARD} по 5-граммам в prefix-бакете): "
            f"val={rep.near_train_val}, test={rep.near_train_test} — удалены."
        )
    if rep.removed_val or rep.removed_test:
        rep.notes.append(
            f"Итого удалено: val −{rep.removed_val}, test −{rep.removed_test}."
        )
    else:
        rep.notes.append("Существенных пересечений train↔val/test после фильтра не осталось.")
    return val2, test2, rep


# ─── Bootstrap ───────────────────────────────────────────────────────────────

def bootstrap_thresholds(
    val_humans: list[Scored],
    *,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    rng = random.Random(seed)
    if len(val_humans) < 5:
        return {"n": 0, "thresholds": [], "median": None, "p05": None, "p95": None}
    thrs: list[float] = []
    for _ in range(n_boot):
        sample = [rng.choice(val_humans) for _ in range(len(val_humans))]
        thr = recommend_threshold(sample, target_fpr=0.01, level="doc")
        if thr is not None:
            thrs.append(float(thr))
    if not thrs:
        return {"n": 0, "thresholds": [], "median": None, "p05": None, "p95": None}
    thrs.sort()
    def q(p: float) -> float:
        i = int(round((len(thrs) - 1) * p))
        return thrs[max(0, min(len(thrs) - 1, i))]
    return {
        "n": len(thrs),
        "thresholds": thrs,
        "median": q(0.5),
        "p05": q(0.05),
        "p95": q(0.95),
        "min": thrs[0],
        "max": thrs[-1],
    }


def bootstrap_fpr(
    test_humans: list[Scored],
    thr: float,
    *,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    rng = random.Random(seed)
    if not test_humans:
        return {"n": 0, "rates": [], "median": None, "p05": None, "p95": None}
    rates: list[float] = []
    for _ in range(n_boot):
        sample = [rng.choice(test_humans) for _ in range(len(test_humans))]
        r, _, _ = fpr_at(sample, thr, level="doc")
        if r == r:
            rates.append(float(r))
    rates.sort()
    def q(p: float) -> float:
        i = int(round((len(rates) - 1) * p))
        return rates[max(0, min(len(rates) - 1, i))]
    return {
        "n": len(rates),
        "rates": rates,
        "median": q(0.5),
        "p05": q(0.05),
        "p95": q(0.95),
    }


# ─── Report ──────────────────────────────────────────────────────────────────

def write_honest_md(
    path: Path,
    *,
    info,
    leak: LeakReport,
    lang_blocks: list[dict[str, Any]],
    per_gen: list[dict[str, Any]],
    limitations: list[str],
    conclusions: list[str],
    n_val_scored: int,
    n_test_scored: int,
    n_wash: int,
) -> None:
    lines: list[str] = []
    lines.append("# Отчёт о точности ИИ-детектора Markly (честный протокол)")
    lines.append("")
    lines.append(f"**Срез:** demo-holdout (v3 val→порог, v3 test→метрики)  ")
    lines.append(f"**Дата отчёта:** {date.today().isoformat()}  ")
    lines.append(f"**Модель:** `{info.version}` (backbone: `{info.backbone or '—'}`)  ")
    lines.append(f"**Temperature:** {info.temperature:.4f}  ")
    lines.append(
        "**Протокол:** порог = минимальный с FPR≤1% на **val humans**; "
        "FPR/TPR считаются на **test** (и wash) при этом пороге. "
        "Цифры не подогнаны под test."
    )
    lines.append("")
    lines.append("## Сводка (читать первым)")
    lines.append("")
    lines.append(
        "| Язык | Порог (val) | n human (test) | FPR [95% CI] | n AI (test) | "
        "TPR [95% CI] | TPR wash [95% CI] | Статус |"
    )
    lines.append("|---|---:|---:|---|---:|---|---|---|")
    for b in lang_blocks:
        if b["status"] != "measured":
            lines.append(
                f"| {b['lang']} | — | {b.get('n_human_test', 0)} | — | "
                f"{b.get('n_ai_test', 0)} | — | — | экспериментально |"
            )
            continue
        fpr_s = fmt_ci(b["fp"], b["n_human_test"], b["fpr"])
        tpr_s = fmt_ci(b["tp"], b["n_ai_test"], b["tpr"]) if b["n_ai_test"] else "н/д"
        if b.get("n_wash"):
            tw_s = fmt_ci(b["tp_wash"], b["n_wash"], b["tpr_wash"])
        else:
            tw_s = "н/д"
        lines.append(
            f"| {b['lang']} | **{b['thr']:.2f}** | {b['n_human_test']} | {fpr_s} | "
            f"{b['n_ai_test']} | {tpr_s} | {tw_s} | измерено |"
        )
    lines.append("")
    lines.append("## Методика")
    lines.append("")
    lines.append(
        f"- Val humans (после анти-утечки): **{n_val_scored}** документов — только для выбора порога."
    )
    lines.append(
        f"- Test (после анти-утечки): **{n_test_scored}** документов (human+AI) — только для метрик; "
        f"wash: **{n_wash}**."
    )
    lines.append(
        "- Порог: сканирование 0.01…0.99 на val, минимальный thr с FPR≤1% "
        "(при n_human_val: 0 ложных срабатываний, если 1/n > 1%)."
    )
    lines.append("- CI: Clopper–Pearson 95%; при FPR=0 верхняя граница = 1−(α/2)^(1/n).")
    lines.append("- Эвристика не использовалась (`require_onnx`).")
    lines.append("")
    lines.append("## Утечки данных (train / val / test)")
    lines.append("")
    lines.append(
        f"- Точный хэш: train∩val={leak.exact_train_val}, train∩test={leak.exact_train_test}, "
        f"val∩test={leak.exact_val_test}"
    )
    lines.append(
        f"- Prefix-{PREFIX_LEN}: train∩val={leak.prefix_train_val}, train∩test={leak.prefix_train_test}"
    )
    lines.append(
        f"- Почти-дубликаты (Jaccard≥{NEAR_DUP_JACCARD}): "
        f"val={leak.near_train_val}, test={leak.near_train_test}"
    )
    lines.append(
        f"- doc_id: train∩val={leak.doc_id_train_val}, train∩test={leak.doc_id_train_test}"
    )
    lines.append(f"- Удалено перед скорингом: val −{leak.removed_val}, test −{leak.removed_test}")
    for n in leak.notes:
        lines.append(f"- {n}")
    lines.append("")
    lines.append("## Почему порог uz-Latn был 0.18 / 0.89, а здесь другой")
    lines.append("")
    lines.append(
        "- 2026-11-30: порог на той же ~40 human-выборке, что и FPR (snooping) → "
        "случайный max(score)<0.18 дал thr=0.18."
    )
    lines.append(
        "- Промежуточный 2026-12-01: порог снова на evaluation humans → thr≈0.89. "
        "Всё ещё невалидно."
    )
    lines.append(
        "- Здесь порог только на **val**; test не участвует. Число другое — ожидаемо. "
        "См. bootstrap p05–p95 в деталях по языку."
    )
    lines.append("")
    lines.append("## Детали по языкам")
    lines.append("")
    for b in lang_blocks:
        lines.append(f"### {b['lang']}")
        lines.append("")
        if b["status"] != "measured":
            lines.append(f"- Статус: экспериментально — {b.get('note', '')}")
            lines.append("")
            continue
        lines.append(
            f"- Порог (val, n_human={b['n_human_val']}): **{b['thr']:.2f}** "
            f"(FPR_val={pct(b['fpr_val'])})"
        )
        boot_t = b.get("boot_thr") or {}
        if boot_t.get("median") is not None:
            lines.append(
                f"- Bootstrap порога ×{boot_t.get('n_boot', 1000)} на val: "
                f"median={boot_t['median']:.2f}, "
                f"p05–p95=[{boot_t['p05']:.2f}–{boot_t['p95']:.2f}], "
                f"min–max=[{boot_t['min']:.2f}–{boot_t['max']:.2f}]"
            )
        lines.append(
            f"- FPR_test: {fmt_ci(b['fp'], b['n_human_test'], b['fpr'])}"
            + (
                f"; верхняя граница CI при 0 FP = {100 * clopper_pearson(0, b['n_human_test'])[1]:.2f}%"
                if b["fp"] == 0 and b["n_human_test"]
                else ""
            )
        )
        boot_f = b.get("boot_fpr") or {}
        if boot_f.get("median") is not None:
            lines.append(
                f"- Bootstrap FPR_test ×{boot_f.get('n_boot', 1000)}: "
                f"median={100 * boot_f['median']:.2f}%, "
                f"p05–p95=[{100 * boot_f['p05']:.2f}–{100 * boot_f['p95']:.2f}]%"
            )
        lines.append(f"- TPR_test (обычный ИИ): {fmt_ci(b['tp'], b['n_ai_test'], b['tpr'])}")
        if b.get("n_wash"):
            lines.append(f"- TPR_wash: {fmt_ci(b['tp_wash'], b['n_wash'], b['tpr_wash'])}")
        else:
            lines.append("- TPR_wash: н/д")
        if b.get("tpr") == b.get("tpr") and b.get("tpr") is not None and b["tpr"] < 0.70:
            lines.append(
                f"- **TPR={pct(b['tpr'])} < 70%** при FPR≤1% на val-пороге — прямо фиксируем, не завышаем."
            )
        lines.append("")
    lines.append("## TPR по генераторам на test (не полный leave-one-out)")
    lines.append("")
    lines.append(
        "Полный leave-one-generator-out требует переобучения без каждого генератора. "
        "Ниже — TPR на test при val-пороге языка **без переобучения** "
        "(генератор был в train). Это нижняя граница честности, не замена LOGO."
    )
    lines.append("")
    lines.append("| Генератор | n test | TPR [95% CI] | В train? |")
    lines.append("|---|---:|---|---|")
    for g in per_gen:
        lines.append(
            f"| `{g['generator']}` | {g['n']} | {fmt_ci(g['tp'], g['n'], g['tpr'])} | {g['in_train']} |"
        )
    lines.append("")
    lines.append("## Ограничения")
    lines.append("")
    for lim in limitations:
        lines.append(f"- {lim}")
    lines.append("")
    lines.append("## Выводы")
    lines.append("")
    for c in conclusions:
        lines.append(f"- {c}")
    lines.append("")
    lines.append("---")
    lines.append(
        "*Сгенерировано `ml/eval_honest_protocol.py`. "
        "Порог не подбирался на test; цифры не завышены.*"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(ROOT / "ml" / "data" / "v3"))
    ap.add_argument("--wash-dir", default=str(ROOT / "ml" / "data" / "ai_v2"))
    ap.add_argument("--wash-limit", type=int, default=40)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--min-val-humans", type=int, default=50)
    ap.add_argument("--skip-near-dup", action="store_true")
    ap.add_argument("--write-calibration", action="store_true")
    ap.add_argument("--org-slug", default="demo-holdout")
    ap.add_argument("--out-dir", default=str(ROOT.parent / "reports"))
    args = ap.parse_args()

    info = require_onnx()
    data = Path(args.data_dir)
    train = dedupe_within(load_split(data / "train.jsonl"))
    val = dedupe_within(load_split(data / "val.jsonl"))
    test = dedupe_within(load_split(data / "test.jsonl"))
    print(f"Loaded train={len(train)} val={len(val)} test={len(test)}")

    val, test, leak = find_and_remove_leaks(
        train, val, test, check_near=not args.skip_near_dup
    )
    print(
        f"After leak filter: val={len(val)} test={len(test)} "
        f"(removed val={leak.removed_val} test={leak.removed_test})"
    )

    wash = []
    if args.wash_dir:
        wash = load_wash_dir(Path(args.wash_dir), limit_per_chain=args.wash_limit)
        print(f"Wash samples: {len(wash)}")

    val_h = [s for s in val if s.label == 0]
    test_h = [s for s in test if s.label == 0]
    test_ai = [s for s in test if s.label == 1]

    print(
        f"Scoring val_h={len(val_h)} test_h={len(test_h)} "
        f"test_ai={len(test_ai)} wash={len(wash)}…"
    )

    def score_all(rows: list[Sample], tag: str) -> list[Scored]:
        out: list[Scored] = []
        for i, s in enumerate(rows):
            sc = score_sample(s, score_sentences=False)
            if sc:
                out.append(sc)
            if (i + 1) % 50 == 0:
                print(f"  {tag} {i+1}/{len(rows)}", flush=True)
        return out

    scored_val_h = score_all(val_h, "val_h")
    scored_test_h = score_all(test_h, "test_h")
    scored_test_ai = score_all(test_ai, "test_ai")
    scored_wash = score_all(wash, "wash")

    train_gens = {
        s.generator for s in train if s.label == 1 and not s.generator.startswith("wash")
    }

    lang_blocks: list[dict[str, Any]] = []
    calib_rows: list[dict[str, Any]] = []
    conclusions: list[str] = []
    limitations: list[str] = [
        "Holdout (test) из того же пайплайна/распределения, что train/val (v3) — "
        "это не полевой архив вуза. Реальную FPR на студенческих работах даст только "
        "прогон на архиве организации с year<2022.",
        "Полный leave-one-generator-out с переобучением не выполнялся; "
        "таблица по генераторам — TPR на test при общем val-пороге.",
        f"Near-dup порог Jaccard={NEAR_DUP_JACCARD} по char 5-граммам в prefix-бакете — "
        "эвристика; возможны пропуски перефразов.",
    ]

    for lang in LANGS:
        vh = [s for s in scored_val_h if s.sample.lang == lang]
        th = [s for s in scored_test_h if s.sample.lang == lang]
        ta = [s for s in scored_test_ai if s.sample.lang == lang]
        tw = [s for s in scored_wash if s.sample.lang == lang]

        if lang not in ("ru", "uz-Latn") or len(vh) < args.min_val_humans:
            note = (
                f"нет/мало val humans (n={len(vh)})"
                if lang in ("ru", "uz-Latn")
                else "язык не в v3 train/val/test"
            )
            lang_blocks.append({
                "lang": lang,
                "status": "experimental",
                "note": note,
                "n_human_test": len(th),
                "n_ai_test": len(ta),
                "n_wash": len(tw),
            })
            calib_rows.append({
                "lang": lang,
                "status": "experimental",
                "doc": None,
                "sent": None,
                "fpr": None,
                "tpr": None,
                "tpr_wash": None,
                "n_human": len(th),
                "n_ai": len(ta),
                "n_wash": len(tw),
                "note": note,
            })
            conclusions.append(f"{lang}: экспериментально — {note}.")
            continue

        thr = recommend_threshold(vh, target_fpr=0.01, level="doc")
        if thr is None:
            lang_blocks.append({
                "lang": lang,
                "status": "experimental",
                "note": "на val FPR>1% даже при 0.99",
                "n_human_test": len(th),
                "n_ai_test": len(ta),
                "n_wash": len(tw),
            })
            calib_rows.append({
                "lang": lang,
                "status": "experimental",
                "doc": None,
                "sent": None,
                "fpr": None,
                "tpr": None,
                "tpr_wash": None,
                "n_human": len(th),
                "n_ai": len(ta),
                "n_wash": len(tw),
                "note": "FPR>1% на val при 0.99",
            })
            conclusions.append(f"{lang}: не удалось выбрать порог с FPR≤1% на val.")
            continue

        fpr_val, fp_val, n_val = fpr_at(vh, thr, level="doc")
        fpr_te, fp_te, n_te = fpr_at(th, thr, level="doc")
        tpr_te, tp_te, n_ai = tpr_at(ta, thr, level="doc") if ta else (float("nan"), 0, 0)
        tpr_w, tp_w, n_w = tpr_at(tw, thr, level="doc") if tw else (float("nan"), 0, 0)

        print(f"Bootstrap {lang}…", flush=True)
        boot_thr = bootstrap_thresholds(vh, n_boot=args.bootstrap, seed=args.seed)
        boot_thr["n_boot"] = args.bootstrap
        boot_fpr = bootstrap_fpr(th, thr, n_boot=args.bootstrap, seed=args.seed + 1)
        boot_fpr["n_boot"] = args.bootstrap

        block = {
            "lang": lang,
            "status": "measured",
            "thr": thr,
            "n_human_val": n_val,
            "fpr_val": fpr_val,
            "fp_val": fp_val,
            "n_human_test": n_te,
            "fpr": fpr_te,
            "fp": fp_te,
            "n_ai_test": n_ai,
            "tpr": tpr_te,
            "tp": tp_te,
            "n_wash": n_w,
            "tpr_wash": tpr_w,
            "tp_wash": tp_w,
            "boot_thr": boot_thr,
            "boot_fpr": boot_fpr,
            "note": "",
        }
        lang_blocks.append(block)
        calib_rows.append({
            "lang": lang,
            "status": "measured",
            "doc": thr,
            "sent": max(0.05, thr - 0.05),
            "fpr": fpr_te,
            "tpr": tpr_te,
            "tpr_wash": tpr_w if n_w else None,
            "n_human": n_te,
            "n_ai": n_ai,
            "n_wash": n_w,
            "note": f"thr from val (n={n_val}); metrics on test",
        })

        lo, hi = clopper_pearson(fp_te, n_te)
        conclusions.append(
            f"{lang}: thr_val={thr:.2f}; FPR_test={pct(fpr_te)} "
            f"[{100*lo:.2f}–{100*hi:.2f}]% (n={n_te}); "
            f"TPR_test={pct(tpr_te)} (n={n_ai})"
            + (f"; TPR_wash={pct(tpr_w)} (n={n_w})" if n_w else "")
            + "."
        )
        if fpr_te == fpr_te and fpr_te > 0.01:
            conclusions.append(
                f"{lang}: **FPR_test={pct(fpr_te)} > 1%** при пороге, выбранном на val — "
                "не занижаем и не подкручиваем порог по test."
            )
        if tpr_te == tpr_te and tpr_te < 0.70:
            conclusions.append(
                f"{lang}: **TPR_test={pct(tpr_te)} < 70%** при FPR≤1% на val — фиксируем честно."
            )
        if boot_thr.get("p05") is not None and boot_thr.get("p95") is not None:
            conclusions.append(
                f"{lang}: bootstrap порога p05–p95 = "
                f"[{boot_thr['p05']:.2f}–{boot_thr['p95']:.2f}] "
                f"(median {boot_thr['median']:.2f})."
            )

    # per-generator on test
    by_gen: dict[str, list[Scored]] = defaultdict(list)
    for s in scored_test_ai:
        by_gen[s.sample.generator].append(s)
    # also wash gens
    for s in scored_wash:
        by_gen[s.sample.generator].append(s)

    thr_by_lang = {
        b["lang"]: b["thr"] for b in lang_blocks if b.get("status") == "measured"
    }
    per_gen: list[dict[str, Any]] = []
    for gen in sorted(by_gen.keys()):
        xs = by_gen[gen]
        tp = 0
        for s in xs:
            thr = thr_by_lang.get(s.sample.lang)
            if thr is None:
                continue
            if s.doc_prob >= thr:
                tp += 1
        # only count samples with known thr
        xs2 = [s for s in xs if s.sample.lang in thr_by_lang]
        n = len(xs2)
        if n == 0:
            continue
        per_gen.append({
            "generator": gen,
            "n": n,
            "tp": tp,
            "tpr": tp / n,
            "in_train": (
                "wash"
                if gen.startswith("wash")
                else ("да" if gen in train_gens else "**нет**")
            ),
        })

    conclusions.append(
        "Holdout из того же распределения, что обучение; "
        "реальную FPR даст только прогон на архиве вуза."
    )

    out_dir = Path(args.out_dir)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", args.org_slug)[:40]
    stamp = date.today().isoformat()
    md_path = out_dir / f"ai_accuracy_{slug}_{stamp}.md"
    pdf_path = out_dir / f"ai_accuracy_{slug}_{stamp}.pdf"

    write_honest_md(
        md_path,
        info=info,
        leak=leak,
        lang_blocks=lang_blocks,
        per_gen=per_gen,
        limitations=limitations,
        conclusions=conclusions,
        n_val_scored=len(scored_val_h),
        n_test_scored=len(scored_test_h) + len(scored_test_ai),
        n_wash=len(scored_wash),
    )
    write_pdf(pdf_path, md_path)
    print(f"Wrote {md_path}")
    if pdf_path.is_file():
        print(f"Wrote {pdf_path}")

    if args.write_calibration:
        calib_path = Path(info.model_dir) / "calibration.json"
        write_calibration_thresholds(calib_path, calib_rows)
        print(f"Updated {calib_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
