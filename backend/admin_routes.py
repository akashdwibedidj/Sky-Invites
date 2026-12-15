"""
Admin API routes — all endpoints require an authenticated admin user (`require_admin`).
"""

import hmac
import os
from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pydantic import BaseModel, Field
from sqlalchemy import func, or_

from auth import JWT_ALGORITHM, JWT_SECRET, create_access_token
from auth_routes import _user_out
from db import (
    AdminAuditLog,
    BusinessEnquiry,
    ContactMessage,
    CreditLedger,
    Invitation,
    Order,
    Scene,
    User,
    Waitlist,
    get_session,
)

_ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@skyinvites.in").strip().lower()
_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "DSDKfj215*3)+rs*")
_admin_bearer = HTTPBearer(auto_error=False)


def require_dedicated_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_admin_bearer),
) -> str:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin not authenticated")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("role") != "admin" or payload.get("sub") != _ADMIN_EMAIL:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
        return str(payload["sub"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired admin token")


class AdminLoginRequest(BaseModel):
    email: str
    password: str


admin_auth_router = APIRouter(prefix="/api/admin", tags=["admin"])


@admin_auth_router.post("/login")
def admin_login(body: AdminLoginRequest):
    email_ok = hmac.compare_digest(body.email.strip().lower(), _ADMIN_EMAIL)
    pass_ok = hmac.compare_digest(body.password, _ADMIN_PASSWORD)
    if not (email_ok and pass_ok):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin credentials")
    token = jwt.encode({"sub": _ADMIN_EMAIL, "role": "admin"}, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return {"access_token": token, "token_type": "bearer", "email": _ADMIN_EMAIL}


admin_router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(require_dedicated_admin)],
)


class CreditAdjustRequest(BaseModel):
    credit_type: Literal["image", "video"] = "image"
    amount: int = Field(..., description="Positive to grant, negative to deduct")
    reason: str = Field(..., min_length=3, max_length=255)


class ToggleAdminRequest(BaseModel):
    is_admin: bool


def _log_audit(
    session,
    admin_id: str,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    details: Optional[dict] = None,
) -> None:
    session.add(
        AdminAuditLog(
            admin_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
        )
    )


@admin_router.get("/overview")
def get_overview():
    with get_session() as session:
        total_users = session.query(func.count(User.id)).scalar() or 0
        total_invitations = session.query(func.count(Invitation.id)).scalar() or 0
        total_orders = session.query(func.count(Order.id)).scalar() or 0
        paid_revenue_paise = (
            session.query(func.coalesce(func.sum(Order.amount_paise), 0))
            .filter(Order.status == "paid")
            .scalar()
            or 0
        )
        total_credits_issued = (
            session.query(func.coalesce(func.sum(CreditLedger.amount), 0))
            .filter(CreditLedger.amount > 0)
            .scalar()
            or 0
        )
        waitlist_count = session.query(func.count(Waitlist.id)).scalar() or 0
        contact_count = session.query(func.count(ContactMessage.id)).scalar() or 0
        enquiry_count = session.query(func.count(BusinessEnquiry.id)).scalar() or 0

        return {
            "totalUsers": total_users,
            "totalInvitations": total_invitations,
            "totalOrders": total_orders,
            "paidRevenuePaise": int(paid_revenue_paise),
            "totalCreditsIssued": int(total_credits_issued),
            "leadsCount": waitlist_count + contact_count + enquiry_count,
            "waitlistCount": waitlist_count,
            "contactCount": contact_count,
            "enquiryCount": enquiry_count,
        }


@admin_router.get("/users")
def list_users(
    q: Optional[str] = Query(None, max_length=120),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    with get_session() as session:
        query = session.query(User)
        if q:
            pattern = f"%{q.strip()}%"
            query = query.filter(
                or_(User.email.ilike(pattern), User.name.ilike(pattern), User.id.ilike(pattern))
            )
        total = query.count()
        users = query.order_by(User.created_at.desc()).offset(offset).limit(limit).all()

        user_ids = [u.id for u in users]
        balances: dict[str, dict[str, int]] = {}
        if user_ids:
            rows = (
                session.query(
                    CreditLedger.user_id,
                    CreditLedger.credit_type,
                    func.coalesce(func.sum(CreditLedger.amount), 0),
                )
                .filter(CreditLedger.user_id.in_(user_ids))
                .group_by(CreditLedger.user_id, CreditLedger.credit_type)
                .all()
            )
            for uid, ctype, bal in rows:
                balances.setdefault(uid, {"image": 0, "video": 0})[ctype] = int(bal)

        return {
            "total": total,
            "items": [
                {
                    "id": u.id,
                    "name": u.name,
                    "email": u.email,
                    "accountType": u.account_type,
                    "isAdmin": bool(u.is_admin),
                    "imageCredits": balances.get(u.id, {}).get("image", 0),
                    "videoCredits": balances.get(u.id, {}).get("video", 0),
                    "createdAt": u.created_at.isoformat() if u.created_at else None,
                }
                for u in users
            ],
        }


@admin_router.post("/users/{user_id}/credits")
def adjust_user_credits(
    user_id: str,
    body: CreditAdjustRequest,
    admin_email: str = Depends(require_dedicated_admin),
):
    if body.amount == 0:
        raise HTTPException(status_code=422, detail="Amount must be non-zero.")

    with get_session() as session:
        target = session.query(User).filter(User.id == user_id).first()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")

        session.add(
            CreditLedger(
                user_id=user_id,
                credit_type=body.credit_type,
                amount=body.amount,
                reason="admin_grant",
                reference_id=f"admin_{uuid4().hex}",
                note=body.reason,
            )
        )
        _log_audit(
            session,
            admin_id=None,
            action="adjust_credits",
            target_type="user",
            target_id=user_id,
            details={"admin_email": admin_email, "credit_type": body.credit_type, "amount": body.amount, "reason": body.reason},
        )
        session.commit()

        new_balance = (
            session.query(func.coalesce(func.sum(CreditLedger.amount), 0))
            .filter(CreditLedger.user_id == user_id, CreditLedger.credit_type == body.credit_type)
            .scalar()
            or 0
        )
        return {"userId": user_id, "creditType": body.credit_type, "credits": int(new_balance)}


@admin_router.post("/users/{user_id}/impersonate")
def impersonate_user(
    user_id: str,
    admin_email: str = Depends(require_dedicated_admin),
):
    with get_session() as session:
        target = session.query(User).filter(User.id == user_id).first()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")

        _log_audit(
            session,
            admin_id=None,
            action="impersonate_user",
            target_type="user",
            target_id=user_id,
            details={"admin_email": admin_email, "target_email": target.email},
        )
        session.commit()
        token = create_access_token(target.id)
        return {"access_token": token, "token_type": "bearer", "user": _user_out(target)}


@admin_router.patch("/users/{user_id}/admin")
def set_user_admin(
    user_id: str,
    body: ToggleAdminRequest,
    admin_email: str = Depends(require_dedicated_admin),
):
    with get_session() as session:
        target = session.query(User).filter(User.id == user_id).first()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")

        target.is_admin = body.is_admin
        _log_audit(
            session,
            admin_id=None,
            action="set_admin_role",
            target_type="user",
            target_id=user_id,
            details={"admin_email": admin_email, "is_admin": body.is_admin},
        )
        session.commit()
        return {"userId": user_id, "isAdmin": bool(target.is_admin)}


@admin_router.get("/orders")
def list_orders(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    with get_session() as session:
        total = session.query(func.count(Order.id)).scalar() or 0
        orders = session.query(Order).order_by(Order.created_at.desc()).offset(offset).limit(limit).all()
        return {
            "total": total,
            "items": [
                {
                    "id": o.id,
                    "userId": o.user_id,
                    "packId": o.pack_id,
                    "amountPaise": o.amount_paise,
                    "credits": o.credits,
                    "status": o.status,
                    "createdAt": o.created_at.isoformat() if o.created_at else None,
                }
                for o in orders
            ],
        }


@admin_router.get("/invitations")
def list_invitations(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    with get_session() as session:
        total = session.query(func.count(Invitation.id)).scalar() or 0
        items = (
            session.query(Invitation)
            .order_by(Invitation.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        inv_ids = [inv.id for inv in items]
        failed_map: dict[str, int] = {}
        if inv_ids:
            scene_rows = (
                session.query(Scene.invitation_id, func.count(Scene.id))
                .filter(Scene.invitation_id.in_(inv_ids), Scene.status.in_(["failed", "error"]))
                .group_by(Scene.invitation_id)
                .all()
            )
            failed_map = {iid: int(cnt) for iid, cnt in scene_rows}

        return {
            "total": total,
            "items": [
                {
                    "id": inv.id,
                    "userId": inv.user_id,
                    "type": inv.type,
                    "status": inv.status,
                    "failedScenes": failed_map.get(inv.id, 0),
                    "createdAt": inv.created_at.isoformat() if inv.created_at else None,
                }
                for inv in items
            ],
        }


@admin_router.get("/leads")
def list_leads(limit: int = Query(25, ge=1, le=100)):
    with get_session() as session:
        waitlist = session.query(Waitlist).order_by(Waitlist.created_at.desc()).limit(limit).all()
        contacts = session.query(ContactMessage).order_by(ContactMessage.created_at.desc()).limit(limit).all()
        enquiries = session.query(BusinessEnquiry).order_by(BusinessEnquiry.created_at.desc()).limit(limit).all()
        return {
            "waitlist": [
                {
                    "id": w.id,
                    "email": w.email,
                    "createdAt": w.created_at.isoformat() if w.created_at else None,
                }
                for w in waitlist
            ],
            "contacts": [
                {
                    "id": c.id,
                    "name": c.name,
                    "email": c.email,
                    "subject": c.subject,
                    "message": c.message,
                    "createdAt": c.created_at.isoformat() if c.created_at else None,
                }
                for c in contacts
            ],
            "enquiries": [
                {
                    "id": e.id,
                    "name": e.name,
                    "email": e.email,
                    "company": e.company,
                    "message": e.message,
                    "createdAt": e.created_at.isoformat() if e.created_at else None,
                }
                for e in enquiries
            ],
        }


@admin_router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    with get_session() as session:
        total = session.query(func.count(AdminAuditLog.id)).scalar() or 0
        logs = (
            session.query(AdminAuditLog)
            .order_by(AdminAuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return {
            "total": total,
            "items": [
                {
                    "id": log.id,
                    "adminId": log.admin_id,
                    "action": log.action,
                    "targetType": log.target_type,
                    "targetId": log.target_id,
                    "details": log.details,
                    "createdAt": log.created_at.isoformat() if log.created_at else None,
                }
                for log in logs
            ],
        }
