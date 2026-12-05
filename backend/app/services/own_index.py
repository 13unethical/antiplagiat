"""Автопополнение собственного индекса: только URL, без текста работы."""
from __future__ import annotations

import logging
from typing import Iterable
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


def _norm_url(url: str) -> str | None:
    u = (url or "").strip()
    if not u:
        return None
    if u.startswith("//"):
        u = "https:" + u
    try:
        p = urlparse(u)
    except Exception:  # noqa: BLE001
        return None
    if p.scheme not in ("http", "https") or not p.netloc or "." not in p.netloc:
        return None
    return u


def collect_index_urls(
    *,
    match_urls: Iterable[str] | None = None,
    reference_urls: Iterable[str] | None = None,
    limit: int = 80,
) -> list[str]:
    """Дедуп URL из совпадений поиска и сносок/литературы."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in list(match_urls or []) + list(reference_urls or []):
        u = _norm_url(raw)
        if not u or u in seen:
            continue
        seen.add(u)
        out.append(u)
        if len(out) >= limit:
            break
    return out


def _own_index_base_and_token() -> tuple[str, str] | None:
    from app.config import settings

    base = (settings.OWN_INDEX_URL or "").rstrip("/")
    token = (settings.OWN_INDEX_TOKEN or "").strip()
    if not base:
        return None
    if base.endswith("/discover"):
        base = base[: -len("/discover")].rstrip("/")
    if not token:
        return None
    return base, token


def _own_index_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Api-Token": token,
        "Content-Type": "application/json",
    }


def push_urls_to_own_index(urls: list[str]) -> dict:
    """POST /discover на OWN_INDEX_URL. Ошибки глотаем — проверка не должна падать."""
    cfg = _own_index_base_and_token()
    if not urls:
        return {"skipped": True, "reason": "disabled_or_empty"}
    if not cfg:
        from app.config import settings

        if (settings.OWN_INDEX_URL or "").strip() and not (settings.OWN_INDEX_TOKEN or "").strip():
            logger.warning("OWN_INDEX_URL set but OWN_INDEX_TOKEN empty — skip")
            return {"skipped": True, "reason": "no_token"}
        return {"skipped": True, "reason": "disabled_or_empty"}

    base, token = cfg
    try:
        import httpx
    except ImportError:
        return {"skipped": True, "reason": "no_httpx"}

    endpoint = f"{base}/discover"
    try:
        resp = httpx.post(
            endpoint,
            headers=_own_index_headers(token),
            json={"urls": urls},
            timeout=8.0,
            verify=False,  # self-signed TLS на index VM
        )
        if resp.status_code >= 400:
            logger.warning("own_index discover HTTP %s: %s", resp.status_code, resp.text[:200])
            return {"ok": False, "status": resp.status_code}
        data = resp.json() if resp.content else {}
        return {
            "ok": True,
            "accepted": data.get("accepted"),
            "rejected": data.get("rejected"),
            "domains": data.get("domains"),
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("own_index discover failed: %s", exc)
        return {"ok": False, "error": str(exc)[:200]}


def fetch_own_index_stats() -> dict:
    """GET /stats с index VM. Для superadmin-прокси; ошибки возвращаем в теле."""
    cfg = _own_index_base_and_token()
    if not cfg:
        from app.config import settings

        if not (settings.OWN_INDEX_URL or "").strip():
            return {"ok": False, "error": "OWN_INDEX_URL not configured"}
        return {"ok": False, "error": "OWN_INDEX_TOKEN not configured"}

    base, token = cfg
    try:
        import httpx
    except ImportError:
        return {"ok": False, "error": "httpx not installed"}

    try:
        resp = httpx.get(
            f"{base}/stats",
            headers=_own_index_headers(token),
            timeout=12.0,
            verify=False,
        )
        if resp.status_code >= 400:
            return {
                "ok": False,
                "status": resp.status_code,
                "error": (resp.text or "")[:300],
            }
        data = resp.json() if resp.content else {}
        if isinstance(data, dict):
            data.setdefault("ok", True)
            return data
        return {"ok": False, "error": "unexpected response"}
    except Exception as exc:  # noqa: BLE001
        logger.warning("own_index stats failed: %s", exc)
        return {"ok": False, "error": str(exc)[:200]}
