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


def push_urls_to_own_index(urls: list[str]) -> dict:
    """POST /enqueue на OWN_INDEX_URL. Ошибки глотаем — проверка не должна падать."""
    from app.config import settings

    base = (settings.OWN_INDEX_URL or "").rstrip("/")
    token = (settings.OWN_INDEX_TOKEN or "").strip()
    if not base or not urls:
        return {"skipped": True, "reason": "disabled_or_empty"}
    if not token:
        logger.warning("OWN_INDEX_URL set but OWN_INDEX_TOKEN empty — skip")
        return {"skipped": True, "reason": "no_token"}

    try:
        import httpx
    except ImportError:
        return {"skipped": True, "reason": "no_httpx"}

    # Index API: POST /discover {"urls":[...]} — очередь краула, без текста работы
    endpoint = base if base.rstrip("/").endswith("/discover") else f"{base.rstrip('/')}/discover"
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Api-Token": token,
        "Content-Type": "application/json",
    }
    try:
        resp = httpx.post(
            endpoint,
            headers=headers,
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
