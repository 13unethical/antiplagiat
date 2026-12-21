"""
Pytest fixtures. Требуют Postgres (DATABASE_URL) и миграцию 017+.

  cd backend && alembic upgrade head
  pytest -q
"""
from __future__ import annotations

import io
import uuid
import zipfile

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.security import create_access_token, hash_password
from app.database import AsyncSessionLocal
from app.main import app
from app.models.organization import Organization
from app.models.user import User


@pytest_asyncio.fixture(autouse=True)
def _dev_defaults(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "DEV", True)
    monkeypatch.setattr(settings, "ALLOW_MOCKS", True)
    monkeypatch.setattr(settings, "CAPTCHA_PROVIDER", "mock")
    monkeypatch.setattr(settings, "PAYMENTS_MODE", "mock")
    monkeypatch.setattr(settings, "AUTH_MOCK_PROVIDERS", True)


@pytest_asyncio.fixture(autouse=True)
async def _fresh_engine():
    """Каждый тест — свой event loop: пул соединений глобального engine пересоздаём."""
    from app.database import engine

    await engine.dispose()
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def db():
    async with AsyncSessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def two_orgs(db):
    org_a = Organization(name=f"OrgA-{uuid.uuid4().hex[:8]}", seats_limit=10, monthly_quota=10000)
    org_b = Organization(name=f"OrgB-{uuid.uuid4().hex[:8]}", seats_limit=10, monthly_quota=10000)
    db.add_all([org_a, org_b])
    await db.flush()

    admin_a = User(
        email=f"a-{uuid.uuid4().hex[:8]}@test.uz",
        hashed_password=hash_password("testpass123"),
        full_name="Admin A",
        role="school_admin",
        org_id=org_a.id,
        status="active",
    )
    admin_b = User(
        email=f"b-{uuid.uuid4().hex[:8]}@test.uz",
        hashed_password=hash_password("testpass123"),
        full_name="Admin B",
        role="school_admin",
        org_id=org_b.id,
        status="active",
    )
    db.add_all([admin_a, admin_b])
    await db.commit()
    await db.refresh(org_a)
    await db.refresh(org_b)
    await db.refresh(admin_a)
    await db.refresh(admin_b)
    return {"org_a": org_a, "org_b": org_b, "admin_a": admin_a, "admin_b": admin_b}


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def auth_header(user: User) -> dict:
    token = create_access_token({"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def make_zip_with_texts(texts: list[tuple[str, str]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, body in texts:
            zf.writestr(name, body)
    return buf.getvalue()


def unique_essay(seed: int, shared_tail: str = "") -> str:
    base = (
        f"Исследование номер {seed}. В данной работе рассматривается вопрос "
        f"электронной коммерции и цифровой экономики Узбекистана. "
        f"Автор приводит уникальный аргумент {seed} о развитии инфраструктуры. "
    )
    filler = " ".join(
        f"Предложение {seed}-{i} содержит достаточно слов для индексации шинглов поиска."
        for i in range(12)
    )
    return base + filler + (" " + shared_tail if shared_tail else "")
