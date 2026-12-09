"""Локальные тестовые аккаунты публичного сайта (только ENV != production).

python seed_local.py — идемпотентно: создаёт или обновляет аккаунты.
Пароль у всех: Test12345 (суперадмин — из seed.py: changeme123).
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from sqlalchemy import select

from app.config import settings
from app.core.security import hash_password
from app.database import AsyncSessionLocal
from app.models.api_key import ApiKey
from app.models.billing import CreditLot, Payment
from app.models.organization import Organization
from app.models.public import DemoCheck, Lead
from app.models.user import User
from app.services import billing as bl

PASSWORD = "Test12345"
DEV_API_KEY = "mk_test_local_developer_key_0001"

ACCOUNTS = [
    # email, phone, name, role, account_type, verification
    ("student@markly-test.uz", "+998900000001", "Тестовый студент (баланс 5)", "user", "individual", "none"),
    ("teacher.new@markly-test.uz", "+998900000002", "Новый преподаватель (не подтверждён)", "teacher", "teacher", "none"),
    ("teacher@nuu.uz", "+998900000003", "Подтверждённый преподаватель", "teacher", "teacher", "verified"),
    ("teacher.pending@markly-test.uz", "+998900000004", "Преподаватель на проверке", "teacher", "teacher", "pending"),
    ("admin@university.markly-test.uz", "+998900000005", "Админ тестового вуза", "school_admin", "staff", "none"),
    ("dev@markly-test.uz", "+998900000006", "API-разработчик", "user", "developer", "none"),
]


async def upsert_user(db, email, phone, name, role, account_type, verification) -> User:
    user = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
    if user is None:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(email=email)
        db.add(user)
    user.email = email
    user.phone = phone
    user.full_name = name
    user.role = role
    user.account_type = account_type
    user.status = "active"
    user.hashed_password = hash_password(PASSWORD)
    user.verification_status = verification
    if verification == "verified":
        user.verification_method = "email"
        user.verification_email = email
        user.verified_at = datetime.now(timezone.utc)
    if verification == "pending":
        user.verification_method = "document"
        user.verification_note = "ТГПУ, старший преподаватель (тестовые данные)"
        user.verification_submitted_at = datetime.now(timezone.utc)
    await db.flush()
    return user


async def main() -> None:
    if settings.ENV.lower() == "production":
        raise SystemExit("seed_local.py не запускается в production")
    async with AsyncSessionLocal() as db:
        users = {a[0]: await upsert_user(db, *a) for a in ACCOUNTS}

        # Вуз для админа
        org = (await db.execute(select(Organization).where(Organization.name == "Тестовый университет (локально)"))).scalar_one_or_none()
        if org is None:
            org = Organization(name="Тестовый университет (локально)", seats_limit=10, monthly_quota=500)
            db.add(org)
            await db.flush()
        users["admin@university.markly-test.uz"].org_id = org.id

        # Баланс студента: оплаченный пакет из 3 + бонус 2 = 5 проверок
        student = users["student@markly-test.uz"]
        has_lots = (await db.execute(select(CreditLot.id).where(CreditLot.user_id == student.id))).first()
        if not has_lots:
            p = Payment(user_id=student.id, package_code="pack3", credits=3, amount=50000, provider="payme",
                        provider_txn_id="seed-" + uuid.uuid4().hex[:8], meta={"mode": "mock"})
            db.add(p)
            await db.flush()
            await bl.grant_payment(db, p)
            await bl.grant_bonus(db, student.id, 2)

        # Документ преподавателя на проверке — картинка-заглушка
        pending = users["teacher.pending@markly-test.uz"]
        from pathlib import Path

        doc = Path(settings.UPLOAD_DIR) / "verification" / str(pending.id) / "seed-id.png"
        if not doc.exists():
            doc.parent.mkdir(parents=True, exist_ok=True)
            from PIL import Image, ImageDraw

            img = Image.new("RGB", (640, 400), (240, 243, 252))
            d = ImageDraw.Draw(img)
            d.rectangle([20, 20, 620, 380], outline=(84, 96, 204), width=4)
            d.text((50, 60), "TEST ID / SLUZHEBNOE UDOSTOVERENIE", fill=(23, 24, 27))
            d.text((50, 120), "Teacher: Prepodavatel na proverke", fill=(54, 56, 62))
            d.text((50, 160), "TDPU, senior lecturer (local test data)", fill=(54, 56, 62))
            img.save(doc)
        pending.verification_doc_path = str(doc)

        # Разработчик: одобренная заявка + известный тестовый ключ
        dev = users["dev@markly-test.uz"]
        if not (await db.execute(select(Lead.id).where(Lead.user_id == dev.id, Lead.kind == "api"))).first():
            db.add(Lead(kind="api", org_name="EduTech (тест)", contact_name=dev.full_name, email=dev.email,
                        phone=dev.phone, message="Интеграция с LMS", user_id=dev.id, status="done"))
        key_hash = sha256(DEV_API_KEY.encode()).hexdigest()
        if not (await db.execute(select(ApiKey.id).where(ApiKey.key_hash == key_hash))).first():
            db.add(ApiKey(org_id=(await bl.system_org(db, "api")).id, key_prefix=DEV_API_KEY[:14], key_hash=key_hash,
                          created_by=dev.id, user_id=dev.id, free_checks_left=settings.API_TEST_FREE_CHECKS))

        # Заявки вуза и школы для раздела «Заявки»
        if not (await db.execute(select(Lead.id).where(Lead.kind.in_(("university", "school"))))).first():
            db.add(Lead(kind="university", org_name="Самаркандский госуниверситет (тест)", contact_name="Алишер Каримов",
                        phone="+998901234567", email="it@samdu.test", message="≈120 преподавателей, ~8000 работ в год"))
            db.add(Lead(kind="school", org_name="Школа №110 (тест)", contact_name="Нодира Юсупова",
                        phone="+998935554433", message="Хотим попробовать на 9–11 классах"))

        # Немного демо-проверок для аналитики
        if not (await db.execute(select(DemoCheck.id))).first():
            now = datetime.now(timezone.utc)
            for i, (lang, pct) in enumerate([("uz-Latn", 12.0), ("ru", 64.5), ("uz-Latn", 81.0), ("uz-Cyrl", 7.5), ("ru", 33.0), ("en", 91.0)]):
                db.add(DemoCheck(device_id=f"seeddevice{i:04d}", ip_hash=f"seed{i}", language=lang, word_count=420,
                                 ai_percent=pct, created_at=now - timedelta(days=i)))
            student.device_id = "seeddevice0001"

        await db.commit()

    print("Готово. Пароль у всех тестовых аккаунтов:", PASSWORD)
    for email, phone, name, *_ in ACCOUNTS:
        print(f"  {email:32} {phone}  {name}")
    print(f"  Тестовый API-ключ разработчика: {DEV_API_KEY}")


if __name__ == "__main__":
    asyncio.run(main())
