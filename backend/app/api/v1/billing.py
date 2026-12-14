"""
Баланс и оплата:
  GET  /api/v1/billing/summary                 — баланс, партии, пакеты, лимиты
  POST /api/v1/billing/checkout                — создать платёж → ссылка на оплату
  GET  /api/v1/billing/payments                — история платежей
  GET  /api/v1/billing/payments/{id}           — платёж / чек
  POST /api/v1/billing/payments/{id}/mock-pay  — мок-оплата (PAYMENTS_MODE=mock)
  POST /api/v1/billing/payments/{id}/cancel    — отменить неоплаченный
  POST /api/v1/billing/payme                   — Payme Merchant API (JSON-RPC)
  POST /api/v1/billing/click/prepare|complete  — Click SHOP API
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import any_authenticated
from app.config import settings
from app.database import get_db
from app.models.billing import CreditLot, Payment
from app.models.user import User
from app.services import billing as bl
from app.services import payments as pay

router = APIRouter(prefix="/billing", tags=["billing"])


def _payment_out(p: Payment) -> dict:
    return {
        "id": str(p.id),
        "package_code": p.package_code,
        "credits": p.credits,
        "amount": p.amount,
        "currency": p.currency,
        "provider": p.provider,
        "status": p.status,
        "receipt_no": p.receipt_no,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "paid_at": p.paid_at.isoformat() if p.paid_at else None,
    }


@router.get("/summary")
async def summary(db: AsyncSession = Depends(get_db), user: User = Depends(any_authenticated)):
    lots = (await db.execute(
        select(CreditLot).where(CreditLot.user_id == user.id).order_by(CreditLot.expires_at)
    )).scalars().all()
    now = datetime.now(timezone.utc)
    out = {
        "balance": await bl.balance(db, user.id),
        "lots": [
            {
                "id": str(l.id),
                "source": l.source,
                "credits_total": l.credits_total,
                "credits_left": l.credits_left,
                "created_at": l.created_at.isoformat() if l.created_at else None,
                "expires_at": l.expires_at.isoformat(),
                "expired": l.expires_at <= now,
            }
            for l in lots
        ],
        "packages": [p.__dict__ for p in bl.packages()],
        "limits": bl.limits_public(),
        "payments_mode": "mock" if pay.is_mock() else "live",
    }
    if user.role == "teacher" and not user.org_id:
        from app.services.teachers import weekly_usage

        out["teacher"] = await weekly_usage(db, user)
    return out


class CheckoutIn(BaseModel):
    package_code: str
    provider: str = "payme"


@router.post("/checkout", status_code=201)
async def checkout(data: CheckoutIn, db: AsyncSession = Depends(get_db), user: User = Depends(any_authenticated)):
    pkg = bl.find_package(data.package_code)
    if not pkg:
        raise HTTPException(status_code=400, detail="unknown_package")
    if data.provider not in pay.PROVIDERS:
        raise HTTPException(status_code=400, detail="unknown_provider")
    if pay.is_mock() and not settings.ALLOW_MOCKS:
        raise HTTPException(status_code=503, detail="payments_unavailable")
    p = Payment(
        user_id=user.id,
        package_code=pkg.code,
        credits=pkg.credits,
        amount=pkg.price,
        provider=data.provider,
        meta={"mode": "mock" if pay.is_mock() else "live"},
    )
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return {**_payment_out(p), "checkout_url": pay.checkout_url(p)}


@router.get("/payments")
async def list_payments(db: AsyncSession = Depends(get_db), user: User = Depends(any_authenticated)):
    rows = (await db.execute(
        select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc())
    )).scalars().all()
    return [_payment_out(p) for p in rows]


async def _own_payment(db: AsyncSession, payment_id: uuid.UUID, user: User) -> Payment:
    p = await db.get(Payment, payment_id)
    if not p or (p.user_id != user.id and user.role != "superadmin"):
        raise HTTPException(status_code=404, detail="Payment not found")
    return p


@router.get("/payments/{payment_id}")
async def get_payment(payment_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(any_authenticated)):
    p = await _own_payment(db, payment_id, user)
    payer = await db.get(User, p.user_id)
    return {
        **_payment_out(p),
        "payer": (payer.full_name or payer.email or payer.phone) if payer else None,
        "payments_mode": "mock" if pay.is_mock() else "live",
    }


@router.post("/payments/{payment_id}/mock-pay")
async def mock_pay(payment_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(any_authenticated)):
    if not pay.is_mock() or not settings.ALLOW_MOCKS:
        raise HTTPException(status_code=404, detail="Not found")
    p = await _own_payment(db, payment_id, user)
    if p.status not in ("pending", "paid"):
        raise HTTPException(status_code=400, detail="payment_closed")
    p.provider_txn_id = p.provider_txn_id or f"mock-{uuid.uuid4().hex[:12]}"
    await bl.grant_payment(db, p)
    await db.commit()
    return _payment_out(p)


@router.post("/payments/{payment_id}/cancel")
async def cancel_payment(payment_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(any_authenticated)):
    p = await _own_payment(db, payment_id, user)
    if p.status == "pending":
        p.status = "cancelled"
        await db.commit()
    return _payment_out(p)


# ── Payme Merchant API ───────────────────────────────────────────────────────

def _rpc_error(rpc_id, code: int, message: str, data: str | None = None):
    err = {"code": code, "message": {"ru": message, "uz": message, "en": message}}
    if data:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": rpc_id, "error": err}


def _ms(dt: datetime | None) -> int:
    return int(dt.timestamp() * 1000) if dt else 0


def _payme_state(p: Payment) -> int:
    if p.status == "paid":
        return 2
    if p.status == "cancelled":
        return -2 if p.paid_at else -1
    return 1


def _payme_tx(p: Payment) -> dict:
    meta = p.meta or {}
    return {
        "create_time": int(meta.get("payme_create_time") or 0),
        "perform_time": _ms(p.paid_at) if p.status == "paid" else 0,
        "cancel_time": int(meta.get("payme_cancel_time") or 0),
        "transaction": str(p.id),
        "state": _payme_state(p),
        "reason": meta.get("payme_reason"),
    }


@router.post("/payme", include_in_schema=False)
async def payme_rpc(request: Request, authorization: str | None = Header(None), db: AsyncSession = Depends(get_db)):
    body = await request.json()
    rpc_id = body.get("id")
    if not pay.payme_auth_ok(authorization):
        return _rpc_error(rpc_id, -32504, "Недостаточно привилегий")
    method = body.get("method")
    params = body.get("params") or {}

    async def by_order() -> Payment | None:
        order_id = (params.get("account") or {}).get("order_id")
        try:
            return await db.get(Payment, uuid.UUID(str(order_id)))
        except (ValueError, TypeError):
            return None

    async def by_txn() -> Payment | None:
        return (await db.execute(select(Payment).where(Payment.provider_txn_id == str(params.get("id"))))).scalar_one_or_none()

    if method == "CheckPerformTransaction":
        p = await by_order()
        if not p or p.provider != "payme" or p.status != "pending":
            return _rpc_error(rpc_id, -31050, "Заказ не найден", "order_id")
        if int(params.get("amount", 0)) != p.amount * 100:
            return _rpc_error(rpc_id, -31001, "Неверная сумма")
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {"allow": True}}

    if method == "CreateTransaction":
        existing = await by_txn()
        if existing:
            if existing.status != "pending":
                return _rpc_error(rpc_id, -31008, "Транзакция закрыта")
            return {"jsonrpc": "2.0", "id": rpc_id, "result": {
                "create_time": int(existing.meta.get("payme_create_time") or 0),
                "transaction": str(existing.id), "state": 1}}
        p = await by_order()
        if not p or p.provider != "payme" or p.status != "pending":
            return _rpc_error(rpc_id, -31050, "Заказ не найден", "order_id")
        if p.provider_txn_id:
            return _rpc_error(rpc_id, -31050, "Заказ уже ожидает оплату", "order_id")
        if int(params.get("amount", 0)) != p.amount * 100:
            return _rpc_error(rpc_id, -31001, "Неверная сумма")
        p.provider_txn_id = str(params.get("id"))
        p.meta = {**(p.meta or {}), "payme_create_time": int(params.get("time") or _ms(datetime.now(timezone.utc)))}
        await db.commit()
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {
            "create_time": p.meta["payme_create_time"], "transaction": str(p.id), "state": 1}}

    if method == "PerformTransaction":
        p = await by_txn()
        if not p:
            return _rpc_error(rpc_id, -31003, "Транзакция не найдена")
        if p.status == "cancelled":
            return _rpc_error(rpc_id, -31008, "Транзакция отменена")
        await bl.grant_payment(db, p)
        await db.commit()
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {
            "transaction": str(p.id), "perform_time": _ms(p.paid_at), "state": 2}}

    if method == "CancelTransaction":
        p = await by_txn()
        if not p:
            return _rpc_error(rpc_id, -31003, "Транзакция не найдена")
        if p.status != "cancelled":
            if p.status == "paid":
                # Списываем неиспользованный остаток купленной партии
                lot = (await db.execute(select(CreditLot).where(CreditLot.payment_id == p.id))).scalar_one_or_none()
                if lot:
                    lot.credits_left = 0
            p.status = "cancelled"
            p.meta = {**(p.meta or {}), "payme_cancel_time": _ms(datetime.now(timezone.utc)),
                      "payme_reason": params.get("reason")}
            await db.commit()
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {
            "transaction": str(p.id), "cancel_time": int(p.meta.get("payme_cancel_time") or 0),
            "state": _payme_state(p)}}

    if method == "CheckTransaction":
        p = await by_txn()
        if not p:
            return _rpc_error(rpc_id, -31003, "Транзакция не найдена")
        return {"jsonrpc": "2.0", "id": rpc_id, "result": _payme_tx(p)}

    if method == "GetStatement":
        start = datetime.fromtimestamp(int(params.get("from", 0)) / 1000, tz=timezone.utc)
        end = datetime.fromtimestamp(int(params.get("to", 0)) / 1000, tz=timezone.utc)
        rows = (await db.execute(
            select(Payment).where(
                Payment.provider == "payme",
                Payment.provider_txn_id.is_not(None),
                Payment.created_at >= start,
                Payment.created_at <= end,
            )
        )).scalars().all()
        return {"jsonrpc": "2.0", "id": rpc_id, "result": {"transactions": [
            {"id": p.provider_txn_id, "time": int(p.meta.get("payme_create_time") or 0),
             "amount": p.amount * 100, "account": {"order_id": str(p.id)}, **_payme_tx(p)}
            for p in rows
        ]}}

    return _rpc_error(rpc_id, -32601, "Метод не найден")


# ── Click SHOP API ───────────────────────────────────────────────────────────

async def _click_form(request: Request) -> dict:
    form = await request.form()
    return {k: v for k, v in form.items()}


async def _click_payment(db: AsyncSession, data: dict) -> Payment | None:
    try:
        return await db.get(Payment, uuid.UUID(str(data.get("merchant_trans_id"))))
    except (ValueError, TypeError):
        return None


@router.post("/click/prepare", include_in_schema=False)
async def click_prepare(request: Request, db: AsyncSession = Depends(get_db)):
    data = await _click_form(request)
    base = {"click_trans_id": data.get("click_trans_id"), "merchant_trans_id": data.get("merchant_trans_id")}
    if not pay.click_sign_ok(data, complete=False):
        return {**base, "error": -1, "error_note": "SIGN CHECK FAILED"}
    p = await _click_payment(db, data)
    if not p or p.provider != "click":
        return {**base, "error": -5, "error_note": "Order not found"}
    if p.status == "paid":
        return {**base, "error": -4, "error_note": "Already paid"}
    if p.status == "cancelled":
        return {**base, "error": -9, "error_note": "Transaction cancelled"}
    if int(float(data.get("amount", 0))) != p.amount:
        return {**base, "error": -2, "error_note": "Incorrect amount"}
    p.provider_txn_id = str(data.get("click_trans_id"))
    await db.commit()
    return {**base, "merchant_prepare_id": str(p.id), "error": 0, "error_note": "Success"}


@router.post("/click/complete", include_in_schema=False)
async def click_complete(request: Request, db: AsyncSession = Depends(get_db)):
    data = await _click_form(request)
    base = {"click_trans_id": data.get("click_trans_id"), "merchant_trans_id": data.get("merchant_trans_id")}
    if not pay.click_sign_ok(data, complete=True):
        return {**base, "error": -1, "error_note": "SIGN CHECK FAILED"}
    p = await _click_payment(db, data)
    if not p or p.provider != "click":
        return {**base, "error": -5, "error_note": "Order not found"}
    if p.status == "cancelled":
        return {**base, "error": -9, "error_note": "Transaction cancelled"}
    if int(str(data.get("error", "0"))) < 0:
        if p.status == "pending":
            p.status = "cancelled"
            await db.commit()
        return {**base, "error": -9, "error_note": "Transaction cancelled"}
    await bl.grant_payment(db, p)
    await db.commit()
    return {**base, "merchant_confirm_id": str(p.id), "error": 0, "error_note": "Success"}
