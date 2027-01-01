"""Authentication, password reset, and project isolation tests."""

from __future__ import annotations

import re
import smtplib
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import parse_qs, urlparse
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import as_utc, sha256_token, utcnow
from app.config import settings
from app.db.models import PasswordResetToken, Project, User


def _signup(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Second User",
            "email": email,
            "organisation": "Test Org",
            "password": "SecurePass123!",
            "confirm_password": "SecurePass123!",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_signup_signin_and_wrong_password(client: TestClient) -> None:
    current = client.get("/api/v1/auth/me")
    assert current.status_code == 200
    assert current.json()["user"]["email"] == "test@example.com"

    signed_out = client.post("/api/v1/auth/signout")
    assert signed_out.status_code == 200
    assert signed_out.json()["signed_out"] is True
    assert client.get("/api/v1/auth/me").status_code == 401

    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]
    client.headers.update({"X-CSRF-Token": csrf})

    wrong = client.post(
        "/api/v1/auth/signin",
        json={
            "email": "test@example.com",
            "password": "DefinitelyWrong123!",
            "remember_me": False,
        },
    )
    assert wrong.status_code == 401

    correct = client.post(
        "/api/v1/auth/signin",
        json={
            "email": "test@example.com",
            "password": "Password123!",
            "remember_me": True,
        },
    )
    assert correct.status_code == 200
    assert correct.json()["user"]["email"] == "test@example.com"


def test_expired_reset_link(client: TestClient, db_session: Session) -> None:
    user = db_session.scalar(select(User).where(User.email == "test@example.com"))
    assert user is not None
    raw_token = "expired-reset-token-" + ("x" * 30)
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=sha256_token(raw_token),
            expires_at=utcnow() - timedelta(minutes=1),
        )
    )
    db_session.commit()

    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": raw_token,
            "password": "NewSecurePass123!",
            "confirm_password": "NewSecurePass123!",
        },
    )
    assert response.status_code == 400
    assert "expired" in response.json()["detail"].lower() or "invalid" in response.json()["detail"].lower()


def test_reused_reset_link(client: TestClient, db_session: Session) -> None:
    user = db_session.scalar(select(User).where(User.email == "test@example.com"))
    assert user is not None
    raw_token = "single-use-reset-token-" + ("y" * 30)
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=sha256_token(raw_token),
            expires_at=utcnow() + timedelta(minutes=30),
        )
    )
    db_session.commit()

    first = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": raw_token,
            "password": "NewSecurePass123!",
            "confirm_password": "NewSecurePass123!",
        },
    )
    assert first.status_code == 200

    reused = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": raw_token,
            "password": "AnotherSecure123!",
            "confirm_password": "AnotherSecure123!",
        },
    )
    assert reused.status_code == 400
    assert "invalid" in reused.json()["detail"].lower()


def test_another_user_cannot_access_project(client: TestClient) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "Private Survey", "location_label": "Taxila"},
    )
    assert project.status_code == 201
    project_id = project.json()["id"]
    assert client.get(f"/api/v1/projects/{project_id}").status_code == 200

    _signup(client, "second@example.com")
    assert client.get(f"/api/v1/projects/{project_id}").status_code == 404
    assert client.get("/api/v1/projects").json() == []


def test_forgot_password_response_is_email_enumeration_safe(
    client: TestClient,
    monkeypatch,
) -> None:
    from app.api import auth_routes

    auth_routes.reset_limiter._events.clear()
    monkeypatch.setattr(auth_routes, "_send_password_reset_email", lambda *args: None)
    registered = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "test@example.com"},
    )
    unknown = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "unknown@example.com"},
    )
    assert registered.status_code == 200
    assert unknown.status_code == 200
    assert registered.json()["message"] == unknown.json()["message"]


def test_forgot_password_sends_hashed_single_use_link_via_starttls(
    client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    from app.api import auth_routes

    reset_limiter = auth_routes.reset_limiter
    reset_limiter._events.clear()
    sent_messages: list[EmailMessage] = []
    connection_options: list[tuple[str, int, float]] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            connection_options.append((host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def starttls(self) -> None:
            pass

        def login(self, username: str, password: str) -> None:
            assert username == "owner@gmail.com"
            assert password == "unit-test-app-password"

        def send_message(self, message: EmailMessage) -> None:
            sent_messages.append(message)

    monkeypatch.setattr(auth_routes.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", "owner@gmail.com")
    monkeypatch.setattr(settings, "smtp_password", "unit-test-app-password")
    monkeypatch.setattr(settings, "smtp_from", "owner@gmail.com")
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    monkeypatch.setattr(settings, "smtp_timeout_seconds", 10)
    monkeypatch.setattr(settings, "frontend_base_url", "https://mapping.example.test/")

    response = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "test@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "If this email is registered, a password reset link has been sent."
    assert connection_options == [("smtp.gmail.com", 587, 10)]
    assert len(sent_messages) == 1
    email = sent_messages[0]
    assert email["Subject"] == "Reset your P169 password"
    assert email["From"] == "owner@gmail.com"
    assert email["To"] == "test@example.com"
    assert "expires in 30 minutes" in email.get_content()

    link = re.search(r"https://mapping\.example\.test/reset-password\?token=[A-Za-z0-9_-]+", email.get_content())
    assert link is not None
    raw_token = parse_qs(urlparse(link.group()).query)["token"][0]
    user = db_session.scalar(select(User).where(User.email == "test@example.com"))
    assert user is not None
    stored_token = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
    )
    assert stored_token is not None
    assert stored_token.token_hash == sha256_token(raw_token)
    expiry_remaining = as_utc(stored_token.expires_at) - utcnow()
    assert timedelta(minutes=29) < expiry_remaining <= timedelta(minutes=30)


def test_unknown_email_schedules_no_smtp_but_returns_confirmation(
    client: TestClient,
    monkeypatch,
) -> None:
    from app.api import auth_routes

    auth_routes.reset_limiter._events.clear()
    smtp_calls: list[bool] = []
    monkeypatch.setattr(auth_routes.smtplib, "SMTP", lambda *args, **kwargs: smtp_calls.append(True))

    response = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "unknown@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "If this email is registered, a password reset link has been sent."
    assert smtp_calls == []


def test_smtp_failure_is_logged_without_password_or_reset_token(
    client: TestClient,
    monkeypatch,
    caplog,
) -> None:
    from app.api import auth_routes

    auth_routes.reset_limiter._events.clear()
    app_password = "unit-test-app-password"
    reset_tokens: list[str] = []

    class FailingSMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def starttls(self) -> None:
            pass

        def login(self, username: str, password: str) -> None:
            assert password == app_password

        def send_message(self, message: EmailMessage) -> None:
            link = re.search(r"token=([A-Za-z0-9_-]+)", message.get_content())
            assert link is not None
            token = link.group(1)
            reset_tokens.append(token)
            raise smtplib.SMTPAuthenticationError(
                535,
                f"Rejected {app_password} and {token}".encode(),
            )

    monkeypatch.setattr(auth_routes.smtplib, "SMTP", FailingSMTP)
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_user", "owner@gmail.com")
    monkeypatch.setattr(settings, "smtp_password", app_password)
    monkeypatch.setattr(settings, "smtp_from", "owner@gmail.com")
    monkeypatch.setattr(settings, "smtp_use_tls", True)

    response = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "test@example.com"},
    )

    assert response.status_code == 200
    assert response.json()["message"] == "If this email is registered, a password reset link has been sent."
    assert "Password reset email delivery failed (SMTPAuthenticationError)" in caplog.text
    assert app_password not in caplog.text
    assert reset_tokens
    assert reset_tokens[0] not in caplog.text


def test_settings_loads_repository_root_env_file() -> None:
    expected_env_file = Path(__file__).resolve().parents[2] / ".env"
    assert settings.model_config["env_file"] == expected_env_file
