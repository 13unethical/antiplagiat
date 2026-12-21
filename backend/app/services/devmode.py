"""Локальный режим разработки: тестовые SMS, касса и капча.

Моки включаются только при DEV=true.
Без флага код SMS не отдаётся, тестовая оплата недоступна.
"""
from __future__ import annotations

from app.config import settings


def is_dev() -> bool:
    return bool(settings.DEV)
