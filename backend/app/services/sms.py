"""Отправка SMS через Eskiz.

Ключи: ESKIZ_EMAIL + ESKIZ_PASSWORD (логин) или готовый ESKIZ_TOKEN.
Отправитель: ESKIZ_FROM (по умолчанию 4546). Код в логи не пишем.
"""
from __future__ import annotations

import logging
import time

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_BASE = "https://notify.eskiz.uz/api"
_token: str = ""
_token_at: float = 0.0
_TOKEN_TTL = 20 * 24 * 3600


class SmsError(Exception):
    pass


def eskiz_configured() -> bool:
    if settings.ESKIZ_TOKEN.strip():
        return True
    return bool(settings.ESKIZ_EMAIL.strip() and settings.ESKIZ_PASSWORD.strip())


def _phone_digits(phone: str) -> str:
    return "".join(c for c in phone if c.isdigit())


async def _login(client: httpx.AsyncClient) -> str:
    global _token, _token_at
    if settings.ESKIZ_TOKEN.strip():
        return settings.ESKIZ_TOKEN.strip()
    if _token and time.time() - _token_at < _TOKEN_TTL:
        return _token
    r = await client.post(
        f"{_BASE}/auth/login",
        data={"email": settings.ESKIZ_EMAIL.strip(), "password": settings.ESKIZ_PASSWORD.strip()},
    )
    if r.status_code != 200:
        raise SmsError("eskiz_login_failed")
    token = ((r.json() or {}).get("data") or {}).get("token") or ""
    if not token:
        raise SmsError("eskiz_login_failed")
    _token = token
    _token_at = time.time()
    return token


async def send_otp(phone: str, code: str) -> None:
    if not eskiz_configured():
        raise SmsError("sms_unavailable")
    digits = _phone_digits(phone)
    if len(digits) < 9:
        raise SmsError("bad_phone")
    message = f"Markly: код {code}"
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            token = await _login(client)
            r = await client.post(
                f"{_BASE}/message/sms/send",
                headers={"Authorization": f"Bearer {token}"},
                data={
                    "mobile_phone": digits,
                    "message": message,
                    "from": (settings.ESKIZ_FROM or "4546").strip() or "4546",
                },
            )
            if r.status_code in (401, 403) and not settings.ESKIZ_TOKEN.strip():
                global _token
                _token = ""
                token = await _login(client)
                r = await client.post(
                    f"{_BASE}/message/sms/send",
                    headers={"Authorization": f"Bearer {token}"},
                    data={
                        "mobile_phone": digits,
                        "message": message,
                        "from": (settings.ESKIZ_FROM or "4546").strip() or "4546",
                    },
                )
    except SmsError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("eskiz send failed: %s", type(exc).__name__)
        raise SmsError("sms_unavailable") from exc
    if r.status_code >= 400:
        logger.warning("eskiz send status %s", r.status_code)
        raise SmsError("sms_unavailable")
    logger.info("eskiz sms sent")
