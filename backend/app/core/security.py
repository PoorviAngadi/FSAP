from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import get_db

ROLE_RANK = {"reporter": 0, "investigator": 1, "ml_admin": 1, "admin": 2, "superadmin": 3}
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


COMMON_PASSWORDS = {"password123", "admin12345", "qwerty12345", "1234567890", "password1234", "welcome123",
                    "iloveyou123", "abc1234567", "letmein1234", "changeme123"}


def password_problem(pw: str, email: str = "") -> str | None:
    """Password policy (SRS 7.1): None if acceptable, else a message for the user."""
    if len(pw) < 10:
        return "Password must be at least 10 characters"
    if not any(c.isalpha() for c in pw) or not any(c.isdigit() for c in pw):
        return "Password must contain letters and numbers"
    if pw.lower() in COMMON_PASSWORDS or (email and email.split("@")[0].lower() in pw.lower()):
        return "Password is too easy to guess"
    return None


def _pw_version(user) -> str:
    # changes whenever the password hash changes -> old tokens stop working after a password change
    return user.password_hash[-10:]


def create_token(user_id: int, role: str, user=None) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.access_token_minutes)
    claims = {"sub": str(user_id), "role": role, "exp": exp}
    if user is not None:
        claims["pv"] = _pw_version(user)
    return jwt.encode(claims, s.secret_key, algorithm="HS256")


def _user_from_token(token: str | None, db: Session):
    from app.models import User

    if not token:
        return None
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from None
    user = db.get(User, int(payload["sub"]))
    if not user or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive")
    if payload.get("pv") and payload["pv"] != _pw_version(user):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Password changed. Please log in again.")
    return user


def optional_user(token: str | None = Depends(oauth2), db: Session = Depends(get_db)):
    return _user_from_token(token, db)


def current_user(token: str | None = Depends(oauth2), db: Session = Depends(get_db)):
    user = _user_from_token(token, db)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def _mfa_gate(user) -> None:
    """Staff must have 2FA when REQUIRE_STAFF_MFA=true. The UI sends them to the setup page on this error."""
    if get_settings().require_staff_mfa and user.role != "reporter" and not user.mfa_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "mfa_setup_required")


def require(*roles: str):
    """Allow the listed roles; admin and superadmin always pass."""

    def dep(user=Depends(current_user)):
        if user.role in roles or ROLE_RANK.get(user.role, 0) >= ROLE_RANK["admin"]:
            _mfa_gate(user)
            return user
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")

    return dep


def require_admin(user=Depends(current_user)):
    if ROLE_RANK.get(user.role, 0) < ROLE_RANK["admin"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    _mfa_gate(user)
    return user
