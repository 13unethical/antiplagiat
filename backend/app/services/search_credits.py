"""Проверка кредитов Serper/Brave и алерты (Telegram или email).

Serper: GET https://google.serper.dev/account → balance.
Brave: публичного balance API нет — ловим 402 при поиске + опциональный probe.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_STATE_DIR = Path(os.environ.get("MARKLY_ALERT_STATE_DIR", "/var/tmp/markly_search_alerts"))
_ALERT_COOLDOWN_SEC = 6 * 3600  # не чаще раза в 6 часов на один ключ алерта


def _state_path(key: str) -> Path:
    _STATE_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in key)[:80]
    return _STATE_DIR / f"{safe}.json"


def _should_alert(key: str) -> bool:
    path = _state_path(key)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        last = float(raw.get("ts") or 0)
        if time.time() - last < _ALERT_COOLDOWN_SEC:
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


def _mark_alerted(key: str, payload: dict[str, Any] | None = None) -> None:
    path = _state_path(key)
    data = {"ts": time.time(), **(payload or {})}
    try:
        path.write_text(json.dumps(data), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.warning("alert state write failed: %s", exc)


def send_ops_alert(subject: str, body: str) -> bool:
    """Telegram (если задан) иначе email ALERT_EMAIL / SMTP."""
    from app.config import settings

    tg_token = (getattr(settings, "TELEGRAM_BOT_TOKEN", "") or "").strip()
    tg_chat = (getattr(settings, "TELEGRAM_CHAT_ID", "") or "").strip()
    text = f"{subject}\n\n{body}"

    if tg_token and tg_chat:
        try:
            import httpx

            resp = httpx.post(
                f"https://api.telegram.org/bot{tg_token}/sendMessage",
                json={
                    "chat_id": tg_chat,
                    "text": text[:3500],
                    "disable_web_page_preview": True,
                },
                timeout=15,
            )
            if resp.status_code == 200:
                return True
            logger.warning("telegram alert HTTP %s: %s", resp.status_code, resp.text[:200])
        except Exception as exc:  # noqa: BLE001
            logger.warning("telegram alert failed: %s", exc)

    to_email = (getattr(settings, "ALERT_EMAIL", "") or "").strip()
    if to_email:
        try:
            from app.services.email import _send_smtp

            html = f"<pre style='font-family:sans-serif;white-space:pre-wrap'>{body}</pre>"
            _send_smtp(to_email, subject, html)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("email alert failed: %s", exc)

    logger.warning("ops alert dropped (no TELEGRAM_* / ALERT_EMAIL): %s | %s", subject, body[:200])
    print(f"[ALERT] {subject}\n{body}", flush=True)
    return False


def notify_search_payment_failure(provider: str, detail: str) -> None:
    key = f"payment:{provider}"
    if not _should_alert(key):
        return
    ok = send_ops_alert(
        f"Markly: {provider} — ошибка оплаты / нет кредитов",
        detail,
    )
    if ok:
        _mark_alerted(key, {"provider": provider})


def fetch_serper_balance() -> dict[str, Any] | None:
    from app.config import settings

    key = (settings.SERPER_API_KEY or "").strip()
    if not key:
        return None
    try:
        import httpx

        resp = httpx.get(
            "https://google.serper.dev/account",
            headers={"X-API-KEY": key},
            timeout=15,
        )
        if resp.status_code != 200:
            return {"ok": False, "status": resp.status_code, "body": resp.text[:300]}
        data = resp.json()
        balance = data.get("balance")
        if balance is None and isinstance(data.get("credits"), (int, float)):
            balance = data["credits"]
        return {"ok": True, "balance": balance, "raw": data}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:200]}


def probe_brave_payment() -> dict[str, Any] | None:
    """Brave не отдаёт balance API — дешёвый probe (1 запрос). None = ключа нет."""
    from app.config import settings

    key = (settings.BRAVE_API_KEY or "").strip()
    if not key:
        return None
    try:
        import httpx

        resp = httpx.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": "markly healthcheck", "count": 1},
            headers={"Accept": "application/json", "X-Subscription-Token": key},
            timeout=15,
        )
        if resp.status_code == 200:
            return {"ok": True, "status": 200}
        body = (resp.text or "")[:300]
        return {
            "ok": False,
            "status": resp.status_code,
            "body": body,
            "payment": resp.status_code == 402 or "credit" in body.lower(),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:200]}


def check_and_alert_credits() -> dict[str, Any]:
    """Суточная проверка. Serper: balance < 10% от SERPER_CREDITS_FULL (или WARN)."""
    from app.config import settings

    out: dict[str, Any] = {"serper": None, "brave": None, "alerts": []}

    full = float(getattr(settings, "SERPER_CREDITS_FULL", 0) or 0)
    warn_abs = float(getattr(settings, "SERPER_CREDITS_WARN", 0) or 0)
    serper = fetch_serper_balance()
    out["serper"] = serper
    if serper and serper.get("ok") and serper.get("balance") is not None:
        bal = float(serper["balance"])
        threshold = warn_abs
        if full > 0:
            threshold = max(threshold, full * 0.10)
        if threshold <= 0:
            threshold = 50.0  # разумный дефолт, если не задано
        if bal < threshold:
            msg = (
                f"Serper balance={bal} (порог {threshold}"
                + (f", full={full}" if full else "")
                + "). Пополните кредиты."
            )
            out["alerts"].append(msg)
            if _should_alert("low:serper"):
                if send_ops_alert("Markly: Serper — мало кредитов (<10%)", msg):
                    _mark_alerted("low:serper", {"balance": bal})
    elif serper and not serper.get("ok"):
        status = serper.get("status")
        if status in (400, 401, 402, 403) or "credit" in str(serper).lower():
            msg = f"Serper account check failed: {serper}"
            out["alerts"].append(msg)
            if _should_alert("payment:serper-account"):
                if send_ops_alert("Markly: Serper — ошибка аккаунта/оплаты", msg):
                    _mark_alerted("payment:serper-account")

    brave = probe_brave_payment()
    out["brave"] = brave
    if brave and brave.get("payment"):
        msg = f"Brave probe: HTTP {brave.get('status')} — нет кредитов. {brave.get('body', '')}"
        out["alerts"].append(msg)
        if _should_alert("payment:brave-probe"):
            if send_ops_alert("Markly: Brave — нет кредитов (402)", msg):
                _mark_alerted("payment:brave-probe")
    elif brave and not brave.get("ok") and brave.get("status") not in (None, 429):
        # не спамим на каждый сетевой сбой
        logger.warning("brave probe issue: %s", brave)

    return out
