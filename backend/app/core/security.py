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


def create_token(user_id: int, role: str) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.access_token_minutes)
    return jwt.encode({"sub": str(user_id), "role": role, "exp": exp}, s.secret_key, algorithm="HS256")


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
    return user


def optional_user(token: str | None = Depends(oauth2), db: Session = Depends(get_db)):
    return _user_from_token(token, db)


def current_user(token: str | None = Depends(oauth2), db: Session = Depends(get_db)):
    user = _user_from_token(token, db)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require(*roles: str):
    """Allow the listed roles; admin and superadmin always pass."""

    def dep(user=Depends(current_user)):
        if user.role in roles or ROLE_RANK.get(user.role, 0) >= ROLE_RANK["admin"]:
            return user
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")

    return dep


def require_admin(user=Depends(current_user)):
    if ROLE_RANK.get(user.role, 0) < ROLE_RANK["admin"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin only")
    return user
