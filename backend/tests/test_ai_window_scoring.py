"""Шапка ИИ: окна ~200 слов, без заливки абзаца из одного предложения."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.services.ai_detector import (
    AI_MIN_SCORE_WORDS,
    AI_WINDOW_MIN_WORDS,
    AI_WINDOW_WORDS,
    _ai_windows,
    ai_spans,
    report_ai_spans,
)
from app.services.match_rules import span_coverage_percent as _cov
from app.services.match_rules import span_coverage_percent
from app.services.normalizer import normalize_text

V6 = Path(__file__).resolve().parents[1] / "app" / "ml_model_v6_xlmr_int8"

WIKI_RU = (
    "Фотосинтез (от др.-греч. φῶς — свет и σύνθεσις — соединение, складывание, "
    "связывание, синтез) — сложный химический процесс преобразования энергии видимого "
    "света в энергию химических связей органических веществ при участии фотосинтетических "
    "пигментов. В современной физиологии растений под фотосинтезом чаще понимается "
    "фотоавтотрофная функция — совокупность процессов поглощения, превращения и "
    "использования энергии квантов света в различных эндергонических реакциях, в том числе "
    "превращения углекислого газа в органические вещества. У живых организмов обнаружено "
    "два типа пигментов, способных выполнять функцию фотосинтетических приемников. Эти "
    "пигменты поглощают кванты видимого света и обеспечивают дальнейшее запасание энергии "
    "излучения в виде энергии электрохимического градиента ионов H+ на биологических "
    "мембранах. У подавляющего большинства организмов роль антенн играют хлорофиллы. "
    "В соответствии с этим выделяют хлорофилльный и бесхлорофилльный фотосинтез."
)

WIKI_UZ = (
    "Amir Temur, Temur, Temurbek (toʻliq ismi Amir Temur ibn Amir Taragʻay ibn Amir Barqul) "
    "(1336-yil, 9-aprel, Kesh shahri yaqinidagi Xoja Ilgʻor qishlogʻi — 1405-yil, 18-fevral, "
    "Oʻtror shahri, Samarqandda dafn etilgan) — oʻrta asrning yirik davlat arbobi, buyuk "
    "sarkarda, kuchli, markazlashgan davlat asoschisi, ilm-fan va madaniyat homiysi. "
    "Amir Temurning onasi Takina xonim edi. Otasi Amir Taragʻay esa turkiy barlos urugʻining "
    "oqsoqollaridan hamda Chigʻatoy ulusining eʼtiborli beklaridan hisoblangan. Uning "
    "ajdodlari Kesh viloyatida hokimlik qilishgan. Shu bois Amir Temurning otasi amir "
    "Taragʻay ham yilda bir marotaba Ili daryosi boʻyida xon tomonidan chaqiriladigan "
    "el-yurt beklarining qurultoyiga taklif etilar va u bunday yigʻinlarda muttasil "
    "qatnashar edi. Taragʻaybek piri Shamsuddin Kulolni ayniqsa chuqur ehtirom qilgan. "
    "Keyinchalik shayx Kulol Amir Temurning ham piri boʻlgan."
)

AI_RU = Path(__file__).resolve().parents[1] / "ml/data/ai_v7/original/qwen3/ru/0160.txt"


def test_ai_windows_cover_text_without_overlap():
    text = " ".join(f"слово{i}" for i in range(450))
    wins = _ai_windows(text)
    assert wins
    assert wins[0][0] == 0
    for a, b in zip(wins, wins[1:]):
        assert a[1] <= b[0]
    words = text.split()
    assert AI_WINDOW_WORDS == 200
    assert AI_WINDOW_MIN_WORDS == 120
    assert sum(len(w[2].split()) for w in wins) == len(words)


def _load_v6(monkeypatch):
    if not (V6 / "model.onnx").is_file():
        pytest.skip("нет ml_model_v6_xlmr_int8")
    import app.services.ai_model as model
    from app.config import settings
    from app.services import ai_detector

    monkeypatch.setattr(settings, "AI_MODEL_DIR", str(V6))
    model._loaded = False
    model._available = False
    model._session = None
    ai_detector._AI_SPANS_CACHE.clear()
    if not model._load():
        pytest.skip("v6 ONNX не загрузилась")


def test_wiki_leads_are_not_full_ai(monkeypatch):
    _load_v6(monkeypatch)
    for text, lang in ((WIKI_RU, "ru"), (WIKI_UZ, "uz-Latn")):
        norm = normalize_text(text)
        spans = ai_spans(norm, lang)
        pct = span_coverage_percent(norm, spans)
        assert pct == 0.0, f"{lang} wiki lead ai={pct}"


def test_short_tail_window_not_scored(monkeypatch):
    _load_v6(monkeypatch)
    # 240 слов: окно 200 + хвост 40. Короткий хвост не должен красить документ.
    text = " ".join(["Fotosintez", "yashil", "osimliklarda"] * 80)
    assert len(text.split()) == 240
    wins = _ai_windows(normalize_text(text))
    assert any(len(w[2].split()) < AI_WINDOW_MIN_WORDS for w in wins)
    spans, base = report_ai_spans(normalize_text(text), "uz-Latn")
    for s, e in spans:
        assert len(base[s:e].split()) >= AI_WINDOW_MIN_WORDS


def test_short_text_not_scored(monkeypatch):
    _load_v6(monkeypatch)
    short = " ".join(["Ilmiy", "maqola", "annotatsiyasi"] * 20)  # < 200 слов
    assert len(short.split()) < AI_MIN_SCORE_WORDS
    assert ai_spans(normalize_text(short), "uz-Latn") == []


def test_ai_essay_window_stays_high(monkeypatch):
    _load_v6(monkeypatch)
    if not AI_RU.is_file():
        pytest.skip("нет образца ai_v7")
    text = normalize_text(AI_RU.read_text(encoding="utf-8"))
    spans, base = report_ai_spans(text, "ru")
    pct = _cov(base, spans)
    assert pct >= 70.0, f"AI essay ai={pct}"
