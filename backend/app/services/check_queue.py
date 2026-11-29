"""Durable check queue via Redis list (fallback: in-process asyncio)."""
from __future__ import annotations

import logging
import os
import uuid

logger = logging.getLogger(__name__)

QUEUE_KEY = os.environ.get("MARKLY_CHECK_QUEUE", "markly:checks")
REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")


def _client():
    import redis

    return redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=2)


def enqueue_check(check_id: uuid.UUID) -> bool:
    """Push check id to Redis. Returns False if Redis unavailable."""
    try:
        r = _client()
        r.rpush(QUEUE_KEY, str(check_id))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue failed: %s", exc)
        return False


def reclaim_stuck_processing(older_than_sec: int = 120) -> int:
    """Re-queue checks stuck in processing (e.g. after API restart). Sync helper for worker/startup."""
    return 0  # async reclaim lives in worker / startup
