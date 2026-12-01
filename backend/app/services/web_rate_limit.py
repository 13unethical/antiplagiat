"""
Лимиты Brave Search: token bucket (QPS) + дневные счётчики org/platform.
Хранение в Redis; при недоступном Redis — in-memory fallback (dev).
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_mem_lock = threading.Lock()
_mem_tokens: float = 0.0
_mem_last: float = 0.0
_mem_daily: dict[str, int] = {}


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _redis():
    try:
        from app.services.check_queue import _client

        r = _client()
        r.ping()
        return r
    except Exception:
        return None


def acquire_brave_token(qps: float, timeout_sec: float = 5.0) -> bool:
    """
    Token bucket: ёмкость = max(1, qps), refill = qps/sec.
    Возвращает False если не удалось получить токен за timeout_sec.
    """
    qps = max(0.1, float(qps or 1.0))
    capacity = max(1.0, qps)
    r = _redis()
    if r is not None:
        key = "markly:brave:bucket"
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            try:
                now = time.time()
                pipe = r.pipeline()
                pipe.hget(key, "tokens")
                pipe.hget(key, "ts")
                tokens_s, ts_s = pipe.execute()
                tokens = float(tokens_s) if tokens_s is not None else capacity
                last = float(ts_s) if ts_s is not None else now
                tokens = min(capacity, tokens + (now - last) * qps)
                if tokens >= 1.0:
                    tokens -= 1.0
                    r.hset(key, mapping={"tokens": tokens, "ts": now})
                    r.expire(key, 3600)
                    return True
                need = (1.0 - tokens) / qps
                time.sleep(min(0.25, max(0.05, need)))
            except Exception as exc:
                logger.warning("brave token redis failed: %s", exc)
                break
        return False

    # in-memory fallback
    global _mem_tokens, _mem_last
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        with _mem_lock:
            now = time.monotonic()
            if _mem_last == 0.0:
                _mem_tokens = capacity
                _mem_last = now
            _mem_tokens = min(capacity, _mem_tokens + (now - _mem_last) * qps)
            _mem_last = now
            if _mem_tokens >= 1.0:
                _mem_tokens -= 1.0
                return True
            need = (1.0 - _mem_tokens) / qps
        time.sleep(min(0.25, max(0.05, need)))
    return False


def check_and_incr_daily(org_id: str | None, org_limit: int, platform_limit: int) -> str | None:
    """
    Инкремент дневных счётчиков. Возвращает None если OK,
    иначе 'org' / 'platform'.
    """
    day = _today()
    org_key = f"markly:brave:daily:org:{org_id or 'none'}:{day}"
    plat_key = f"markly:brave:daily:platform:{day}"
    r = _redis()
    if r is not None:
        try:
            plat = int(r.get(plat_key) or 0)
            if plat >= platform_limit:
                return "platform"
            if org_id:
                org_n = int(r.get(org_key) or 0)
                if org_n >= org_limit:
                    return "org"
                pipe = r.pipeline()
                pipe.incr(org_key)
                pipe.expire(org_key, 60 * 60 * 48)
                pipe.incr(plat_key)
                pipe.expire(plat_key, 60 * 60 * 48)
                pipe.execute()
            else:
                r.incr(plat_key)
                r.expire(plat_key, 60 * 60 * 48)
            return None
        except Exception as exc:
            logger.warning("brave daily redis failed: %s", exc)

    with _mem_lock:
        plat = _mem_daily.get(plat_key, 0)
        if plat >= platform_limit:
            return "platform"
        if org_id:
            org_n = _mem_daily.get(org_key, 0)
            if org_n >= org_limit:
                return "org"
            _mem_daily[org_key] = org_n + 1
        _mem_daily[plat_key] = plat + 1
    return None


def reset_memory_limits_for_tests() -> None:
    global _mem_tokens, _mem_last
    with _mem_lock:
        _mem_tokens = 0.0
        _mem_last = 0.0
        _mem_daily.clear()
