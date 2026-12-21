"""Интеграционный слой оплаты: Payme и Click.

PAYMENTS_MODE=mock — оплата на нашей странице /pay/{id}: «Оплатить» сразу успешно.
PAYMENTS_MODE=live — редирект на checkout провайдера; подтверждение приходит
на вебхуки (/billing/payme — Merchant API JSON-RPC, /billing/click/{prepare,complete}).
Ключи: PAYME_MERCHANT_ID / PAYME_SECRET_KEY, CLICK_SERVICE_ID / CLICK_MERCHANT_ID / CLICK_SECRET_KEY.
Боевые ключи не подключены — live-ветка не проверялась на песочнице провайдеров.
"""
from __future__ import annotations

import base64
import hashlib
from urllib.parse import urlencode

from app.config import settings
from app.models.billing import Payment

PROVIDERS = ("payme", "click")


def is_mock() -> bool:
    return settings.PAYMENTS_MODE.strip().lower() != "live"


def payments_open() -> bool:
    from app.services.devmode import is_dev

    return is_dev()


def checkout_url(payment: Payment) -> str:
    return_url = f"{settings.FRONTEND_URL}/account/payments/{payment.id}"
    if is_mock():
        return f"{settings.FRONTEND_URL}/pay/{payment.id}"
    if payment.provider == "payme":
        # https://developer.help.paycom.uz/initsializatsiya-platezhey/
        params = (
            f"m={settings.PAYME_MERCHANT_ID};ac.order_id={payment.id};"
            f"a={payment.amount * 100};c={return_url}"
        )
        return f"{settings.PAYME_CHECKOUT_URL}/{base64.b64encode(params.encode()).decode()}"
    if payment.provider == "click":
        q = urlencode({
            "service_id": settings.CLICK_SERVICE_ID,
            "merchant_id": settings.CLICK_MERCHANT_ID,
            "amount": payment.amount,
            "transaction_param": str(payment.id),
            "return_url": return_url,
        })
        return f"{settings.CLICK_CHECKOUT_URL}?{q}"
    raise ValueError(f"unknown provider {payment.provider}")


# ── Payme Merchant API ───────────────────────────────────────────────────────

def payme_auth_ok(authorization: str | None) -> bool:
    """Basic base64("Paycom:{SECRET_KEY}")."""
    if not authorization or not authorization.startswith("Basic ") or not settings.PAYME_SECRET_KEY:
        return False
    try:
        login, _, key = base64.b64decode(authorization[6:]).decode().partition(":")
    except Exception:  # noqa: BLE001
        return False
    return login == "Paycom" and key == settings.PAYME_SECRET_KEY


# ── Click SHOP API ───────────────────────────────────────────────────────────

def click_sign_ok(data: dict, *, complete: bool) -> bool:
    """md5(click_trans_id + service_id + SECRET + merchant_trans_id [+ merchant_prepare_id] + amount + action + sign_time)."""
    parts = [
        str(data.get("click_trans_id", "")),
        str(data.get("service_id", "")),
        settings.CLICK_SECRET_KEY,
        str(data.get("merchant_trans_id", "")),
    ]
    if complete:
        parts.append(str(data.get("merchant_prepare_id", "")))
    parts += [str(data.get("amount", "")), str(data.get("action", "")), str(data.get("sign_time", ""))]
    expected = hashlib.md5("".join(parts).encode()).hexdigest()
    return bool(settings.CLICK_SECRET_KEY) and expected == str(data.get("sign_string", ""))
