"""Durable queues via Redis lists.

Keys:
  markly:checks   — UUID проверки (платные и преподаватели — выше демо)
  markly:archive  — UUID archive batch
  markly:demo     — UUID бесплатной проверки с главной

Prod: Redis обязателен (иначе enqueue → False, API отдаёт 503).
Dev: при недоступном Redis вызывающий может упасть на BackgroundTasks
     с предупреждением в логах (ALLOW_INPROCESS_QUEUE / ENV).
"""
from __future__ import annotations

import logging
import os
import uuid

logger = logging.getLogger(__name__)

QUEUE_KEY = os.environ.get("MARKLY_CHECK_QUEUE", "markly:checks")
ARCHIVE_QUEUE_KEY = os.environ.get("MARKLY_ARCHIVE_QUEUE", "markly:archive")
DEMO_QUEUE_KEY = os.environ.get("MARKLY_DEMO_QUEUE", "markly:demo")
WEB_QUEUE_KEY = os.environ.get("MARKLY_WEB_QUEUE", "markly:web-deferred")


def _redis_url() -> str:
    url = os.environ.get("REDIS_URL")
    if url:
        return url
    try:
        from app.config import settings

        return settings.REDIS_URL
    except Exception:
        return "redis://127.0.0.1:6379/0"


REDIS_URL = _redis_url()


def _client():
    import redis

    return redis.Redis.from_url(_redis_url(), decode_responses=True, socket_connect_timeout=2)


def redis_available() -> bool:
    try:
        r = _client()
        r.ping()
        return True
    except Exception:
        return False


def enqueue_check(check_id: uuid.UUID) -> bool:
    """Push check id to Redis. Returns False if Redis unavailable."""
    try:
        r = _client()
        r.rpush(QUEUE_KEY, str(check_id))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue check failed: %s", exc)
        return False


def enqueue_demo(demo_id: uuid.UUID) -> bool:
    try:
        r = _client()
        r.rpush(DEMO_QUEUE_KEY, str(demo_id))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue demo failed: %s", exc)
        return False


def enqueue_archive(batch_id: uuid.UUID) -> bool:
    try:
        r = _client()
        r.rpush(ARCHIVE_QUEUE_KEY, str(batch_id))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue archive failed: %s", exc)
        return False






def enqueue_web_deferred(check_id: uuid.UUID) -> bool:
    """Веб-часть проверки ждёт ночи (дневной лимит Brave исчерпан)."""
    try:
        r = _client()
        r.lrem(WEB_QUEUE_KEY, 0, str(check_id))
        r.rpush(WEB_QUEUE_KEY, str(check_id))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis enqueue web-deferred failed: %s", exc)
        return False

# ── Lock одной проверки (защита от параллельных дублей) ──────────────────────

CHECK_LOCK_PREFIX = "markly:check-lock:"


def try_acquire_check_lock(check_id: uuid.UUID, ttl_sec: int = 300) -> str | None:
    """SET NX lock на время обработки. None — уже обрабатывается другим
    воркером; "" — Redis недоступен (dev, работаем без lock)."""
    token = uuid.uuid4().hex
    try:
        ok = _client().set(CHECK_LOCK_PREFIX + str(check_id), token, nx=True, ex=ttl_sec)
        return token if ok else None
    except Exception as exc:  # noqa: BLE001
        logger.warning("check lock failed: %s", exc)
        return ""


def refresh_check_lock(check_id: uuid.UUID, token: str, ttl_sec: int = 300) -> None:
    if not token:
        return
    try:
        r = _client()
        if r.get(CHECK_LOCK_PREFIX + str(check_id)) == token:
            r.expire(CHECK_LOCK_PREFIX + str(check_id), ttl_sec)
    except Exception:  # noqa: BLE001
        pass


def release_check_lock(check_id: uuid.UUID, token: str) -> None:
    if not token:
        return
    try:
        r = _client()
        if r.get(CHECK_LOCK_PREFIX + str(check_id)) == token:
            r.delete(CHECK_LOCK_PREFIX + str(check_id))
    except Exception:  # noqa: BLE001
        pass


def check_lock_exists(check_id: uuid.UUID) -> bool:
    try:
        return bool(_client().exists(CHECK_LOCK_PREFIX + str(check_id)))
    except Exception:  # noqa: BLE001
        return False


def reclaim_stuck_processing(older_than_sec: int = 120) -> int:
    return 0
