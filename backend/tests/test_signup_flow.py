"""Регистрация без вопроса о роли; преподаватель — через подтверждение статуса."""
from __future__ import annotations

import uuid

import pytest

from app.config import settings
from tests.conftest import auth_header

pytestmark = pytest.mark.asyncio


async def test_signup_without_role_is_plain_user(client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_MOCK_PROVIDERS", True)
    r = await client.post(
        "/api/v1/auth/mock-social",
        json={"provider": "telegram", "external_id": f"u-{uuid.uuid4().hex[:8]}", "name": "Новичок"},
    )
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    assert user["role"] == "user"
    assert user["account_type"] == "individual"


async def test_email_register_without_type(client):
    r = await client.post("/api/v1/auth/register", json={"email": f"n-{uuid.uuid4().hex[:8]}@test.uz", "password": "testpass123"})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["role"] == "user"


async def test_user_becomes_teacher_after_email_verification(client, db, monkeypatch):
    from app.core.security import hash_password
    from app.models.user import User

    monkeypatch.setattr(settings, "AUTH_MOCK_PROVIDERS", True)
    monkeypatch.setattr(settings, "TEACHER_EMAIL_DOMAINS", "nuu.uz")
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    s = (await client.post(
        "/api/v1/auth/mock-social",
        json={"provider": "telegram", "external_id": f"t-{uuid.uuid4().hex[:8]}", "name": "Будущий преподаватель"},
    )).json()
    h = {"Authorization": f"Bearer {s['access_token']}"}

    st = await client.get("/api/v1/teacher/status", headers=h)
    assert st.status_code == 200
    assert st.json()["verification"]["status"] == "none"

    mail = f"ivan{uuid.uuid4().hex[:5]}@nuu.uz"
    req = await client.post("/api/v1/teacher/verify/email/request", json={"email": mail}, headers=h)
    assert req.status_code == 200, req.text
    code = req.json()["dev_code"]
    ok = await client.post("/api/v1/teacher/verify/email/confirm", json={"email": mail, "code": code}, headers=h)
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "pending"

    me = (await client.get("/api/v1/auth/me", headers=h)).json()
    assert me["role"] == "user"
    assert me["verification_status"] == "pending"

    admin = User(
        email=f"sa-{uuid.uuid4().hex[:8]}@test.uz",
        hashed_password=hash_password("testpass123"),
        full_name="Super",
        role="superadmin",
        status="active",
    )
    db.add(admin)
    await db.commit()
    await db.refresh(admin)
    approved = await client.post(
        f"/api/v1/admin/verifications/{me['id']}/approve",
        headers=auth_header(admin),
    )
    assert approved.status_code == 200, approved.text

    me = (await client.get("/api/v1/auth/me", headers=h)).json()
    assert me["role"] == "teacher"
    assert me["verification_status"] == "verified"
