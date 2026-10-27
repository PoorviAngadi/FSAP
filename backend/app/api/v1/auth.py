from datetime import timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import RegisterIn, UserCreateIn
from app.core import ratelimit, totp
from app.core.config import get_settings
from app.core.security import (
    ROLE_RANK,
    create_token,
    current_user,
    hash_password,
    password_problem,
    require_admin,
    verify_password,
)
from app.db import get_db
from app.models import User
from app.models.core import utcnow
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _user(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active,
            "mfa_enabled": u.mfa_enabled, "locked": bool(u.locked_until and _aware(u.locked_until) > utcnow()),
            "last_login_at": u.last_login_at}


def _aware(dt):
    return dt.replace(tzinfo=utcnow().tzinfo) if dt is not None and dt.tzinfo is None else dt


def _check_password(pw: str, email: str) -> None:
    if problem := password_problem(pw, email):
        raise HTTPException(422, problem)


@router.post("/register", status_code=201, dependencies=[Depends(ratelimit.limit("register", 5, 3600))])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    _check_password(body.password, body.email)
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    u = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), role="reporter")
    db.add(u)
    db.commit()
    return _user(u)


@router.post("/login", dependencies=[Depends(ratelimit.limit("login", 10, 60))])
def login(request: Request, username: str = Form(...), password: str = Form(...), otp: str | None = Form(None),
          db: Session = Depends(get_db)):
    """Password login. Accounts with 2FA must also send `otp` (6-digit code). 5 failures lock the account 15 min."""
    s = get_settings()
    ip = ratelimit.client_ip(request)
    email = username.strip().lower()
    u = db.scalar(select(User).where(User.email == email))
    now = utcnow()
    if u and u.locked_until and _aware(u.locked_until) > now:
        audit(db, u, "login_locked", "user", email, ip=ip)
        db.commit()
        raise HTTPException(423, f"Account locked after repeated failures. Try again after {_aware(u.locked_until):%H:%M} UTC.")

    def fail(reason: str, status: int = 401, msg: str = "Incorrect email or password"):
        if u:
            u.failed_logins = (u.failed_logins or 0) + 1
            if u.failed_logins >= s.max_failed_logins:
                u.locked_until, u.failed_logins = now + timedelta(minutes=s.lockout_minutes), 0
                reason += " (account locked)"
        audit(db, u, "login_failed", "user", email, after={"reason": reason}, ip=ip)
        db.commit()
        raise HTTPException(status, msg)

    if not u or not u.active or not verify_password(password, u.password_hash):
        fail("bad password")
    if u.mfa_enabled:
        if not otp:
            db.rollback()
            raise HTTPException(401, "otp_required")
        if not totp.verify(u.mfa_secret, otp):
            fail("bad otp", msg="Incorrect authentication code")
    u.failed_logins, u.locked_until, u.last_login_at = 0, None, now
    audit(db, u, "login_success", "user", email, ip=ip)
    db.commit()
    return {"access_token": create_token(u.id, u.role, u), "token_type": "bearer", "user": _user(u),
            "mfa_setup_required": s.require_staff_mfa and u.role != "reporter" and not u.mfa_enabled}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _user(user)


# ---------------------------------------------------------------- two-factor authentication
class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=128)


@router.post("/mfa/setup")
def mfa_setup(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Create a new secret. Scan the URI (or type the secret) in an authenticator app, then call /mfa/enable."""
    if user.mfa_enabled:
        raise HTTPException(409, "Two-factor authentication is already on")
    user.mfa_secret = totp.new_secret()
    db.commit()
    return {"secret": user.mfa_secret, "otpauth_uri": totp.provisioning_uri(user.mfa_secret, user.email)}


@router.post("/mfa/enable")
def mfa_enable(body: CodeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not user.mfa_secret or not totp.verify(user.mfa_secret, body.code):
        raise HTTPException(422, "Code did not match. Check the time on your phone and try again.")
    user.mfa_enabled = True
    audit(db, user, "mfa_enabled", "user", user.id)
    db.commit()
    return _user(user)


@router.post("/change-password")
def change_password(body: PasswordChangeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Current password is wrong")
    _check_password(body.new_password, user.email)
    user.password_hash = hash_password(body.new_password)
    audit(db, user, "password_changed", "user", user.id)
    db.commit()
    return {"access_token": create_token(user.id, user.role, user), "token_type": "bearer"}


# ---------------------------------------------------------------- user administration
class UserPatch(BaseModel):
    role: str | None = Field(default=None, pattern="^(reporter|investigator|admin|ml_admin|superadmin)$")
    active: bool | None = None
    unlock: bool = False
    reset_mfa: bool = False


@router.post("/users", status_code=201)
def create_user(body: UserCreateIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if ROLE_RANK[body.role] > ROLE_RANK[admin.role]:
        raise HTTPException(403, "Cannot create a user with a higher role than your own")
    _check_password(body.password, body.email)
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    u = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), role=body.role)
    db.add(u)
    db.flush()
    audit(db, admin, "create_user", "user", u.id, after={"email": u.email, "role": u.role})
    db.commit()
    return _user(u)


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [_user(u) for u in db.scalars(select(User).order_by(User.id)).all()]


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserPatch, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if ROLE_RANK[u.role] > ROLE_RANK[admin.role] or (body.role and ROLE_RANK[body.role] > ROLE_RANK[admin.role]):
        raise HTTPException(403, "Cannot manage a user with a higher role than your own")
    if u.id == admin.id and (body.active is False or body.role):
        raise HTTPException(409, "You cannot deactivate or change the role of your own account")
    before = _user(u)
    if body.role:
        u.role = body.role
    if body.active is not None:
        u.active = body.active
    if body.unlock:
        u.locked_until, u.failed_logins = None, 0
    if body.reset_mfa:
        u.mfa_enabled, u.mfa_secret = False, None
    audit(db, admin, "update_user", "user", u.id, before={k: str(v) for k, v in before.items()},
          after=body.model_dump(exclude_defaults=True))
    db.commit()
    return _user(u)
