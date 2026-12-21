"""Капча публичных форм.

CAPTCHA_PROVIDER:
  mock      — локально: фронт показывает галочку «Я не робот», токен = "mock-ok".
  turnstile — Cloudflare Turnstile (TURNSTILE_SITE_KEY / TURNSTILE_SECRET_KEY).
"""
from __future__ import annotations

import logging

from app.config import settings
from app.services.devmode import is_dev

logger = logging.getLogger(__name__)

MOCK_TOKEN = "mock-ok"


def captcha_provider() -> str:
    if not is_dev():
        return "turnstile"
    provider = settings.CAPTCHA_PROVIDER.strip().lower()
    return provider if provider in ("mock", "turnstile") else "mock"


def captcha_public_config() -> dict:
    provider = captcha_provider()
    return {
        "provider": provider,
        "site_key": settings.TURNSTILE_SITE_KEY if provider == "turnstile" else "",
    }


async def verify_captcha(token: str | None, remote_ip: str | None = None) -> bool:
    provider = captcha_provider()
    if not token:
        return False
    if provider == "mock":
        return token == MOCK_TOKEN
    if provider == "turnstile":
        import httpx

        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.post(
                    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                    data={
                        "secret": settings.TURNSTILE_SECRET_KEY,
                        "response": token,
                        **({"remoteip": remote_ip} if remote_ip else {}),
                    },
                )
            return bool(r.json().get("success"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("turnstile verify failed: %s", exc)
            return False
    return False
