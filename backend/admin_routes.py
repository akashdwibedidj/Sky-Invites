"""
Admin API routes — all endpoints require an authenticated admin user (`require_admin`).
"""

import hmac
import io
import os
import re
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4
from urllib.parse import parse_qs, urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from PIL import Image, UnidentifiedImageError

from auth import JWT_ALGORITHM, JWT_SECRET, create_access_token, hash_password
from auth_routes import _user_out
from config import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from credits import grant_free_tier_credits
from db import (
    AdminAuditLog,
    BusinessEnquiry,
    ContactMessage,
    CreditLedger,
    Invitation,
    Order,
    Scene,
    SiteInvitationExample,
    SiteTestimonial,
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


class AdminCreateUserRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    account_type: Literal["individual", "business"] = "individual"


class UserActiveRequest(BaseModel):
    is_active: bool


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


_SITE_TESTIMONIALS_DIR = Path(__file__).resolve().parent.parent / "media" / "site-content" / "testimonials"
_SITE_IMAGE_MAX_BYTES = 5 * 1024 * 1024


def _youtube_video_id(value: str) -> str:
    parsed = urlparse(value.strip())
    host = (parsed.hostname or "").lower()
    video_id = ""
    if host in {"youtu.be", "www.youtu.be"}:
        video_id = parsed.path.strip("/").split("/")[0]
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com"}:
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        else:
            match = re.match(r"^/(?:embed|shorts)/([^/]+)", parsed.path)
            video_id = match.group(1) if match else ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise HTTPException(status_code=422, detail="Enter a valid YouTube video URL.")
    return video_id


class SiteExampleRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    category: Literal["Wedding", "Engagement", "Birthday", "Baby Shower", "Anniversary", "Corporate"]
    caption: str = Field("", max_length=1000)
    youtube_url: str = Field(..., min_length=8, max_length=500)
    sort_order: int = Field(0, ge=0, le=10000)
    is_published: bool = True


class SiteTestimonialRequest(BaseModel):
    client_name: str = Field(..., min_length=1, max_length=120)
    event_label: str = Field("", max_length=120)
    quote: str = Field("", max_length=2000)
    screenshot_url: str = Field("", max_length=500)
    sort_order: int = Field(0, ge=0, le=10000)
    is_published: bool = True


def _validate_testimonial_image_url(value: str) -> str:
    if value and not re.fullmatch(r"/api/site-content/testimonial-images/[a-f0-9]{32}\.(?:png|jpg|webp)", value):
        raise HTTPException(status_code=422, detail="Choose a valid uploaded screenshot.")
    return value


def _example_out(item: SiteInvitationExample) -> dict:
    return {
        "id": item.id,
        "title": item.title,
        "category": item.category,
        "caption": item.caption,
        "videoId": item.youtube_video_id,
        "posterImage": f"https://img.youtube.com/vi/{item.youtube_video_id}/hqdefault.jpg",
        "youtubeUrl": f"https://www.youtube.com/watch?v={item.youtube_video_id}",
        "sortOrder": item.sort_order,
        "isPublished": item.is_published,
    }


def _testimonial_out(item: SiteTestimonial) -> dict:
    return {
        "id": item.id,
        "clientName": item.client_name,
        "eventLabel": item.event_label,
        "quote": item.quote,
        "screenshotUrl": item.screenshot_url,
        "sortOrder": item.sort_order,
        "isPublished": item.is_published,
    }


@admin_router.get("/site-content")
def list_site_content():
    with get_session() as session:
        examples = session.query(SiteInvitationExample).order_by(SiteInvitationExample.sort_order, SiteInvitationExample.created_at.desc()).all()
        testimonials = session.query(SiteTestimonial).order_by(SiteTestimonial.sort_order, SiteTestimonial.created_at.desc()).all()
        return {
            "examples": [_example_out(item) for item in examples],
            "testimonials": [_testimonial_out(item) for item in testimonials],
        }


@admin_router.post("/site-content/examples")
def create_site_example(body: SiteExampleRequest):
    video_id = _youtube_video_id(body.youtube_url)
    with get_session() as session:
        item = SiteInvitationExample(
            id=uuid4().hex,
            title=body.title.strip(),
            category=body.category.strip(),
            caption=body.caption.strip(),
            youtube_video_id=video_id,
            sort_order=body.sort_order,
            is_published=body.is_published,
        )
        session.add(item)
        session.flush()
        return _example_out(item)


@admin_router.put("/site-content/examples/{item_id}")
def update_site_example(item_id: str, body: SiteExampleRequest):
    video_id = _youtube_video_id(body.youtube_url)
    with get_session() as session:
        item = session.query(SiteInvitationExample).filter(SiteInvitationExample.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Invitation example not found.")
        item.title = body.title.strip()
        item.category = body.category.strip()
        item.caption = body.caption.strip()
        item.youtube_video_id = video_id
        item.sort_order = body.sort_order
        item.is_published = body.is_published
        session.flush()
        return _example_out(item)


@admin_router.delete("/site-content/examples/{item_id}")
def delete_site_example(item_id: str):
    with get_session() as session:
        item = session.query(SiteInvitationExample).filter(SiteInvitationExample.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Invitation example not found.")
        session.delete(item)
        return {"ok": True}


@admin_router.post("/site-content/testimonials")
def create_site_testimonial(body: SiteTestimonialRequest):
    _validate_testimonial_image_url(body.screenshot_url)
    if not body.quote.strip() and not body.screenshot_url.strip():
        raise HTTPException(status_code=422, detail="Add testimonial text or upload a screenshot.")
    with get_session() as session:
        item = SiteTestimonial(
            id=uuid4().hex,
            client_name=body.client_name.strip(),
            event_label=body.event_label.strip(),
            quote=body.quote.strip(),
            screenshot_url=body.screenshot_url.strip(),
            sort_order=body.sort_order,
            is_published=body.is_published,
        )
        session.add(item)
        session.flush()
        return _testimonial_out(item)


@admin_router.put("/site-content/testimonials/{item_id}")
def update_site_testimonial(item_id: str, body: SiteTestimonialRequest):
    _validate_testimonial_image_url(body.screenshot_url)
    if not body.quote.strip() and not body.screenshot_url.strip():
        raise HTTPException(status_code=422, detail="Add testimonial text or upload a screenshot.")
    with get_session() as session:
        item = session.query(SiteTestimonial).filter(SiteTestimonial.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Testimonial not found.")
        item.client_name = body.client_name.strip()
        item.event_label = body.event_label.strip()
        item.quote = body.quote.strip()
        item.screenshot_url = body.screenshot_url.strip()
        item.sort_order = body.sort_order
        item.is_published = body.is_published
        session.flush()
        return _testimonial_out(item)


@admin_router.delete("/site-content/testimonials/{item_id}")
def delete_site_testimonial(item_id: str):
    with get_session() as session:
        item = session.query(SiteTestimonial).filter(SiteTestimonial.id == item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Testimonial not found.")
        session.delete(item)
        return {"ok": True}


@admin_router.post("/site-content/testimonial-image")
async def upload_testimonial_image(request: Request):
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(status_code=415, detail="Upload a PNG, JPEG, or WebP image.")
    chunks = []
    total_bytes = 0
    async for chunk in request.stream():
        total_bytes += len(chunk)
        if total_bytes > _SITE_IMAGE_MAX_BYTES:
            raise HTTPException(status_code=413, detail="Screenshot must be 5 MB or smaller.")
        chunks.append(chunk)
    data = b"".join(chunks)
    try:
        image = Image.open(io.BytesIO(data))
        image_format = (image.format or "").upper()
        if image.width * image.height > 20_000_000:
            raise HTTPException(status_code=413, detail="Screenshot dimensions must be 20 megapixels or smaller.")
        image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(status_code=415, detail="Upload a PNG, JPEG, or WebP image.")
    extensions = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
    if image_format not in extensions:
        raise HTTPException(status_code=415, detail="Upload a PNG, JPEG, or WebP image.")
    expected_format = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}[content_type]
    if image_format != expected_format:
        raise HTTPException(status_code=415, detail="Image content does not match its file type.")
    _SITE_TESTIMONIALS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}.{extensions[image_format]}"
    (_SITE_TESTIMONIALS_DIR / filename).write_bytes(data)
    return {"url": f"/api/site-content/testimonial-images/{filename}"}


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
                    "isActive": bool(u.is_active),
                    "imageCredits": balances.get(u.id, {}).get("image", 0),
                    "videoCredits": balances.get(u.id, {}).get("video", 0),
                    "createdAt": u.created_at.isoformat() if u.created_at else None,
                }
                for u in users
            ],
        }


@admin_router.post("/users")
def create_user(body: AdminCreateUserRequest, admin_email: str = Depends(require_dedicated_admin)):
    email = body.email.strip().lower()
    name = body.name.strip()
    if not name or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid name and email address.")

    with get_session() as session:
        existing = session.query(User).filter(func.lower(User.email) == email).first()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

        user = User(
            id=str(uuid4()),
            email=email,
            name=name,
            password_hash=hash_password(body.password),
            account_type=body.account_type,
            is_active=True,
        )
        session.add(user)
        session.flush()
        grant_free_tier_credits(user.id, session=session)
        _log_audit(
            session,
            admin_id=None,
            action="create_user",
            target_type="user",
            target_id=user.id,
            details={"admin_email": admin_email, "email": email, "account_type": body.account_type},
        )
        return {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "accountType": user.account_type,
            "isAdmin": bool(user.is_admin),
            "isActive": bool(user.is_active),
        }


@admin_router.patch("/users/{user_id}/active")
def set_user_active(
    user_id: str,
    body: UserActiveRequest,
    admin_email: str = Depends(require_dedicated_admin),
):
    with get_session() as session:
        target = session.query(User).filter(User.id == user_id).first()
        if not target:
            raise HTTPException(status_code=404, detail="User not found.")

        target.is_active = body.is_active
        _log_audit(
            session,
            admin_id=None,
            action="activate_user" if body.is_active else "deactivate_user",
            target_type="user",
            target_id=user_id,
            details={"admin_email": admin_email, "is_active": body.is_active, "email": target.email},
        )
        session.commit()
        return {"userId": user_id, "isActive": bool(target.is_active)}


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
        if not target.is_active:
            raise HTTPException(status_code=409, detail="This account is inactive.")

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
                    "name": e.contact_name,
                    "email": e.email,
                    "company": e.business_name,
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
