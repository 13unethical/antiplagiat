"""
Преподаватель без вуза (Free Teacher):
  GET  /api/v1/teacher/status                — статус подтверждения, недельная квота, приглашения
  POST /api/v1/teacher/verify/email/request  — код на почту вуза (домен из TEACHER_EMAIL_DOMAINS)
  POST /api/v1/teacher/verify/email/confirm  — код верный → pending (одобряет суперадмин)
  POST /api/v1/teacher/verify/document       — справка/удостоверение → pending (ручная проверка)
  POST /api/v1/teacher/invites               — пригласить коллегу (до TEACHER_INVITES_LIMIT)
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.config import settings
from app.database import get_db
from app.models.billing import OtpCode, TeacherInvite
from app.models.user import User
from app.services import teachers as tch
from app.services.devmode import is_dev
from app.services.email import send_notice_email

router = APIRouter(prefix="/teacher", tags=["teacher"])

teacher_only = require_role("teacher", "user")

DOC_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf", ".heic", ".webp"}


def _hash(target: str, code: str) -> str:
    return hashlib.sha256(f"{settings.SECRET_KEY}:{target}:{code}".encode()).hexdigest()


@router.get("/status")
async def status(db: AsyncSession = Depends(get_db), user: User = Depends(teacher_only)):
    invites = (await db.execute(
        select(TeacherInvite).where(TeacherInvite.inviter_id == user.id).order_by(TeacherInvite.created_at.desc())
    )).scalars().all()
    used_names = {}
    for inv in invites:
        if inv.used_by:
            u = await db.get(User, inv.used_by)
            used_names[inv.id] = (u.full_name or u.email or u.phone) if u else None
    return {
        "verification": {
            "status": user.verification_status,
            "method": user.verification_method,
            "email": user.verification_email,
            "note": user.verification_note,
            "submitted_at": user.verification_submitted_at.isoformat() if user.verification_submitted_at else None,
            "verified_at": user.verified_at.isoformat() if user.verified_at else None,
        },
        "usage": await tch.weekly_usage(db, user),
        "domains": tch.email_domains(),
        "invites_limit": settings.TEACHER_INVITES_LIMIT,
        "invites": [
            {
                "id": str(i.id),
                "email": i.email,
                "url": tch.invite_url(i.code),
                "used": i.used_by is not None,
                "used_by_name": used_names.get(i.id),
                "created_at": i.created_at.isoformat(),
            }
            for i in invites
        ],
    }


class EmailRequestIn(BaseModel):
    email: EmailStr


@router.post("/verify/email/request")
async def verify_email_request(data: EmailRequestIn, db: AsyncSession = Depends(get_db), user: User = Depends(teacher_only)):
    email = data.email.lower()
    if not tch.is_university_email(email):
        raise HTTPException(status_code=400, detail="domain_not_allowed")
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(OtpCode(
        target=email,
        code_hash=_hash(email, code),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
    ))
    await db.commit()
    await send_notice_email(email, "Код подтверждения Markly", [f"Ваш код: {code}", "Код действует 30 минут."])
    out = {"sent": True}
    if is_dev() and not settings.SMTP_HOST:
        out["dev_code"] = code
    return out


class EmailConfirmIn(BaseModel):
    email: EmailStr
    code: str


@router.post("/verify/email/confirm")
async def verify_email_confirm(data: EmailConfirmIn, db: AsyncSession = Depends(get_db), user: User = Depends(teacher_only)):
    email = data.email.lower()
    otp = (await db.execute(
        select(OtpCode)
        .where(OtpCode.target == email, OtpCode.used == False, OtpCode.expires_at > datetime.now(timezone.utc))  # noqa: E712
        .order_by(OtpCode.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    if not otp:
        raise HTTPException(status_code=400, detail="otp_expired")
    if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="otp_attempts")
    if not hmac.compare_digest(otp.code_hash, _hash(email, data.code.strip())):
        otp.attempts += 1
        await db.commit()
        raise HTTPException(status_code=400, detail="otp_wrong")
    if user.verification_status == "verified":
        raise HTTPException(status_code=400, detail="already_verified")
    otp.used = True
    user.verification_email = email
    if user.role == "user":
        user.account_type = "teacher"
    user.verification_status = "pending"
    user.verification_method = "email"
    user.verification_note = None
    user.verification_submitted_at = datetime.now(timezone.utc)
    if not user.email:
        taken = (await db.execute(select(User.id).where(func.lower(User.email) == email))).scalar_one_or_none()
        if not taken:
            user.email = email
    await db.commit()
    return {"status": user.verification_status}


@router.post("/verify/document")
async def verify_document(
    file: UploadFile = File(...),
    note: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(teacher_only),
):
    if user.verification_status == "verified":
        raise HTTPException(status_code=400, detail="already_verified")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in DOC_EXTENSIONS:
        raise HTTPException(status_code=400, detail="unsupported_file")
    content = await file.read()
    if not content or len(content) > settings.TEACHER_DOC_MAX_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail="file_too_large")
    folder = Path(settings.UPLOAD_DIR) / "verification" / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now(timezone.utc):%Y%m%d%H%M%S}{suffix}"
    path.write_bytes(content)
    if user.role == "user":
        user.account_type = "teacher"
    user.verification_status = "pending"
    user.verification_method = "document"
    user.verification_doc_path = str(path)
    user.verification_note = (note or "").strip()[:1000] or None
    user.verification_submitted_at = datetime.now(timezone.utc)
    await db.commit()
    return {"status": user.verification_status}


class InviteIn(BaseModel):
    email: Optional[EmailStr] = None


@router.post("/invites", status_code=201)
async def create_invite(data: InviteIn, db: AsyncSession = Depends(get_db), user: User = Depends(teacher_only)):
    invite = await tch.create_invite(db, user, data.email.lower() if data.email else None)
    await db.commit()
    url = tch.invite_url(invite.code)
    if invite.email:
        await send_notice_email(
            invite.email,
            "Приглашение в Markly",
            [f"{user.full_name} приглашает вас проверять работы в Markly.",
             f"Преподавателям — {settings.TEACHER_FREE_WEEKLY} полных проверок в неделю бесплатно."],
            url,
        )
    return {"id": str(invite.id), "url": url, "email": invite.email}
