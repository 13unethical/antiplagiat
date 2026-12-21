"""Платные самопроверки и бесплатные проверки с главной не попадают в базу сравнения."""
from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import func, select

from app.core.security import hash_password
from app.models.check import Check
from app.models.corpus import CorpusDocument
from app.models.public import DemoCheck
from app.models.repository_document import RepositoryDocument
from app.models.user import User
from app.services import billing as bl
from tests.conftest import auth_header, unique_essay

pytestmark = pytest.mark.asyncio


async def _user(db) -> User:
    u = User(
        email=f"user-{uuid.uuid4().hex[:8]}@test.uz",
        hashed_password=hash_password("testpass123"),
        full_name="Self",
        role="user",
        status="active",
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest.fixture(autouse=True)
def _fast_ai(monkeypatch):
    monkeypatch.setattr("app.api.v1.public._score_ai", lambda text, lang: (11.0, "test", [[0, 10]]))
    monkeypatch.setattr("app.services.demo_jobs.enqueue_demo", lambda _id: False)

    async def _idle():
        return None

    monkeypatch.setattr("app.services.demo_jobs.wait_for_priority", _idle)


async def _wait_demo(client, demo_id: str, device_id: str) -> dict:
    for _ in range(40):
        r = await client.get(f"/api/v1/public/demo/{demo_id}", params={"device_id": device_id})
        assert r.status_code == 200, r.text
        body = r.json()
        if body.get("status") in ("done", "failed"):
            return body
        await asyncio.sleep(0.2)
    raise AssertionError(f"demo did not finish: {body}")


async def test_homepage_demo_not_in_comparison_base(client, db):
    text = unique_essay(901, shared_tail=f"уникальный маркер демо {uuid.uuid4().hex}")
    device = "dev-" + uuid.uuid4().hex[:16]
    ip = {"X-Forwarded-For": f"demo-{uuid.uuid4().hex}"}
    repo_before = (await db.execute(select(func.count()).select_from(RepositoryDocument))).scalar() or 0
    corpus_before = (await db.execute(select(func.count()).select_from(CorpusDocument))).scalar() or 0
    checks_before = (await db.execute(select(func.count()).select_from(Check))).scalar() or 0

    r = await client.post(
        "/api/v1/public/demo",
        data={"device_id": device, "captcha_token": "mock-ok", "text": text, "page": "landing"},
        headers=ip,
    )
    assert r.status_code == 200, r.text
    posted = r.json()
    assert posted.get("beta") is True
    body = await _wait_demo(client, posted["id"], device)
    assert body["status"] == "done"
    assert body["ai_percent"] == 11.0

    row = await db.get(DemoCheck, uuid.UUID(posted["id"]))
    assert row is not None
    assert not hasattr(row, "text")
    cols = set(DemoCheck.__table__.columns.keys())
    assert "text" not in cols and "content" not in cols

    hit = (
        await db.execute(select(CorpusDocument.id).where(CorpusDocument.content.contains(text[:80])))
    ).scalar_one_or_none()
    assert hit is None

    repo_after = (await db.execute(select(func.count()).select_from(RepositoryDocument))).scalar() or 0
    corpus_after = (await db.execute(select(func.count()).select_from(CorpusDocument))).scalar() or 0
    checks_after = (await db.execute(select(func.count()).select_from(Check))).scalar() or 0
    assert repo_after == repo_before
    assert corpus_after == corpus_before
    assert checks_after == checks_before


async def test_paid_self_check_not_in_comparison_base(client, db):
    user = await _user(db)
    await bl.grant_bonus(db, user.id, 2)
    await db.commit()
    text = unique_essay(902, shared_tail=f"уникальный маркер оплаты {uuid.uuid4().hex}")

    r = await client.post(
        "/api/v1/checks",
        data={"text_content": text, "save_to_repository": "true"},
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

    docs = (
        await db.execute(select(RepositoryDocument).where(RepositoryDocument.check_id == check_id))
    ).scalars().all()
    assert docs == []
    hit = (
        await db.execute(select(CorpusDocument.id).where(CorpusDocument.content.contains(text[:80])))
    ).scalar_one_or_none()
    assert hit is None


async def test_demo_limit_and_word_cap(client):
    from app.config import settings

    assert settings.DEMO_DAILY_LIMIT == 5
    assert settings.DEMO_MAX_WORDS == 3000
    cfg = (await client.get("/api/v1/public/config")).json()
    assert cfg["demo"]["daily_limit"] == 5
    assert cfg["demo"]["max_words"] == 3000

    device = "lim-" + uuid.uuid4().hex[:16]
    ip = {"X-Forwarded-For": f"lim-{uuid.uuid4().hex}"}
    text = unique_essay(3)
    for i in range(settings.DEMO_DAILY_LIMIT):
        r = await client.post(
            "/api/v1/public/demo",
            data={"device_id": device, "captcha_token": "mock-ok", "text": text + f" {i}", "page": "landing"},
            headers=ip,
        )
        assert r.status_code == 200, r.text
        await _wait_demo(client, r.json()["id"], device)
    r = await client.post(
        "/api/v1/public/demo",
        data={"device_id": device, "captcha_token": "mock-ok", "text": text, "page": "landing"},
        headers=ip,
    )
    assert r.status_code == 429
    assert r.json()["detail"] == "demo_limit"


async def test_demo_truncates_to_3000_words(client):
    device = "cap-" + uuid.uuid4().hex[:16]
    ip = {"X-Forwarded-For": f"cap-{uuid.uuid4().hex}"}
    text = " ".join(f"слово{i}" for i in range(3100))
    r = await client.post(
        "/api/v1/public/demo",
        data={"device_id": device, "captcha_token": "mock-ok", "text": text, "page": "landing"},
        headers=ip,
    )
    assert r.status_code == 200, r.text
    posted = r.json()
    assert posted["truncated"] is True
    assert posted["analyzed_words"] == 3000
    assert posted["total_words"] == 3100
    assert posted["beta"] is True
    body = await _wait_demo(client, posted["id"], device)
    assert body["status"] == "done"
    assert body["beta"] is True


async def test_prod_without_dev_hides_mocks(client, db, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "DEV", False)
    monkeypatch.setattr(settings, "ALLOW_MOCKS", False)
    r = await client.post("/api/v1/auth/otp/request", json={"phone": "+998901112233"})
    assert r.status_code == 503 and r.json()["detail"] == "sms_unavailable"

    user = await _user(db)
    r = await client.post(
        "/api/v1/billing/checkout",
        json={"package_code": "single", "provider": "payme"},
        headers=auth_header(user),
    )
    assert r.status_code == 503 and r.json()["detail"] == "payments_unavailable"

    cfg = (await client.get("/api/v1/public/config")).json()
    assert cfg["dev"] is False
    assert cfg["payments_open"] is False
    assert cfg["captcha"]["provider"] == "turnstile"
