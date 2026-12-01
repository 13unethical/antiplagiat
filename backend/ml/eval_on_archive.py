#!/usr/bin/env python3
"""
Честная оценка ИИ-детектора для вуза (AUDIT §3 / P0-1).

Берёт гарантированно человеческие тексты (архив организации с year < 2022
или JSONL с year), режет на предложения как в проде, гоняет тот же ONNX
(+ temperature из calibration.json). Если в проде эвристика — падает.

Метрики: FPR/TPR по языкам при пороге FPR≤1%; TPR отдельно на обычном ИИ и wash.
Пороги пишутся в calibration.json (--write-calibration).

Пример:
  cd backend
  export AI_MODEL_DIR=./app/ml_model
  python ml/eval_on_archive.py --org-slug demo-holdout \\
      --fallback-human-jsonl ml/data/v3/test.jsonl \\
      --ai-jsonl ml/data/v3/test.jsonl \\
      --train-jsonl ml/data/v3/train.jsonl \\
      --wash-dir ml/data/ai_v2 \\
      --max-humans 80 --max-ai 120 --doc-only \\
      --write-calibration

Отчёт: ../reports/ai_accuracy_<org>_<YYYY-MM-DD>.md (+ .pdf)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.ai_detector import _sentences, _words  # noqa: E402
from app.services.ai_model import (  # noqa: E402
    DEFAULT_DOC_THRESHOLD,
    DEFAULT_SENT_THRESHOLD,
    get_model_info,
    predict_ai_prob,
    require_onnx,
)

LANGS = ("ru", "uz-Latn", "uz-Cyrl", "en")
CUTOFF = date(2022, 11, 1)


@dataclass
class Sample:
    text: str
    lang: str
    label: int  # 0 human, 1 AI
    generator: str = "human"
    doc_id: str = ""
    year: Optional[int] = None
    source: str = ""


@dataclass
class Scored:
    sample: Sample
    doc_prob: float
    sent_probs: list[float] = field(default_factory=list)


def _norm_lang(lang: str | None) -> str:
    if not lang:
        return "other"
    l = lang.strip()
    if l in LANGS:
        return l
    if l.lower() in ("uz", "uzb", "uzbek"):
        return "uz-Latn"
    if l.lower().startswith("uz") and "cyr" in l.lower():
        return "uz-Cyrl"
    if l.lower().startswith("uz"):
        return "uz-Latn"
    return l


def _parse_year(val: Any) -> Optional[int]:
    if val is None or val == "":
        return None
    try:
        y = int(str(val).strip()[:4])
        return y if 1900 <= y <= 2100 else None
    except ValueError:
        return None


def _is_pre_chatgpt(year: Optional[int], created: Optional[datetime] = None) -> bool:
    if year is not None:
        return year < 2022  # 2022 целиком до ноября не гарантируем → только <2022
    if created is not None:
        d = created.date() if hasattr(created, "date") else created
        return d < CUTOFF
    return False


def load_jsonl(path: Path, *, humans_only_pre2022: bool = False, ai_only: bool = False) -> list[Sample]:
    rows: list[Sample] = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        label = int(r.get("label", 0))
        if humans_only_pre2022 and label != 0:
            continue
        if ai_only and label != 1:
            continue
        year = _parse_year(r.get("year"))
        if humans_only_pre2022 and not _is_pre_chatgpt(year):
            # human без года: для fallback holdout допускаем только если явно year
            if year is None and not r.get("allow_undated"):
                continue
        text = (r.get("text") or "").strip()
        if len(text) < 100:
            continue
        rows.append(
            Sample(
                text=text,
                lang=_norm_lang(r.get("lang")),
                label=label,
                generator=str(r.get("generator") or ("human" if label == 0 else "unknown")),
                doc_id=str(r.get("doc_id") or ""),
                year=year,
                source=str(path),
            )
        )
    return rows


def load_wash_dir(wash_root: Path, limit_per_chain: int = 80) -> list[Sample]:
    """ai_v2/wash-*/*.txt + meta.json → Sample(label=1, generator=wash-...)."""
    out: list[Sample] = []
    if not wash_root.is_dir():
        return out
    for chain_dir in sorted(wash_root.glob("wash-*")):
        if not chain_dir.is_dir():
            continue
        gen = chain_dir.name  # wash-ru-en-ru
        n = 0
        for txt in sorted(chain_dir.rglob("*.txt")):
            if n >= limit_per_chain:
                break
            text = txt.read_text(encoding="utf-8", errors="replace").strip()
            if len(text) < 100:
                continue
            lang = "ru"
            # path .../wash-uz-en-uz/uz-Latn/ or /ru/
            parts = txt.parts
            for p in parts:
                if p in LANGS or p in ("uz", "uz_latin", "uz_cyrillic"):
                    lang = _norm_lang(p.replace("uz_latin", "uz-Latn").replace("uz_cyrillic", "uz-Cyrl"))
                    break
            if "uz" in gen and lang == "ru":
                # chain name wash-uz-* → prefer uz-Latn
                lang = "uz-Latn"
            out.append(
                Sample(
                    text=text,
                    lang=lang,
                    label=1,
                    generator=gen,
                    doc_id=f"wash:{txt}",
                    source=str(txt),
                )
            )
            n += 1
    return out


def train_generators(train_jsonl: Optional[Path]) -> set[str]:
    seen: set[str] = set()
    if not train_jsonl or not train_jsonl.is_file():
        return seen
    for line in train_jsonl.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if int(r.get("label", 0)) == 1:
            g = str(r.get("generator") or "")
            if g and not g.startswith("wash"):
                seen.add(g)
    return seen


async def load_archive_humans(org_id: uuid.UUID) -> list[Sample]:
    from sqlalchemy import select

    from app.database import AsyncSessionLocal
    from app.models.corpus import CorpusDocument

    out: list[Sample] = []
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(CorpusDocument).where(
                    CorpusDocument.org_id == org_id,
                    CorpusDocument.source_type == "archive",
                    CorpusDocument.content.is_not(None),
                )
            )
        ).scalars().all()
        for r in rows:
            if not _is_pre_chatgpt(r.year, r.created_at):
                continue
            text = (r.content or "").strip()
            if len(text) < 100:
                continue
            out.append(
                Sample(
                    text=text,
                    lang=_norm_lang(r.language),
                    label=0,
                    generator="human",
                    doc_id=str(r.id),
                    year=r.year,
                    source="archive",
                )
            )
    return out


def score_sample(
    sample: Sample,
    *,
    doc_max_len: int = 512,
    score_sentences: bool = True,
    max_sents: int = 40,
) -> Optional[Scored]:
    p = predict_ai_prob(sample.text, max_len=doc_max_len)
    if p is None:
        return None
    sent_probs: list[float] = []
    if score_sentences:
        n = 0
        for _, _, s in _sentences(sample.text):
            if len(_words(s)) < 8:
                continue
            sp = predict_ai_prob(s, max_len=256)
            if sp is not None:
                sent_probs.append(sp)
                n += 1
            if n >= max_sents:
                break
    return Scored(sample=sample, doc_prob=p, sent_probs=sent_probs)


def fpr_at(scored: list[Scored], thr: float, *, level: str) -> tuple[float, int, int]:
    """FPR on humans. level=doc|sent. Returns (rate, fp, n)."""
    humans = [s for s in scored if s.sample.label == 0]
    if level == "doc":
        n = len(humans)
        fp = sum(1 for s in humans if s.doc_prob >= thr)
    else:
        n = sum(len(s.sent_probs) for s in humans)
        fp = sum(1 for s in humans for p in s.sent_probs if p >= thr)
    rate = (fp / n) if n else float("nan")
    return rate, fp, n


def tpr_at(scored: list[Scored], thr: float, *, level: str = "doc") -> tuple[float, int, int]:
    ais = [s for s in scored if s.sample.label == 1]
    if level == "doc":
        n = len(ais)
        tp = sum(1 for s in ais if s.doc_prob >= thr)
    else:
        n = sum(len(s.sent_probs) for s in ais)
        tp = sum(1 for s in ais for p in s.sent_probs if p >= thr)
    return ((tp / n) if n else float("nan")), tp, n


def recommend_threshold(
    scored: list[Scored],
    *,
    current: float = 0.50,
    target_fpr: float = 0.01,
    level: str = "doc",
) -> Optional[float]:
    """Минимальный порог с FPR ≤ target (максимизирует TPR при ограничении FPR).

    Скан 0.01…0.99. `current` не используется для выбора (оставлен для совместимости CLI).
    """
    del current  # порог выбираем заново по срезу
    humans = [s for s in scored if s.sample.label == 0]
    if not humans:
        return None
    _, _, n = fpr_at(scored, 0.99, level=level)
    if n == 0:
        return None
    for i in range(1, 100):
        thr = i / 100.0
        rate, _, _ = fpr_at(scored, thr, level=level)
        if rate == rate and rate <= target_fpr:
            return thr
    return None


def _is_wash(s: Scored) -> bool:
    return str(s.sample.generator or "").startswith("wash")


def compute_lang_threshold_row(
    lang: str,
    humans: list[Scored],
    ais: list[Scored],
    *,
    min_humans: int = 20,
) -> dict[str, Any]:
    """Одна строка сводки: порог / FPR / TPR / TPR wash / статус."""
    wash = [s for s in ais if _is_wash(s)]
    plain = [s for s in ais if not _is_wash(s)]
    if len(humans) < min_humans:
        return {
            "lang": lang,
            "doc": None,
            "sent": None,
            "fpr": None,
            "tpr": None,
            "tpr_wash": None,
            "n_human": len(humans),
            "n_ai": len(plain),
            "n_wash": len(wash),
            "status": "experimental",
            "note": f"недостаточно human (n={len(humans)}) для замера FPR≤1%",
        }
    thr = recommend_threshold(humans, target_fpr=0.01, level="doc")
    if thr is None:
        return {
            "lang": lang,
            "doc": None,
            "sent": None,
            "fpr": fpr_at(humans, 0.99, level="doc")[0],
            "tpr": None,
            "tpr_wash": None,
            "n_human": len(humans),
            "n_ai": len(plain),
            "n_wash": len(wash),
            "status": "experimental",
            "note": "FPR>1% даже при пороге 0.99",
        }
    fr, _, _ = fpr_at(humans, thr, level="doc")
    tr, _, _ = tpr_at(plain, thr, level="doc") if plain else (float("nan"), 0, 0)
    tw, _, _ = tpr_at(wash, thr, level="doc") if wash else (float("nan"), 0, 0)
    sent_thr = recommend_threshold(humans, target_fpr=0.01, level="sent")
    if sent_thr is None:
        sent_thr = max(0.05, thr - 0.05)
    return {
        "lang": lang,
        "doc": thr,
        "sent": float(sent_thr),
        "fpr": fr,
        "tpr": tr,
        "tpr_wash": tw,
        "n_human": len(humans),
        "n_ai": len(plain),
        "n_wash": len(wash),
        "status": "measured",
        "note": "",
    }


def pct(x: float) -> str:
    if x != x:
        return "н/д"
    return f"{100 * x:.2f}%"


def write_markdown(
    path: Path,
    *,
    org_label: str,
    info,
    human_src: str,
    n_human: int,
    n_ai: int,
    lang_rows: list[dict[str, Any]],
    by_lang_human: dict[str, list[Scored]],
    by_lang_ai: dict[str, list[Scored]],
    all_human: list[Scored],
    all_ai: list[Scored],
    seen_gens: set[str],
    recommendations: list[str],
    limitations: list[str],
    score_sents: bool,
) -> None:
    lines: list[str] = []
    lines.append("# Отчёт о точности ИИ-детектора Markly")
    lines.append("")
    lines.append(f"**Организация / срез:** {org_label}  ")
    lines.append(f"**Дата отчёта:** {date.today().isoformat()}  ")
    lines.append(f"**Модель:** `{info.version}` (backbone: `{info.backbone or '—'}`)  ")
    lines.append(f"**Калибровка temperature:** {info.temperature:.4f}  ")
    lines.append(
        "**Пороги:** по языкам в `calibration.json` → `thresholds_by_lang` "
        "(минимальный doc-порог с FPR≤1% на human-срезе)."
    )
    lines.append("")
    lines.append("## Сводка порогов (читать первым)")
    lines.append("")
    lines.append(
        "| Язык | Порог (doc) | FPR | TPR (обычный ИИ) | TPR на wash | Статус |"
    )
    lines.append("|---|---:|---:|---:|---:|---|")
    for row in lang_rows:
        lang = row["lang"]
        status = "измерено" if row["status"] == "measured" else "экспериментально"
        if row["status"] != "measured" or row.get("doc") is None:
            lines.append(
                f"| {lang} | — | — | — | — | {status} |"
            )
            continue
        tw = pct(row["tpr_wash"]) if row.get("n_wash") else "н/д (нет wash)"
        lines.append(
            f"| {lang} | **{row['doc']:.2f}** | {pct(row['fpr'])} | "
            f"{pct(row['tpr'])} | {tw} | {status} |"
        )
    lines.append("")
    lines.append("## Что проверяли")
    lines.append("")
    lines.append(
        f"- Человеческие тексты: **{n_human}** документов из `{human_src}` "
        f"с датой **до ноября 2022** (год < 2022) — до массового ChatGPT."
    )
    n_wash = sum(1 for s in all_ai if _is_wash(s))
    n_plain = n_ai - n_wash
    lines.append(
        f"- ИИ-тексты: **{n_plain}** обычных (holdout) + **{n_wash}** wash-цепочек "
        f"(если `--wash-dir`)."
    )
    lines.append(
        "- Фрагментация как в проде: документ целиком → `predict_ai_prob` (max_len=512)"
        + (
            "; предложения — тем же сплиттером, что подсветка (max_len=256)."
            if score_sents
            else " (`--doc-only`: предложения не считались)."
        )
    )
    lines.append(
        "- Эвристика `heuristic-v1` **не использовалась** (скрипт падает, если ONNX недоступен)."
    )
    lines.append("")
    lines.append("## Ограничения (читать обязательно)")
    lines.append("")
    for lim in limitations:
        lines.append(f"- {lim}")
    if not limitations:
        lines.append("- Явных ограничений по срезу не зафиксировано.")
    lines.append("")
    lines.append("## Ложные срабатывания на человеческих текстах (FPR) при пороге языка")
    lines.append("")
    lines.append("| Язык | Документов | Порог | FPR документ | Предложений | FPR предложение |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    row_by = {r["lang"]: r for r in lang_rows}
    for lang in LANGS:
        hs = by_lang_human.get(lang, [])
        row = row_by.get(lang) or {}
        thr = row.get("doc")
        sent_thr = row.get("sent")
        if not hs or thr is None:
            lines.append(f"| {lang} | {len(hs)} | — | — | — | — |")
            continue
        d_rate, d_fp, d_n = fpr_at(hs, float(thr), level="doc")
        if score_sents and sent_thr is not None:
            s_rate, s_fp, s_n = fpr_at(hs, float(sent_thr), level="sent")
            s_cell = f"{pct(s_rate)} ({s_fp}/{s_n})"
        else:
            s_n = sum(len(s.sent_probs) for s in hs)
            s_cell = "н/д" if not score_sents else "—"
        lines.append(
            f"| {lang} | {d_n} | {float(thr):.2f} | {pct(d_rate)} ({d_fp}/{d_n}) | {s_n} | {s_cell} |"
        )
    lines.append("")
    lines.append("## Пойманный ИИ (TPR) при пороге языка")
    lines.append("")
    lines.append("| Язык | Обычный ИИ (n) | TPR | Wash (n) | TPR wash |")
    lines.append("|---|---:|---:|---:|---:|")
    for lang in LANGS:
        row = row_by.get(lang) or {}
        thr = row.get("doc")
        ais = by_lang_ai.get(lang, [])
        plain = [s for s in ais if not _is_wash(s)]
        wash = [s for s in ais if _is_wash(s)]
        if thr is None:
            lines.append(f"| {lang} | {len(plain)} | — | {len(wash)} | — |")
            continue
        tr, tp, nn = tpr_at(plain, float(thr), level="doc") if plain else (float("nan"), 0, 0)
        tw, tpw, nw = tpr_at(wash, float(thr), level="doc") if wash else (float("nan"), 0, 0)
        lines.append(
            f"| {lang} | {nn} | {pct(tr)} ({tp}/{nn}) | {nw} | "
            f"{pct(tw) + f' ({tpw}/{nw})' if nw else 'н/д'} |"
        )
    lines.append("")

    # by generator — порог языка документа
    by_gen: dict[str, list[Scored]] = defaultdict(list)
    for s in all_ai:
        by_gen[s.sample.generator].append(s)
    lines.append("### По генераторам")
    lines.append("")
    lines.append("| Генератор | n | TPR@порог языка | В обучении? |")
    lines.append("|---|---:|---:|---|")
    for gen in sorted(by_gen.keys()):
        xs = by_gen[gen]
        # TPR с порогом языка каждого документа
        tp = 0
        for s in xs:
            thr = (row_by.get(s.sample.lang) or {}).get("doc")
            if thr is None:
                thr = 0.50
            if s.doc_prob >= float(thr):
                tp += 1
        nn = len(xs)
        tr = tp / nn if nn else float("nan")
        if gen.startswith("wash"):
            trained = "wash (атака переводом)"
        elif gen in seen_gens:
            trained = "да"
        else:
            trained = "**нет (leave-one-model-out)**"
        lines.append(f"| `{gen}` | {nn} | {pct(tr)} ({tp}/{nn}) | {trained} |")
    lines.append("")

    unseen = [
        s for s in all_ai
        if not s.sample.generator.startswith("wash") and s.sample.generator not in seen_gens
    ]
    wash_all = [s for s in all_ai if _is_wash(s)]
    lines.append("### Сводка по трудным кейсам")
    lines.append("")
    if unseen:
        tp = sum(
            1 for s in unseen
            if s.doc_prob >= float((row_by.get(s.sample.lang) or {}).get("doc") or 0.50)
        )
        nn = len(unseen)
        lines.append(f"- Генераторы **вне train**: n={nn}, TPR={pct(tp/nn if nn else float('nan'))} ({tp}/{nn})")
    else:
        lines.append("- Генераторы вне train: нет в этой выборке (все генераторы встречались в train.jsonl).")
    if wash_all:
        tp = sum(
            1 for s in wash_all
            if s.doc_prob >= float((row_by.get(s.sample.lang) or {}).get("doc") or 0.50)
        )
        nn = len(wash_all)
        lines.append(f"- **Wash / машинный перевод** (цепочки `wash-*`): n={nn}, TPR={pct(tp/nn if nn else float('nan'))} ({tp}/{nn})")
    else:
        lines.append("- Wash-цепочки: не загружены или пусты (`--wash-dir`).")
    lines.append("")

    lines.append("## Выводы")
    lines.append("")
    for r in recommendations:
        lines.append(f"- {r}")
    # Honest TPR < 70%
    for row in lang_rows:
        if row.get("status") != "measured" or row.get("doc") is None:
            continue
        tr = row.get("tpr")
        if tr == tr and tr is not None and tr < 0.70:
            lines.append(
                f"- **{row['lang']}:** при пороге {row['doc']:.2f} (FPR≤1%) "
                f"TPR на обычном ИИ = **{pct(tr)} < 70%** — для комиссии это слабое "
                f"покрытие; не завышаем и не подменяем метрику общим порогом."
            )
        tw = row.get("tpr_wash")
        if row.get("n_wash") and tw == tw and tw is not None and tw < 0.70:
            lines.append(
                f"- **{row['lang']} (wash):** при том же пороге TPR на wash = "
                f"**{pct(tw)} < 70%** — обход через перевод часто проходит."
            )
    for row in lang_rows:
        if row.get("status") == "experimental":
            lines.append(
                f"- **{row['lang']}:** статус *экспериментально* — в UI/отчёте проверки "
                f"показывается «экспериментальная оценка» без крупного % как основного результата."
            )
    lines.append("")
    lines.append("---")
    lines.append(
        "*Отчёт сгенерирован `ml/eval_on_archive.py`. Цифры не завышены: "
        "если TPR при FPR≤1% < 70% или язык без замера — это указано явно.*"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_calibration_thresholds(
    calib_path: Path,
    lang_rows: list[dict[str, Any]],
) -> None:
    """Обновить thresholds_by_lang (+ fallback doc/sent) в calibration.json."""
    data: dict[str, Any] = {}
    if calib_path.is_file():
        data = json.loads(calib_path.read_text(encoding="utf-8"))
    by_lang: dict[str, Any] = {}
    measured_docs: list[float] = []
    for row in lang_rows:
        lang = row["lang"]
        entry: dict[str, Any] = {
            "status": row["status"],
            "n_human": row.get("n_human", 0),
            "n_ai": row.get("n_ai", 0),
            "n_wash": row.get("n_wash", 0),
            "evaluated_at": date.today().isoformat(),
        }
        if row.get("note"):
            entry["note"] = row["note"]
        if row["status"] == "measured" and row.get("doc") is not None:
            entry["doc"] = float(row["doc"])
            entry["sent"] = float(row.get("sent") or max(0.05, float(row["doc"]) - 0.05))
            entry["fpr"] = None if row.get("fpr") != row.get("fpr") else round(float(row["fpr"]), 4)
            entry["tpr"] = None if row.get("tpr") != row.get("tpr") else round(float(row["tpr"]), 4)
            if row.get("n_wash"):
                entry["tpr_wash"] = (
                    None if row.get("tpr_wash") != row.get("tpr_wash")
                    else round(float(row["tpr_wash"]), 4)
                )
            measured_docs.append(float(row["doc"]))
        by_lang[lang] = entry
    data["thresholds_by_lang"] = by_lang
    if measured_docs:
        # Глобальный fallback = max измеренных (строже), чтобы не занижать FPR
        data["doc_threshold"] = max(measured_docs)
        data["sent_threshold"] = max(0.05, data["doc_threshold"] - 0.05)
    data["thresholds_note"] = (
        "Per-language doc thresholds: minimal thr with FPR≤1% on pre-2022 humans. "
        "status=experimental → UI shows experimental assessment, no primary AI %."
    )
    calib_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_pdf(path: Path, md_path: Path) -> None:
    """Простой PDF для комиссии (reportlab)."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError as exc:
        print(f"PDF skipped (reportlab): {exc}", file=sys.stderr)
        return

    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "T", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=14, spaceAfter=8
    )
    h2 = ParagraphStyle(
        "H2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=11, spaceBefore=10, spaceAfter=4
    )
    body = ParagraphStyle(
        "B", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=12
    )

    def esc(s: str) -> str:
        return (
            s.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    story = []
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            story.append(Paragraph(esc(line[2:]), title))
        elif line.startswith("## "):
            story.append(Paragraph(esc(line[3:]), h2))
        elif line.startswith("### "):
            story.append(Paragraph(esc(line[4:]), h2))
        elif line.startswith("|"):
            story.append(Paragraph(esc(line), body))
        elif line.startswith("- "):
            story.append(Paragraph("• " + esc(line[2:]), body))
        elif line.strip() == "---":
            story.append(Spacer(1, 4 * mm))
        elif line.strip():
            story.append(Paragraph(esc(line), body))
        else:
            story.append(Spacer(1, 2 * mm))

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Markly AI detector accuracy",
    )
    doc.build(story)


async def _amain(args: argparse.Namespace) -> int:
    info = require_onnx()
    # Глобальные CLI-override больше не задают единый прод-порог; пороги — по языкам.
    _ = args.doc_threshold, args.sent_threshold

    humans: list[Sample] = []
    human_src = ""
    org_label = args.org_slug or "unknown"

    if args.org_id:
        oid = uuid.UUID(args.org_id)
        org_label = args.org_slug or str(oid)[:8]
        humans = await load_archive_humans(oid)
        human_src = f"archive org_id={oid} (year<2022)"
        print(f"Archive humans (pre-2022): {len(humans)}")

    if len(humans) < args.min_humans and args.fallback_human_jsonl:
        fb = load_jsonl(Path(args.fallback_human_jsonl), humans_only_pre2022=True)
        print(f"Fallback human JSONL pre-2022: {len(fb)}")
        if not humans:
            humans = fb
            human_src = f"fallback JSONL {args.fallback_human_jsonl} (year<2022)"
        else:
            humans = humans + fb
            human_src += f" + fallback {args.fallback_human_jsonl}"

    if len(humans) < args.min_humans:
        # last resort: humans from jsonl without year filter, but mark limitation
        if args.fallback_human_jsonl:
            all_h = [
                s
                for s in load_jsonl(Path(args.fallback_human_jsonl))
                if s.label == 0
            ]
            print(
                f"WARNING: only {len(humans)} dated pre-2022 humans; "
                f"using {len(all_h)} undated/any-year humans with explicit limitation"
            )
            humans = all_h
            human_src = f"JSONL {args.fallback_human_jsonl} (НЕ все до Nov 2022 — см. ограничения)"
        else:
            print(
                f"ERROR: need ≥{args.min_humans} human docs, got {len(humans)}. "
                "Загрузите архив вуза (year<2022) или --fallback-human-jsonl.",
                file=sys.stderr,
            )
            return 2

    # wash отдельно от holdout: --max-ai режет только обычный ИИ
    wash_ais: list[Sample] = []
    if args.wash_dir:
        wash_ais = load_wash_dir(Path(args.wash_dir), limit_per_chain=args.wash_limit)
    plain_ais: list[Sample] = []
    if args.ai_jsonl:
        plain_ais = load_jsonl(Path(args.ai_jsonl), ai_only=True)
    if args.max_ai and len(plain_ais) > args.max_ai:
        plain_ais = plain_ais[: args.max_ai]
    ais: list[Sample] = wash_ais + plain_ais

    seen_gens = train_generators(Path(args.train_jsonl) if args.train_jsonl else None)

    limitations: list[str] = []
    recommendations: list[str] = []

    # language coverage
    h_langs = {s.lang for s in humans}
    for lang in LANGS:
        if lang not in h_langs:
            limitations.append(f"Язык **{lang}**: в человеческом срезе нет документов — FPR не измерен.")
    if "uz-Cyrl" not in (info.calib.get("val_per_lang") or {}):
        limitations.append(
            "**uz-Cyrl не входил в обучение/калибровку текущей ONNX-модели** "
            "(в calibration.json нет val_per_lang.uz-Cyrl). Метрики по uz-Cyrl, "
            "если появятся тексты, нельзя считать надёжными."
        )
    if "year<2022" not in human_src and "НЕ все" in human_src:
        limitations.append(
            "Часть человеческих текстов **без подтверждённой даты до Nov 2022** — "
            "риск загрязнения ИИ-текстами. Для договора с вузом нужен архив с year."
        )
    if not plain_ais:
        limitations.append("ИИ-holdout не загружен — TPR на обычном ИИ не посчитан.")
    if not wash_ais:
        limitations.append("Wash-цепочки не загружены — TPR на wash не посчитан.")
    if not seen_gens:
        limitations.append(
            "train.jsonl не передан — нельзя пометить leave-one-model-out генераторы."
        )
    if args.doc_only:
        limitations.append(
            "Запуск с `--doc-only`: FPR на уровне предложений не считался "
            "(только документный score, как основной % в API)."
        )

    if args.max_humans and len(humans) > args.max_humans:
        # Равномерно по языкам (как в demo-holdout: ~40 ru + ~40 uz-Latn)
        by_l: dict[str, list[Sample]] = defaultdict(list)
        for s in humans:
            by_l[s.lang].append(s)
        langs_present = [l for l in LANGS if by_l[l]] or list(by_l.keys())
        per = max(1, args.max_humans // max(1, len(langs_present)))
        picked: list[Sample] = []
        for lang in langs_present:
            picked.extend(by_l[lang][:per])
        humans = picked[: args.max_humans]

    score_sents = not args.doc_only
    print(
        f"Scoring humans={len(humans)} ai={len(ais)} with {info.version} "
        f"(sentences={'on' if score_sents else 'off'})…"
    )
    scored_h: list[Scored] = []
    scored_a: list[Scored] = []
    for i, s in enumerate(humans):
        sc = score_sample(s, score_sentences=score_sents, max_sents=args.max_sents)
        if sc:
            scored_h.append(sc)
        if (i + 1) % 20 == 0:
            print(f"  human {i+1}/{len(humans)}", flush=True)
    for i, s in enumerate(ais):
        sc = score_sample(s, score_sentences=score_sents, max_sents=args.max_sents)
        if sc:
            scored_a.append(sc)
        if (i + 1) % 20 == 0:
            print(f"  ai {i+1}/{len(ais)}", flush=True)

    by_lang_h: dict[str, list[Scored]] = defaultdict(list)
    by_lang_a: dict[str, list[Scored]] = defaultdict(list)
    for s in scored_h:
        by_lang_h[s.sample.lang].append(s)
    for s in scored_a:
        by_lang_a[s.sample.lang].append(s)

    lang_rows: list[dict[str, Any]] = []
    for lang in LANGS:
        lang_rows.append(
            compute_lang_threshold_row(
                lang,
                by_lang_h.get(lang, []),
                by_lang_a.get(lang, []),
                min_humans=20,
            )
        )

    for row in lang_rows:
        if row["status"] == "measured" and row.get("doc") is not None:
            recommendations.append(
                f"{row['lang']}: порог doc={row['doc']:.2f} → FPR={pct(row['fpr'])}, "
                f"TPR(обычный)={pct(row['tpr'])}"
                + (
                    f", TPR(wash)={pct(row['tpr_wash'])} (n={row['n_wash']})"
                    if row.get("n_wash")
                    else ", wash не измерен"
                )
                + "."
            )
        else:
            recommendations.append(
                f"{row['lang']}: экспериментально — {row.get('note') or 'нет замера FPR'}."
            )

    out_dir = Path(args.out_dir)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", org_label)[:40]
    stamp = date.today().isoformat()
    md_path = out_dir / f"ai_accuracy_{slug}_{stamp}.md"
    pdf_path = out_dir / f"ai_accuracy_{slug}_{stamp}.pdf"

    write_markdown(
        md_path,
        org_label=org_label,
        info=info,
        human_src=human_src,
        n_human=len(scored_h),
        n_ai=len(scored_a),
        lang_rows=lang_rows,
        by_lang_human=by_lang_h,
        by_lang_ai=by_lang_a,
        all_human=scored_h,
        all_ai=scored_a,
        seen_gens=seen_gens,
        recommendations=recommendations,
        limitations=limitations,
        score_sents=score_sents,
    )
    write_pdf(pdf_path, md_path)
    print(f"Wrote {md_path}")
    if pdf_path.is_file():
        print(f"Wrote {pdf_path}")

    if args.write_calibration:
        calib_path = Path(info.model_dir) / "calibration.json"
        write_calibration_thresholds(calib_path, lang_rows)
        print(f"Updated {calib_path}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description="Honest AI-detector accuracy report for universities")
    ap.add_argument("--org-id", default=None, help="UUID организации (архив source_type=archive)")
    ap.add_argument("--org-slug", default=None, help="Короткое имя для файла отчёта")
    ap.add_argument("--fallback-human-jsonl", default=None, help="JSONL людей, если архив пуст")
    ap.add_argument("--ai-jsonl", default=None, help="Holdout ИИ JSONL (label=1)")
    ap.add_argument("--train-jsonl", default=None, help="Train JSONL — чтобы пометить unseen generators")
    ap.add_argument("--wash-dir", default=None, help="Каталог ai_v2 с подпапками wash-*")
    ap.add_argument("--wash-limit", type=int, default=60)
    ap.add_argument("--min-humans", type=int, default=30)
    ap.add_argument("--max-humans", type=int, default=0, help="0 = all")
    ap.add_argument("--max-ai", type=int, default=0, help="0 = all")
    ap.add_argument("--doc-only", action="store_true", help="Не считать FPR по предложениям (быстрее)")
    ap.add_argument("--max-sents", type=int, default=25, help="Макс. предложений на документ")
    ap.add_argument("--doc-threshold", type=float, default=None, help="Override doc threshold")
    ap.add_argument("--sent-threshold", type=float, default=None)
    ap.add_argument(
        "--out-dir",
        default=str(ROOT.parent / "reports"),
        help="Куда писать ai_accuracy_*.md/pdf",
    )
    ap.add_argument(
        "--write-calibration",
        action="store_true",
        help="Записать thresholds_by_lang в AI_MODEL_DIR/calibration.json",
    )
    args = ap.parse_args()
    # ensure model dir from env is visible
    raise SystemExit(asyncio.run(_amain(args)))


if __name__ == "__main__":
    main()
