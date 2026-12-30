"""Application settings loaded from environment variables (no hardcoded secrets)."""

from __future__ import annotations

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_debug: bool = False
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    session_cookie_name: str = "p169_session"
    session_cookie_secure: bool = False
    csrf_cookie_name: str = "p169_csrf"
    password_reset_expiry_minutes: int = 30
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    smtp_timeout_seconds: int = 10
    frontend_base_url: str = "http://localhost:5173"

    # Database (PostgreSQL + PostGIS in Docker Compose; SQLite supported for unit tests)
    database_url: str = "postgresql+psycopg://p169:change_me_local_only@localhost:5432/p169_db"

    # Redis + RQ (set job_runner_mode="local_thread" for Option C hybrid without local Redis)
    job_runner_mode: str = "rq"
    redis_url: str = "redis://localhost:6379/0"
    rq_queue_name: str = "p169_jobs"

    # NodeODM (supports remote host for Option C hybrid setup)
    nodeodm_host: str = "localhost"
    nodeodm_port: int = 3000
    nodeodm_token: str = ""
    nodeodm_timeout_seconds: int = 60
    nodeodm_poll_interval_seconds: int = 5

    # Storage backend (one folder per project: inputs/, outputs/, logs/, report/)
    storage_backend: str = "local"
    storage_root: Path = Path("./data/projects")

    # Upload and dataset validation limits
    max_chunk_bytes: int = 10 * 1024 * 1024       # 10 MB per chunk
    max_file_bytes: int = 50 * 1024 * 1024        # 50 MB per image
    max_project_bytes: int = 5 * 1024 * 1024 * 1024  # 5 GB per project
    min_images_for_reconstruction: int = 3
    min_image_width_px: int = 640
    min_image_height_px: int = 480
    max_recommended_images: int = 250

    @field_validator("storage_root", mode="before")
    @classmethod
    def _coerce_path(cls, value: str | Path) -> Path:
        return Path(value)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
