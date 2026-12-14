"""Прайс публичного API: услуги в сумах, списание с денежного баланса разработчика.

Комбо — просто сумма услуг (ИИ+обход = 70, антиплагиат+обход = 4 950, всё = 5 000).
Машинный перевод входит в «обход».
"""
from __future__ import annotations

SERVICE_PRICES: dict[str, int] = {
    "ai": 50,
    "bypass": 20,
    "plagiarism": 4930,
    "pdf": 5,
}

BUNDLES: dict[str, tuple[str, ...]] = {
    "essay": ("ai", "bypass"),
    "antiplagiat": ("plagiarism", "bypass"),
    "full": ("ai", "bypass", "plagiarism"),
}

# Какие услуги запускают этапы пайплайна (pdf — только скачивание)
CHECK_SERVICES = ("ai", "bypass", "plagiarism")

WORD_LIMIT_FAST = 5_000
WORD_LIMIT_PLAGIARISM = 25_000


class BadServices(ValueError):
    pass


def resolve(services: str | None, bundle: str | None) -> list[str]:
    """`services="ai,bypass"` и/или `bundle="full"` → отсортированный список кодов."""
    codes: set[str] = set()
    if bundle:
        b = bundle.strip().lower()
        if b not in BUNDLES:
            raise BadServices(f"unknown_bundle:{b}")
        codes.update(BUNDLES[b])
    for raw in (services or "").split(","):
        code = raw.strip().lower()
        if not code:
            continue
        if code not in SERVICE_PRICES:
            raise BadServices(f"unknown_service:{code}")
        codes.add(code)
    if not codes & set(CHECK_SERVICES):
        raise BadServices("services_required")
    return [c for c in SERVICE_PRICES if c in codes]


def price(codes: list[str]) -> int:
    return sum(SERVICE_PRICES[c] for c in codes)


def word_limit(codes: list[str]) -> int:
    return WORD_LIMIT_PLAGIARISM if "plagiarism" in codes else WORD_LIMIT_FAST


def public() -> dict:
    return {
        "services": SERVICE_PRICES,
        "bundles": {k: {"services": list(v), "price": price(list(v))} for k, v in BUNDLES.items()},
        "word_limit_fast": WORD_LIMIT_FAST,
        "word_limit_plagiarism": WORD_LIMIT_PLAGIARISM,
    }
