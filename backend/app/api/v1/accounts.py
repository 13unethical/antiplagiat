"""
Регистрация и вход для публичного сайта:
  POST /api/v1/auth/register       — email + пароль + тип аккаунта
  POST /api/v1/auth/otp/request    — код по SMS (DEV: код в ответе; иначе Eskiz)
  POST /api/v1/auth/otp/verify     — вход/регистрация по телефону
  POST /api/v1/auth/telegram       — Telegram Login Widget (проверка подписи)
  POST /api/v1/auth/google         — Google Identity (ID token)
  POST /api/v1/auth/mock-social    — локальный мок Telegram/Google (AUTH_MOCK_PROVIDERS=true)

Роль при регистрации не спрашиваем: без account_type → individual (с invite_code → teacher).
Преподаватель становится teacher после подтверждения статуса (teachers.mark_verified).
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.devmode import is_dev
from app.core.security import create_access_token, create_refresh_token, hash_password
from app.database import get_db
from app.models.billing import OtpCode
from app.models.public import Lead
from app.models.user import User
from app.schemas.auth import UserOut

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

ACCOUNT_TYPES = ("individual", "teacher", "org", "developer")


class SessionOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    is_new: bool
    user: UserOut


class Profile(BaseModel):
    """Общие поля нового аккаунта (для любых способов входа)."""

    account_type: Optional[str] = Field(None, pattern="^(individual|teacher|org|developer)$")
    full_name: Optional[str] = Field(None, max_length=255)
    org_name: Optional[str] = Field(None, max_length=255)
    device_id: Optional[str] = Field(None, max_length=64)
    invite_code: Optional[str] = Field(None, max_length=64)


def _session(user: User, is_new: bool) -> SessionOut:
    data = {"sub": str(user.id)}
    return SessionOut(
        access_token=create_access_token(data),
        refresh_token=create_refresh_token(data),
        is_new=is_new,
        user=UserOut.model_validate(user),
    )


async def _create_user(db: AsyncSession, profile: Profile, **ident) -> User:
    if profile.invite_code:
        profile.account_type = "teacher"
    elif not profile.account_type:
        profile.account_type = "individual"
    name = (profile.full_name or "").strip() or ident.get("email") or ident.get("phone") or "Markly"
    role = "teacher" if profile.account_type == "teacher" else "user"
    user = User(
        full_name=name[:255],
        role=role,
        account_type=profile.account_type,
        status="active",
        device_id=(profile.device_id or None),
        **ident,
    )
    db.add(user)
    await db.flush()
    if profile.account_type == "org":
        db.add(Lead(
            kind="university",
            org_name=(profile.org_name or "").strip(),
            contact_name=name[:255],
            phone=ident.get("phone") or "",
            email=ident.get("email") or "",
            message="Регистрация на сайте: тип «Организация»",
            user_id=user.id,
        ))
    if profile.account_type == "teacher" and profile.invite_code:
        from app.services.teachers import apply_invite

        await apply_invite(db, user, profile.invite_code)
    return user


async def _active(user: User) -> User:
    if user.status == "inactive":
        raise HTTPException(status_code=403, detail="Account is deactivated")
    return user


# ── Email ─────────────────────────────────────────────────────────────────────

class RegisterIn(Profile):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


@router.post("/register", response_model=SessionOut, status_code=201)
async def register(data: RegisterIn, db: AsyncSession = Depends(get_db)):
    email = data.email.lower()
    exists = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="email_taken")
    user = await _create_user(db, data, email=email, hashed_password=hash_password(data.password))
    await db.commit()
    await db.refresh(user)
    return _session(user, True)


# ── Телефон ──────────────────────────────────────────────────────────────────

def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:  # 90 123 45 67 → +998…
        digits = "998" + digits
    if not 11 <= len(digits) <= 15:
        raise HTTPException(status_code=400, detail="invalid_phone")
    return "+" + digits


def _code_hash(phone: str, code: str) -> str:
    return hashlib.sha256(f"{settings.SECRET_KEY}:{phone}:{code}".encode()).hexdigest()


class OtpRequestIn(BaseModel):
    phone: str


@router.post("/otp/request")
async def otp_request(data: OtpRequestIn, db: AsyncSession = Depends(get_db)):
    phone = normalize_phone(data.phone)
    recent = (await db.execute(
        select(func.count()).where(
            OtpCode.target == phone,
            OtpCode.created_at > datetime.now(timezone.utc) - timedelta(minutes=10),
        )
    )).scalar() or 0
    if recent >= 5:
        raise HTTPException(status_code=429, detail="otp_too_many")
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(OtpCode(
        target=phone,
        code_hash=_code_hash(phone, code),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=settings.OTP_TTL_SEC),
    ))
    await db.commit()
    exists = (await db.execute(select(User.id).where(User.phone == phone))).scalar_one_or_none() is not None
    out: dict = {"phone": phone, "ttl": settings.OTP_TTL_SEC, "exists": exists}
    if is_dev():
        out["dev_code"] = code
        out["stub"] = True
        return out
    from app.services.sms import SmsError, send_otp

    try:
        await send_otp(phone, code)
    except SmsError:
        raise HTTPException(status_code=503, detail="sms_unavailable")
    return out


class OtpVerifyIn(Profile):
    phone: str
    code: str = Field(min_length=4, max_length=8)


@router.post("/otp/verify", response_model=SessionOut)
async def otp_verify(data: OtpVerifyIn, db: AsyncSession = Depends(get_db)):
    phone = normalize_phone(data.phone)
    otp = (await db.execute(
        select(OtpCode)
        .where(OtpCode.target == phone, OtpCode.used == False, OtpCode.expires_at > datetime.now(timezone.utc))  # noqa: E712
        .order_by(OtpCode.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    if not otp:
        raise HTTPException(status_code=400, detail="otp_expired")
    if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="otp_attempts")
    if not hmac.compare_digest(otp.code_hash, _code_hash(phone, data.code.strip())):
        otp.attempts += 1
        await db.commit()
        raise HTTPException(status_code=400, detail="otp_wrong")

    user = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
    is_new = user is None
    if is_new:
        user = await _create_user(db, data, phone=phone)
    otp.used = True
    await db.commit()
    await db.refresh(user)
    return _session(await _active(user), is_new)


# ── Telegram / Google ─────────────────────────────────────────────────────────

async def _social_login(db: AsyncSession, profile: Profile, field: str, value: str, extra: dict) -> SessionOut:
    user = (await db.execute(select(User).where(getattr(User, field) == value))).scalar_one_or_none()
    is_new = False
    if user is None and extra.get("email"):
        # Тот же email уже зарегистрирован — привязываем соцсеть к нему
        user = (await db.execute(select(User).where(func.lower(User.email) == extra["email"].lower()))).scalar_one_or_none()
        if user is not None:
            setattr(user, field, value)
    if user is None:
        is_new = True
        if not profile.full_name and extra.get("full_name"):
            profile.full_name = extra["full_name"]
        user = await _create_user(db, profile, **{field: value}, **({"email": extra["email"].lower()} if extra.get("email") else {}))
    await db.commit()
    await db.refresh(user)
    return _session(await _active(user), is_new)


class TelegramIn(Profile):
    id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    username: Optional[str] = None
    photo_url: Optional[str] = None
    auth_date: int
    hash: str


def telegram_signature_ok(fields: dict, bot_token: str) -> bool:
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields) if k != "hash" and fields[k] is not None)
    secret = hashlib.sha256(bot_token.encode()).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(fields.get("hash", "")))


@router.post("/telegram", response_model=SessionOut)
async def telegram_login(data: TelegramIn, db: AsyncSession = Depends(get_db)):
    if not settings.TELEGRAM_LOGIN_BOT_TOKEN:
        raise HTTPException(status_code=503, detail="telegram_not_configured")
    fields = data.model_dump(include={"id", "first_name", "last_name", "username", "photo_url", "auth_date", "hash"})
    if not telegram_signature_ok(fields, settings.TELEGRAM_LOGIN_BOT_TOKEN):
        raise HTTPException(status_code=401, detail="telegram_bad_signature")
    if time.time() - data.auth_date > 86400:
        raise HTTPException(status_code=401, detail="telegram_expired")
    name = " ".join(x for x in (data.first_name, data.last_name) if x) or data.username or ""
    return await _social_login(db, data, "telegram_id", str(data.id), {"full_name": name})


class GoogleIn(Profile):
    credential: str


@router.post("/google", response_model=SessionOut)
async def google_login(data: GoogleIn, db: AsyncSession = Depends(get_db)):
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=503, detail="google_not_configured")
    import httpx

    async with httpx.AsyncClient(timeout=8) as client:
        r = await client.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": data.credential})
    info = r.json() if r.status_code == 200 else {}
    if info.get("aud") != settings.GOOGLE_CLIENT_ID or info.get("email_verified") not in ("true", True):
        raise HTTPException(status_code=401, detail="google_bad_token")
    return await _social_login(db, data, "google_sub", str(info["sub"]), {"email": info.get("email"), "full_name": info.get("name")})


class MockSocialIn(Profile):
    provider: str = Field(pattern="^(telegram|google)$")
    external_id: str = Field(min_length=1, max_length=64)
    name: Optional[str] = None
    email: Optional[EmailStr] = None


@router.post("/mock-social", response_model=SessionOut)
async def mock_social(data: MockSocialIn, db: AsyncSession = Depends(get_db)):
    if not (is_dev() and settings.AUTH_MOCK_PROVIDERS):
        raise HTTPException(status_code=404, detail="Not found")
    field = "telegram_id" if data.provider == "telegram" else "google_sub"
    value = f"mock-{data.external_id}"
    return await _social_login(db, data, field, value, {"email": data.email, "full_name": data.name})


@router.get("/providers")
async def providers():
    from app.services.sms import eskiz_configured

    telegram_bot = settings.TELEGRAM_LOGIN_BOT_NAME.strip()
    telegram_token = settings.TELEGRAM_LOGIN_BOT_TOKEN.strip()
    return {
        "mock": is_dev() and settings.AUTH_MOCK_PROVIDERS,
        "telegram_bot": telegram_bot if telegram_bot and telegram_token else "",
        "google_client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "sms": settings.SMS_PROVIDER,
        "sms_ready": bool(is_dev() or eskiz_configured()),
    }
