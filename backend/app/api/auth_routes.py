from __future__ import annotations

import logging
import secrets
import smtplib
from datetime import timedelta
from email.message import EmailMessage

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import (
    AuthOut,
    AuthUserOut,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    SignInRequest,
    SignUpRequest,
)
from app.auth.rate_limit import reset_limiter, signin_limiter
from app.auth.security import (
    create_session,
    get_current_user,
    get_session_from_request,
    hash_password,
    normalise_email,
    sha256_token,
    utcnow,
    as_utc,
    validate_email,
    validate_password,
    verify_password,
)
from app.config import settings
from app.db.models import PasswordResetToken, User, UserSession
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)


def _send_password_reset_email(
    recipient: str | None,
    reset_link: str | None,
    raw_token: str | None,
) -> None:
    if not recipient or not reset_link or not raw_token:
        return

    if not all((settings.smtp_host, settings.smtp_user, settings.smtp_password, settings.smtp_from)):
        logger.error("Password reset email was not sent because SMTP configuration is incomplete.")
        return
    if not settings.smtp_use_tls:
        logger.error("Password reset email was not sent because STARTTLS is required.")
        return

    message = EmailMessage()
    message["Subject"] = "Reset your P169 password"
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message.set_content(
        "We received a request to reset your P169 password.\n\n"
        f"Reset your password: {reset_link}\n\n"
        f"This link expires in {settings.password_reset_expiry_minutes} minutes and can be used once. "
        "If you did not request this, you can ignore this email."
    )

    try:
        with smtplib.SMTP(
            settings.smtp_host,
            settings.smtp_port,
            timeout=settings.smtp_timeout_seconds,
        ) as smtp:
            smtp.starttls()
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, ValueError, smtplib.SMTPException) as exc:
        reason = str(exc)
        for secret in (settings.smtp_password, settings.smtp_user, raw_token, reset_link):
            if secret:
                reason = reason.replace(secret, "[redacted]")
        logger.error(
            "Password reset email delivery failed (%s): %s",
            type(exc).__name__,
            reason[:300],
        )


@router.get("/csrf")
def get_csrf(request: Request, response: Response) -> dict[str, str]:
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(
        settings.csrf_cookie_name,
        csrf_token,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=60 * 60,
    )
    return {"csrf_token": csrf_token}


@router.post("/signup", response_model=AuthOut, status_code=status.HTTP_201_CREATED)
def signup(payload: SignUpRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    validate_password(payload.password)
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=422, detail="Password confirmation does not match.")
    email = validate_email(payload.email)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        organisation=payload.organisation.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    session_token, csrf_token, expires_at = create_session(db, user, remember_me=False)
    response.set_cookie(
        settings.session_cookie_name,
        session_token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=int((expires_at - utcnow()).total_seconds()),
    )
    return {"user": AuthUserOut.model_validate(user), "csrf_token": csrf_token}


@router.post("/signin", response_model=AuthOut)
def signin(payload: SignInRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    signin_limiter.check(request, "signin", 5, 15 * 60)
    email = validate_email(payload.email)
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")

    session_token, csrf_token, expires_at = create_session(db, user, payload.remember_me)
    response.set_cookie(
        settings.session_cookie_name,
        session_token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=int((expires_at - utcnow()).total_seconds()),
    )
    return {"user": AuthUserOut.model_validate(user), "csrf_token": csrf_token}


@router.get("/me", response_model=AuthOut)
def auth_me(request: Request, db: Session = Depends(get_db)) -> dict:
    user = get_current_user(db, request)
    session = get_session_from_request(db, request)
    if not session:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    csrf_token = request.cookies.get(settings.csrf_cookie_name)
    if not csrf_token:
        csrf_token = secrets.token_urlsafe(32)
    return {"user": AuthUserOut.model_validate(user), "csrf_token": csrf_token}


@router.post("/signout")
def signout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, bool]:
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        session = db.scalar(select(UserSession).where(UserSession.token_hash == sha256_token(token)))
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(settings.session_cookie_name, httponly=True, samesite="lax")
    response.delete_cookie(settings.csrf_cookie_name, samesite="lax")
    return {"signed_out": True}


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    reset_limiter.check(request, "forgot-password", 3, 60 * 60)
    email = normalise_email(payload.email)
    user = db.scalar(select(User).where(User.email == email))
    reset_link: str | None = None
    raw_token: str | None = None
    if user:
        raw_token = secrets.token_urlsafe(32)
        expires_at = utcnow() + timedelta(minutes=settings.password_reset_expiry_minutes)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=sha256_token(raw_token),
                expires_at=expires_at,
            )
        )
        db.commit()

        frontend_base = settings.frontend_base_url.rstrip("/")
        reset_link = f"{frontend_base}/reset-password?token={raw_token}"

    background_tasks.add_task(
        _send_password_reset_email,
        user.email if user else None,
        reset_link,
        raw_token,
    )

    return {"message": "If this email is registered, a password reset link has been sent."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    reset_limiter.check(request, "reset-password", 10, 60 * 60)
    validate_password(payload.password)
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=422, detail="Password confirmation does not match.")

    token_hash = sha256_token(payload.token)
    reset = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
    if not reset or reset.used_at is not None or as_utc(reset.expires_at) <= utcnow():
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")

    user = db.get(User, reset.user_id)
    if not user:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")

    user.password_hash = hash_password(payload.password)
    reset.used_at = utcnow()
    db.query(UserSession).filter(UserSession.user_id == user.id).delete(synchronize_session=False)
    db.commit()
    return {"message": "Password updated. Please sign in with your new password."}
