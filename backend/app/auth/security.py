from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import User, UserSession

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def sha256_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalise_email(email: str) -> str:
    return email.strip().lower()


def validate_email(email: str) -> str:
    normalised = normalise_email(email)
    if not EMAIL_RE.match(normalised):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    return normalised


def validate_password(password: str) -> None:
    if len(password) < 10:
        raise HTTPException(status_code=422, detail="Password must be at least 10 characters.")
    if password.lower() in {"password", "password123"}:
        raise HTTPException(status_code=422, detail="Choose a stronger password.")


def client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else "unknown"


def get_session_from_request(db: Session, request: Request) -> UserSession | None:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == sha256_token(token))
    )
    if not session or as_utc(session.expires_at) <= utcnow():
        return None
    return session


def get_current_user(db: Session, request: Request) -> User:
    session = get_session_from_request(db, request)
    if not session:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    user = db.get(User, session.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return user


def create_session(db: Session, user: User, remember_me: bool) -> tuple[str, str, datetime]:
    session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    lifetime = timedelta(days=30 if remember_me else 1)
    expires_at = utcnow() + lifetime
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=sha256_token(session_token),
            csrf_token_hash=sha256_token(csrf_token),
            expires_at=expires_at,
        )
    )
    db.commit()
    return session_token, csrf_token, expires_at
