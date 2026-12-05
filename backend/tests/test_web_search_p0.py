"""AUDIT P0-2 / P0-3 / P1-1: Brave retry/limits, PII scrub, status notes, mocks."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import httpx
import pytest

from app.config import settings
from app.services import web_rate_limit
from app.services.match_rules import MatchOptions, is_template_phrase
from app.services.stop_phrases import contains_stop_phrase
from app.services.web_search import (
    WEB_DISABLED_NOTE,
    WEB_PAYMENT_NOTE,
    WEB_UNAVAILABLE_NOTE,
    is_payment_search_error,
    BraveSearchError,
    _brave_search_once,
    brave_search,
    run_web_search,
    scrub_pii_for_web,
    select_rare_fragments,
)


@pytest.fixture(autouse=True)
def _reset_limits(monkeypatch):
    web_rate_limit.reset_memory_limits_for_tests()
    monkeypatch.setattr(web_rate_limit, "_redis", lambda: None)
    monkeypatch.setattr(settings, "WEB_SEARCH_QPS", 100.0)
    monkeypatch.setattr(settings, "WEB_SEARCH_DAILY_LIMIT_ORG", 10000)
    monkeypatch.setattr(settings, "WEB_SEARCH_DAILY_LIMIT_PLATFORM", 100000)
    monkeypatch.setattr(settings, "WEB_SEARCH_MAX_RETRIES", 2)
    monkeypatch.setattr(settings, "WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(settings, "BRAVE_API_KEY", "test-key")
    monkeypatch.setattr(settings, "WEB_SEARCH_MAX_QUERIES", 5)
    monkeypatch.setattr(settings, "WEB_SEARCH_MAX_URLS", 3)


# ─── Стоп-фразы общие ────────────────────────────────────────────────────────

def test_shared_stop_phrases_ru_uz():
    assert contains_stop_phrase("Актуальность темы данной работы высока")
    assert contains_stop_phrase("Mavzuning dolzarbligi shu bilan belgilanadi")
    assert contains_stop_phrase("Kirish")
    assert contains_stop_phrase("Xulosa")
    assert contains_stop_phrase("Введение")
    assert not contains_stop_phrase(
        "Эмпирический анализ показывает рост производительности труда на заводах"
    )
    assert not contains_stop_phrase(
        "Ushbu bobda muallif o'z tadqiqot usullarini batafsil bayon qiladi"
    )
    assert is_template_phrase("Актуальность темы обусловлена ростом экспорта")


# ─── PII scrub ───────────────────────────────────────────────────────────────

def test_scrub_pii_email_phone_fio():
    raw = (
        "Автор Иванов И.И. пишет: student@mail.ru, тел. +998 90 123-45-67. "
        "Экономика региона развивается быстро и стабильно в последние годы."
    )
    clean = scrub_pii_for_web(raw, student_name="Иванов Иван")
    assert "mail.ru" not in clean
    assert "123-45-67" not in clean
    assert "Иванов" not in clean
    assert "Экономика региона" in clean


# ─── Brave mocks: 429, timeout, empty ────────────────────────────────────────

def test_brave_429_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    class Resp:
        def __init__(self, code, headers=None, payload=None):
            self.status_code = code
            self.headers = headers or {}
            self._payload = payload or {}

        def json(self):
            return self._payload

    def fake_get(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return Resp(429, headers={"Retry-After": "0.01"})
        return Resp(200, payload={"web": {"results": [{"url": "https://a.example/x", "title": "T"}]}})

    monkeypatch.setattr("httpx.get", fake_get)
    monkeypatch.setattr(
        "app.services.web_search.time.sleep", lambda *_a, **_k: None
    )
    out = brave_search("длинный уникальный запрос про экономику", "key", max_retries=2)
    assert calls["n"] == 2
    assert out[0]["url"].startswith("https://a.example")


def test_brave_429_exhausted(monkeypatch):
    def always_429(*args, **kwargs):
        class R:
            status_code = 429
            headers = {"Retry-After": "0.01"}

            def json(self):
                return {}

        return R()

    monkeypatch.setattr("httpx.get", always_429)
    monkeypatch.setattr("app.services.web_search.time.sleep", lambda *_a, **_k: None)
    with pytest.raises(BraveSearchError) as ei:
        brave_search("query", "key", max_retries=1)
    assert ei.value.status_code == 429


def test_brave_timeout(monkeypatch):
    def boom(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr("httpx.get", boom)
    monkeypatch.setattr("app.services.web_search.time.sleep", lambda *_a, **_k: None)
    with pytest.raises(BraveSearchError) as ei:
        brave_search("query", "key", max_retries=0)
    assert "timeout" in str(ei.value).lower()


def test_brave_empty_results(monkeypatch):
    class R:
        status_code = 200
        headers = {}

        def json(self):
            return {"web": {"results": []}}

    monkeypatch.setattr("httpx.get", lambda *a, **k: R())
    assert brave_search("query", "key", max_retries=0) == []


def test_is_payment_search_error():
    assert is_payment_search_error(BraveSearchError("x", status_code=402))
    assert is_payment_search_error(message="Not enough credits")
    assert is_payment_search_error(message='{"code":"CREDIT_EXHAUSTED"}')
    assert not is_payment_search_error(BraveSearchError("timeout", status_code=504, retryable=True))


def test_run_web_search_unavailable_note_without_key(monkeypatch):
    monkeypatch.setattr(settings, "BRAVE_API_KEY", "")
    text = (
        "Уникальное предложение про промышленность региона и рост экспорта "
        "в современных условиях рынка труда и инвестиций. "
        "Ещё одно редкое предложение про логистику и цепочки поставок в Центральной Азии."
    )
    result = run_web_search(text, "ru", org_web_search_enabled=True)
    assert result.status == "unavailable"
    assert result.note == WEB_UNAVAILABLE_NOTE
    assert result.matches == []


def test_run_web_search_disabled_by_org():
    text = "Любой текст достаточно длинный для фрагментов экономики региона."
    result = run_web_search(text, "ru", org_web_search_enabled=False)
    assert result.status == "disabled"
    assert result.note == WEB_DISABLED_NOTE


def test_run_web_search_brave_all_fail_sets_unavailable(monkeypatch):
    long = (
        "Эмпирический анализ показывает рост производительности труда на заводах "
        "в Ферганской долине за последние десять лет существенно. "
        "Логистические цепочки поставок хлопка требуют модернизации инфраструктуры."
    )

    def fail(*a, **k):
        raise BraveSearchError("timeout", retryable=True)

    monkeypatch.setattr("app.services.web_search.brave_search", fail)
    monkeypatch.setattr(
        "app.services.web_search.select_rare_fragments",
        lambda *a, **k: [long],
    )
    result = run_web_search(long, "ru", org_id="org-1")
    assert result.status == "unavailable"
    assert WEB_UNAVAILABLE_NOTE in (result.note or "")


def test_select_skips_stop_phrases():
    text = (
        "Актуальность темы обусловлена развитием экономики страны в целом. "
        "Уникальное редкое предложение про наноматериалы в сельском хозяйстве Узбекистана сегодня."
    )
    frags = select_rare_fragments(text, max_fragments=5, options=MatchOptions(min_match_words=5))
    assert not any("Актуальность" in f for f in frags)
    assert any("наноматериал" in f.lower() for f in frags)
