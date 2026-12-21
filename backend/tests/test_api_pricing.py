"""API: услуги и комбо, списание в сумах с баланса разработчика, ИНН в заявке на ключ."""
from __future__ import annotations

import secrets
import uuid
from hashlib import sha256

import pytest

from app.core.security import hash_password
from app.models.api_key import ApiKey
from app.models.user import User
from app.services import api_pricing as ap
from app.services.billing import system_org
from tests.conftest import auth_header, unique_essay

pytestmark = pytest.mark.asyncio


def test_prices_and_bundles():
    assert ap.price(ap.resolve("ai", None)) == 50
    assert ap.price(ap.resolve("bypass", None)) == 20
    assert ap.price(ap.resolve("plagiarism", None)) == 4930
    assert ap.price(ap.resolve(None, "essay")) == 70
    assert ap.price(ap.resolve(None, "antiplagiat")) == 4950
    assert ap.price(ap.resolve(None, "full")) == 5000
    assert ap.price(ap.resolve("ai,bypass,plagiarism,pdf", None)) == 5005
    assert ap.word_limit(["ai"]) == 5000
    assert ap.word_limit(["plagiarism"]) == 25000


def test_bad_services():
    for services, bundle in (("pdf", None), ("web", None), (None, None), (None, "x"), ("mt", None)):
        with pytest.raises(ap.BadServices):
            ap.resolve(services, bundle)


async def _developer(db, balance: int):
    dev = User(
        email=f"dev-{uuid.uuid4().hex[:8]}@test.uz",
        hashed_password=hash_password("testpass123"),
        full_name="Dev",
        role="user",
        account_type="developer",
        status="active",
        api_balance_sum=balance,
    )
    db.add(dev)
    await db.flush()
    raw = "mk_test_" + secrets.token_urlsafe(24)
    db.add(ApiKey(
        org_id=(await system_org(db, "api")).id,
        key_prefix=raw[:14],
        key_hash=sha256(raw.encode()).hexdigest(),
        created_by=dev.id,
        user_id=dev.id,
        free_checks_left=0,
    ))
    await db.commit()
    await db.refresh(dev)
    return dev, raw


@pytest.fixture(autouse=True)
def _no_pipeline(monkeypatch):
    monkeypatch.setattr("app.services.check_queue.enqueue_check", lambda _id: True)


async def test_api_charges_per_service_and_blocks_without_balance(client, db):
    dev, key = await _developer(db, balance=100)
    hdr = {"X-API-Key": key}
    text = unique_essay(11)

    r = await client.post("/api/v1/checks", data={"text_content": text}, headers=hdr)
    assert r.status_code == 422 and r.json()["detail"] == "services_required"

    r = await client.post("/api/v1/checks", data={"text_content": text, "services": "ai"}, headers=hdr)
    assert r.status_code == 201, r.text
    await db.refresh(dev)
    assert dev.api_balance_sum == 50

    r = await client.post("/api/v1/checks", data={"text_content": text, "bundle": "essay"}, headers=hdr)
    assert r.status_code == 402
    assert r.json()["detail"] == "insufficient_balance:70:50"
    await db.refresh(dev)
    assert dev.api_balance_sum == 50


async def test_api_check_balance_exact(client, db):
    dev, key = await _developer(db, balance=70)
    r = await client.post(
        "/api/v1/checks", data={"text_content": unique_essay(12), "bundle": "essay"}, headers={"X-API-Key": key}
    )
    assert r.status_code == 201, r.text
    await db.refresh(dev)
    assert dev.api_balance_sum == 0


async def test_api_partner_unlimited_free(client, db):
    """free_checks_left=-1: любые bundle без списания баланса."""
    from app.models.api_key import ApiKey
    from app.models.check import Check
    from sqlalchemy import select

    dev, key = await _developer(db, balance=0)
    row = (await db.execute(select(ApiKey).where(ApiKey.user_id == dev.id))).scalar_one()
    row.free_checks_left = -1
    await db.commit()

    r = await client.post(
        "/api/v1/checks",
        data={"text_content": unique_essay(13), "bundle": "full"},
        headers={"X-API-Key": key},
    )
    assert r.status_code == 201, r.text
    await db.refresh(dev)
    assert dev.api_balance_sum == 0
    await db.refresh(row)
    assert row.free_checks_left == -1
    check = await db.get(Check, r.json()["id"])
    assert check is not None
    assert check.billing == "api_partner_free"


async def test_partner_owner_gets_ai_highlight_flag(client, db):
    """Владелец безлимитного ключа видит ai_highlight_allowed на своих проверках."""
    from app.models.api_key import ApiKey
    from app.models.check import Check
    from sqlalchemy import select

    from tests.conftest import auth_header

    dev, key = await _developer(db, balance=0)
    row = (await db.execute(select(ApiKey).where(ApiKey.user_id == dev.id))).scalar_one()
    row.free_checks_left = -1
    await db.commit()

    # Готовая проверка origin=api без partner billing — всё равно allowed по ключу владельца
    check = Check(
        org_id=(await system_org(db, "api")).id,
        submitted_by=dev.id,
        origin="api",
        filename="x.txt",
        file_size=10,
        file_path="/tmp/x.txt",
        status="done",
        billing="api_test",
        language="ru",
        ai_percent=10.0,
    )
    db.add(check)
    await db.commit()

    r = await client.get(f"/api/v1/checks/{check.id}", headers=auth_header(dev))
    assert r.status_code == 200, r.text
    assert r.json()["ai_highlight_allowed"] is True

    # Чужой обычный API-юзер без безлимита — нет
    other, _ = await _developer(db, balance=100)
    r = await client.get(f"/api/v1/checks/{check.id}", headers=auth_header(other))
    # чужой не имеет доступа к проверке
    assert r.status_code in (403, 404)


async def test_developer_request_needs_inn(client, db):
    dev, _ = await _developer(db, balance=0)
    h = auth_header(dev)
    r = await client.post("/api/v1/developer/api-key/request", json={"company": "X"}, headers=h)
    assert r.status_code == 422 and r.json()["detail"] == "inn_required"
    r = await client.post("/api/v1/developer/api-key/request", json={"company": "X", "inn": "12345"}, headers=h)
    assert r.status_code == 422
    r = await client.post("/api/v1/developer/api-key/request", json={"company": "X", "inn": "123 456 789"}, headers=h)
    assert r.status_code == 201


async def test_mocks_closed_without_allow_mocks(client, db, monkeypatch):
    """Прод без боевых ключей: код SMS не отдаётся в ответе, мок-оплата закрыта."""
    from app.config import settings

    monkeypatch.setattr(settings, "DEV", False)
    monkeypatch.setattr(settings, "ALLOW_MOCKS", False)
    r = await client.post("/api/v1/auth/otp/request", json={"phone": "+998901234567"})
    assert r.status_code == 503 and r.json()["detail"] == "sms_unavailable"

    dev, _ = await _developer(db, balance=0)
    r = await client.post(
        "/api/v1/billing/checkout", json={"package_code": "single", "provider": "payme"}, headers=auth_header(dev)
    )
    assert r.status_code == 503 and r.json()["detail"] == "payments_unavailable"
