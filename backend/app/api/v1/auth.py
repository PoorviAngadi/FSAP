from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import RegisterIn, UserCreateIn
from app.core.security import ROLE_RANK, create_token, current_user, hash_password, require_admin, verify_password
from app.db import get_db
from app.models import User
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _user(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active}


@router.post("/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    u = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), role="reporter")
    db.add(u)
    db.commit()
    return _user(u)


@router.post("/login")
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == form.username.lower()))
    ok = bool(u and u.active and verify_password(form.password, u.password_hash))
    audit(db, u if ok else None, "login_success" if ok else "login_failed", "user", form.username.lower(),
          ip=request.client.host if request.client else None)
    db.commit()
    if not ok:
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_token(u.id, u.role), "token_type": "bearer", "user": _user(u)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _user(user)


@router.post("/users", status_code=201)
def create_user(body: UserCreateIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if ROLE_RANK[body.role] > ROLE_RANK[admin.role]:
        raise HTTPException(403, "Cannot create a user with a higher role than your own")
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
