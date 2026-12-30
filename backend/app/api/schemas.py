"""Pydantic request/response schemas for Phase 2 API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pyproj import CRS
from pydantic import BaseModel, ConfigDict, Field, field_validator

OutputType = Literal["orthomosaic", "dsm", "dtm", "pointcloud", "mesh"]


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    location_label: str = Field(default="", max_length=300)
    requested_crs: str = Field(default="auto", max_length=64)

    @field_validator("requested_crs")
    @classmethod
    def validate_requested_crs(cls, value: str) -> str:
        normalised = value.strip() or "auto"
        if normalised.lower() == "auto":
            return "auto"
        try:
            crs = CRS.from_user_input(normalised)
        except Exception as exc:
            raise ValueError("Coordinate system must be 'auto' or a valid EPSG/CRS identifier.") from exc
        if not crs.is_projected:
            raise ValueError("The coordinate system must be a projected CRS suitable for real-world measurements.")
        return normalised


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    location_label: str
    requested_crs: str
    resolved_crs: str | None
    scale_known: bool
    footprint_geojson: dict[str, Any] | None
    status: str
    created_at: datetime
    updated_at: datetime


class ProjectSummaryOut(ProjectOut):
    file_count: int = 0
    valid_file_count: int = 0
    latest_job_state: str | None = None


class UploadInitRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    total_size_bytes: int = Field(..., gt=0)
    chunk_size_bytes: int | None = Field(default=None, gt=0)
    expected_sha256: str | None = Field(default=None, min_length=64, max_length=64)


class UploadSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    original_filename: str
    sanitised_filename: str
    total_size_bytes: int
    total_chunks: int
    chunk_size_bytes: int
    received_chunks: list[int]
    status: str


class UploadedFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    original_name: str
    stored_name: str
    sha256: str
    mime_detected: str
    size_bytes: int
    width_px: int | None
    height_px: int | None
    gps_lat: float | None
    gps_lon: float | None
    gps_alt: float | None
    camera_make_model: str | None
    is_valid: bool
    is_duplicate: bool
    validation_error: str | None
    uploaded_at: datetime


class ValidationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    total_files: int
    valid_images: int
    corrupt_count: int
    duplicate_count: int
    gps_present_count: int
    detected_epsg: str | None
    can_process: bool
    issues_summary: list[dict[str, Any]]
    created_at: datetime


class JobCreateRequest(BaseModel):
    requested_outputs: list[OutputType] = Field(
        default_factory=lambda: ["orthomosaic", "dsm", "dtm", "pointcloud"]
    )
    engine_options: dict[str, Any] = Field(default_factory=dict)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    engine_name: str
    engine_task_id: str | None
    state: str
    cancel_requested: bool
    progress_pct: int
    requested_outputs: list[str]
    engine_options: dict[str, Any]
    started_at: datetime | None
    ended_at: datetime | None
    input_image_count: int
    registered_image_count: int | None
    peak_ram_mb: float | None
    disk_used_mb: float | None
    error_message: str | None
    attempt_number: int
    created_at: datetime


class JobLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: str
    level: str
    source: str
    message: str
    created_at: datetime


class OutputOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    job_id: str
    output_type: str
    format: str
    size_bytes: int | None
    crs: str | None
    metadata_json: dict[str, Any]
    available: bool
    unavailable_reason: str | None
    created_at: datetime


class SignUpRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    email: str = Field(..., min_length=3, max_length=255)
    organisation: str = Field(default="", max_length=200)
    password: str = Field(..., min_length=10, max_length=128)
    confirm_password: str


class SignInRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=20, max_length=256)
    password: str = Field(..., min_length=10, max_length=128)
    confirm_password: str


class AuthUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    organisation: str


class AuthOut(BaseModel):
    user: AuthUserOut
    csrf_token: str
