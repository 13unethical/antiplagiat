"""
Лимиты бесплатной быстрой проверки по ролям и изоляция самопроверок.

  гость         — DEMO_MAX_WORDS / DEMO_DAILY_LIMIT, только общий %
  пользователь  — FREE_USER_*, только общий %, без подсветки
  преподаватель — FREE_TEACHER_*, с подсветкой
  самопроверка  — никогда не попадает в базу сравнения (репозиторий)
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.security import hash_password
from app.models.check import Check
from app.models.repository_document import RepositoryDocument
from app.models.user import User
from app.services import billing as bl
from tests.conftest import auth_header, unique_essay

pytestmark = pytest.mark.asyncio


async def _user(db, role: str, **kw) -> User:
    u = User(
        email=f"{role}-{uuid.uuid4().hex[:8]}@test.uz",
        hashed_password=hash_password("testpass123"),
        full_name=f"Test {role}",
        role=role,
        status="active",
        **kw,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest.fixture(autouse=True)
def _fast_ai(monkeypatch):
    """Без реальной модели: фиксированный % и один отмеченный фрагмент."""
    monkeypatch.setattr("app.api.v1.quick._score_ai", lambda text, lang: (42.0, "test", [[0, 20]]))
    monkeypatch.setattr("app.api.v1.public._score_ai", lambda text, lang: (42.0, "test", [[0, 20]]))


async def test_user_quick_check_has_no_highlight_and_daily_limit(client, db):
    user = await _user(db, "user")
    text = unique_essay(1)

    r = await client.get("/api/v1/quick/ai/quota", headers=auth_header(user))
    assert r.status_code == 200
    q = r.json()
    assert q["limit"] == settings.FREE_USER_PER_DAY
    assert q["max_words"] == settings.FREE_USER_WORDS
    assert q["highlight"] is False

    for _ in range(settings.FREE_USER_PER_DAY):
        r = await client.post("/api/v1/quick/ai", data={"text": text}, headers=auth_header(user))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ai_percent"] == 42.0
        assert "text" not in body and "ai_spans" not in body

    r = await client.post("/api/v1/quick/ai", data={"text": text}, headers=auth_header(user))
    assert r.status_code == 429
    assert r.json()["detail"] == "quick_limit"


async def test_verified_teacher_quick_check_has_highlight_and_bigger_limits(client, db):
    teacher = await _user(db, "teacher", verification_status="verified")
    text = unique_essay(2)

    q = (await client.get("/api/v1/quick/ai/quota", headers=auth_header(teacher))).json()
    assert q["limit"] == settings.FREE_TEACHER_PER_DAY
    assert q["max_words"] == settings.FREE_TEACHER_WORDS
    assert q["highlight"] is True

    r = await client.post("/api/v1/quick/ai", data={"text": text}, headers=auth_header(teacher))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ai_spans"] == [[0, 20]]
    assert body["text"]


async def test_unverified_teacher_is_treated_as_user(client, db):
    teacher = await _user(db, "teacher", verification_status="none")
    q = (await client.get("/api/v1/quick/ai/quota", headers=auth_header(teacher))).json()
    assert q["tier"] == "user"
    assert q["highlight"] is False


async def test_user_words_are_truncated_to_limit(client, db):
    user = await _user(db, "user")
    long_text = " ".join(f"слово{i}" for i in range(settings.FREE_USER_WORDS + 300))
    r = await client.post("/api/v1/quick/ai", data={"text": long_text}, headers=auth_header(user))
    body = r.json()
    assert body["truncated"] is True
    assert body["analyzed_words"] == settings.FREE_USER_WORDS


async def test_public_config_exposes_quick_limits(client):
    q = (await client.get("/api/v1/public/config")).json()["quick"]
    assert q["guest"]["words"] == settings.DEMO_MAX_WORDS
    assert q["user"]["per_day"] == settings.FREE_USER_PER_DAY
    assert q["teacher"]["highlight"] is True


async def test_self_check_never_goes_to_comparison_base(client, db):
    """Обычный пользователь просит save_to_repository=true — игнорируется, в репозиторий не попадает."""
    user = await _user(db, "user")
    await bl.grant_bonus(db, user.id, 3)
    await db.commit()

    r = await client.post(
        "/api/v1/checks",
        data={"text_content": unique_essay(77), "save_to_repository": "true"},
        headers=auth_header(user),
    )
    assert r.status_code == 201, r.text
    check_id = uuid.UUID(r.json()["id"])

    check = (await db.execute(select(Check).where(Check.id == check_id))).scalar_one()
    assert check.origin == "self"
    assert check.save_to_repository is False

    for _ in range(45):
        await db.refresh(check)
        if check.status in ("done", "failed"):
            break
        await asyncio.sleep(2)

    docs = (await db.execute(
        select(RepositoryDocument).where(RepositoryDocument.check_id == check_id)
    )).scalars().all()
    assert docs == []


async def test_self_check_highlight_not_allowed():
    from app.services.ai_sections import ai_highlight_allowed

    class C:
        origin = "self"
        billing = None

    assert settings.REPORT_AI_SENTENCE_HIGHLIGHT_PUBLIC is False
    assert ai_highlight_allowed(C()) is False
    C.origin = "teacher"
    assert ai_highlight_allowed(C()) is True


async def test_partner_free_highlight_allowed():
    from app.services.ai_sections import ai_highlight_allowed

    class C:
        origin = "api"
        billing = "api_partner_free"

    assert ai_highlight_allowed(C()) is True
    C.origin = "self"
    assert ai_highlight_allowed(C()) is True
