"""Dataset service: chunked/resumable uploads, file ingestion, and project validation."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.dataset.sanitizer import sanitise_filename
from app.dataset.validator import detect_utm_epsg_from_points, inspect_image_bytes
from app.db.models import Project, UploadedFile, UploadSession, ValidationRun
from app.storage.base import StorageBackend


class DatasetError(ValueError):
    """Domain error mapped to clean 4xx HTTP responses with plain-English messages."""


def _make_unique_stored_name(db: Session, project_id: str, sanitised: str) -> str:
    existing = set(
        db.scalars(select(UploadedFile.stored_name).where(UploadedFile.project_id == project_id)).all()
    )
    if sanitised not in existing:
        return sanitised
    if "." in sanitised:
        stem, ext = sanitised.rsplit(".", 1)
        ext = f".{ext}"
    else:
        stem, ext = sanitised, ""
    counter = 1
    while f"{stem}_{counter}{ext}" in existing:
        counter += 1
    return f"{stem}_{counter}{ext}"


def init_chunked_upload(
    db: Session,
    storage: StorageBackend,
    project: Project,
    *,
    filename: str,
    total_size_bytes: int,
    chunk_size_bytes: int | None = None,
    expected_sha256: str | None = None,
) -> UploadSession:
    if total_size_bytes <= 0:
        raise DatasetError("File is empty (0 bytes).")
    if total_size_bytes > settings.max_file_bytes:
        limit_mb = round(settings.max_file_bytes / (1024 * 1024), 1)
        raise DatasetError(f"File exceeds maximum allowed size of {limit_mb} MB.")

    used = storage.directory_size_bytes(f"{project.id}/inputs/images")
    if used + total_size_bytes > settings.max_project_bytes:
        raise DatasetError("Adding this file would exceed the project storage limit.")

    effective_chunk = min(chunk_size_bytes or settings.max_chunk_bytes, settings.max_chunk_bytes)
    effective_chunk = max(1, effective_chunk)
    total_chunks = math.ceil(total_size_bytes / effective_chunk)

    storage.ensure_project_layout(project.id)
    session = UploadSession(
        project_id=project.id,
        original_filename=filename[:255],
        sanitised_filename=sanitise_filename(filename),
        total_size_bytes=total_size_bytes,
        total_chunks=total_chunks,
        chunk_size_bytes=effective_chunk,
        received_chunks=[],
        expected_sha256=expected_sha256.lower() if expected_sha256 else None,
        status="open",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def store_upload_chunk(
    db: Session,
    storage: StorageBackend,
    session: UploadSession,
    *,
    chunk_index: int,
    data: bytes,
) -> UploadSession:
    if session.status != "open":
        raise DatasetError("This upload session is no longer open.")
    if chunk_index < 0 or chunk_index >= session.total_chunks:
        raise DatasetError(f"Invalid chunk index {chunk_index}; expected 0 to {session.total_chunks - 1}.")
    if len(data) == 0 or len(data) > settings.max_chunk_bytes:
        raise DatasetError("Chunk size is empty or exceeds the maximum chunk limit.")

    key = f"{session.project_id}/inputs/chunks/{session.id}/{chunk_index:06d}.part"
    storage.write_bytes(key, data)

    received = sorted(set(session.received_chunks or []) | {chunk_index})
    session.received_chunks = received
    db.commit()
    db.refresh(session)
    return session


def complete_chunked_upload(
    db: Session,
    storage: StorageBackend,
    project: Project,
    session: UploadSession,
) -> UploadedFile:
    if session.status == "complete":
        raise DatasetError("This upload session was already completed.")
    expected = set(range(session.total_chunks))
    received = set(session.received_chunks or [])
    missing = sorted(expected - received)
    if missing:
        raise DatasetError(f"Upload is incomplete; missing chunk(s): {missing[:10]}.")

    parts: list[bytes] = []
    for idx in range(session.total_chunks):
        key = f"{session.project_id}/inputs/chunks/{session.id}/{idx:06d}.part"
        parts.append(storage.read_bytes(key))
    full_data = b"".join(parts)

    if len(full_data) != session.total_size_bytes:
        raise DatasetError(
            f"Assembled file size ({len(full_data)} bytes) does not match declared size "
            f"({session.total_size_bytes} bytes)."
        )

    if session.expected_sha256:
        actual_sha = hashlib.sha256(full_data).hexdigest()
        if actual_sha != session.expected_sha256:
            raise DatasetError("File checksum mismatch after upload. Please retry uploading this file.")

    uploaded = ingest_file_bytes(
        db,
        storage,
        project,
        original_name=session.original_filename,
        data=full_data,
    )
    session.status = "complete"
    db.commit()
    storage.delete_tree(f"{session.project_id}/inputs/chunks/{session.id}")
    return uploaded


def ingest_file_bytes(
    db: Session,
    storage: StorageBackend,
    project: Project,
    *,
    original_name: str,
    data: bytes,
) -> UploadedFile:
    """Inspect real content, detect duplicates, store file, and record metadata."""
    storage.ensure_project_layout(project.id)
    inspection = inspect_image_bytes(
        data,
        min_width_px=settings.min_image_width_px,
        min_height_px=settings.min_image_height_px,
    )

    existing_dup = db.scalar(
        select(UploadedFile).where(
            UploadedFile.project_id == project.id,
            UploadedFile.sha256 == inspection.sha256,
            UploadedFile.is_duplicate.is_(False),
        )
    )
    is_dup = existing_dup is not None
    error_msg = inspection.validation_error
    if is_dup and not error_msg:
        error_msg = f"Duplicate of '{existing_dup.original_name}' (identical file contents). Remove one copy."

    sanitised = sanitise_filename(original_name)
    stored_name = _make_unique_stored_name(db, project.id, sanitised)
    storage_key = f"{project.id}/inputs/images/{stored_name}"
    storage.write_bytes(storage_key, data)

    record = UploadedFile(
        project_id=project.id,
        original_name=original_name[:255],
        stored_name=stored_name,
        storage_key=storage_key,
        sha256=inspection.sha256,
        mime_detected=inspection.mime_detected,
        size_bytes=inspection.size_bytes,
        width_px=inspection.width_px,
        height_px=inspection.height_px,
        gps_lat=inspection.gps_lat,
        gps_lon=inspection.gps_lon,
        gps_alt=inspection.gps_alt,
        camera_make_model=inspection.camera_make_model,
        is_valid=inspection.is_valid and not is_dup,
        is_duplicate=is_dup,
        validation_error=error_msg,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def validate_project_dataset(
    db: Session,
    storage: StorageBackend,
    project: Project,
) -> ValidationRun:
    """Re-evaluate all files in a project, set CRS & scale_known, and save validation summary."""
    files = list(
        db.scalars(
            select(UploadedFile)
            .where(UploadedFile.project_id == project.id)
            .order_by(UploadedFile.uploaded_at, UploadedFile.id)
        ).all()
    )

    seen_hashes: dict[str, UploadedFile] = {}
    valid_images = 0
    corrupt_count = 0
    duplicate_count = 0
    gps_points: list[tuple[float, float]] = []
    issues: list[dict[str, Any]] = []

    for f in files:
        if f.sha256 in seen_hashes:
            f.is_duplicate = True
            f.is_valid = False
            f.validation_error = (
                f"Duplicate of '{seen_hashes[f.sha256].original_name}' (identical contents)."
            )
            duplicate_count += 1
            issues.append(
                {
                    "file_id": f.id,
                    "filename": f.original_name,
                    "severity": "warning",
                    "code": "duplicate",
                    "message": f.validation_error,
                }
            )
            continue

        seen_hashes[f.sha256] = f
        f.is_duplicate = False

        if not f.is_valid:
            corrupt_count += 1
            issues.append(
                {
                    "file_id": f.id,
                    "filename": f.original_name,
                    "severity": "error",
                    "code": "invalid_or_corrupt",
                    "message": f.validation_error or "File failed validation.",
                }
            )
            continue

        valid_images += 1
        if f.gps_lat is not None and f.gps_lon is not None:
            gps_points.append((f.gps_lat, f.gps_lon))
        else:
            issues.append(
                {
                    "file_id": f.id,
                    "filename": f.original_name,
                    "severity": "warning",
                    "code": "missing_gps",
                    "message": (
                        "No EXIF GPS coordinates found in this photo. "
                        "If most photos lack GPS, georeferenced maps and real-world measurements will be unavailable."
                    ),
                }
            )

    min_imgs = settings.min_images_for_reconstruction
    can_process = valid_images >= min_imgs
    if not can_process:
        issues.append(
            {
                "file_id": None,
                "filename": None,
                "severity": "error",
                "code": "too_few_images",
                "message": (
                    f"Only {valid_images} valid unique photo(s) found. "
                    f"At least {min_imgs} overlapping photos are required to start reconstruction."
                ),
            }
        )

    detected_epsg: str | None = None
    if project.requested_crs and project.requested_crs.lower() != "auto":
        detected_epsg = project.requested_crs
    elif gps_points:
        detected_epsg = detect_utm_epsg_from_points(gps_points)

    has_gps = len(gps_points) >= min_imgs
    if not has_gps and valid_images >= min_imgs:
        issues.append(
            {
                "file_id": None,
                "filename": None,
                "severity": "warning",
                "code": "scale_unknown",
                "message": (
                    "Too few photos contain GPS coordinates. Reconstruction may still produce an "
                    "unscaled 3D model, but georeferenced orthomosaic/DEM maps and real-world "
                    "measurements will be disabled."
                ),
            }
        )

    if valid_images > settings.max_recommended_images:
        issues.append(
            {
                "file_id": None,
                "filename": None,
                "severity": "warning",
                "code": "large_dataset",
                "message": (
                    f"{valid_images} images exceeds the recommended limit ({settings.max_recommended_images}) "
                    "for a 16 GB RAM host; processing may take a long time or run out of memory."
                ),
            }
        )

    project.resolved_crs = detected_epsg
    project.scale_known = has_gps
    if gps_points:
        lats = [p[0] for p in gps_points]
        lons = [p[1] for p in gps_points]
        project.footprint_geojson = {
            "type": "Polygon",
            "coordinates": [
                [
                    [min(lons), min(lats)],
                    [max(lons), min(lats)],
                    [max(lons), max(lats)],
                    [min(lons), max(lats)],
                    [min(lons), min(lats)],
                ]
            ],
        }
    else:
        project.footprint_geojson = None
    project.status = "validated" if can_process else "draft"

    run = ValidationRun(
        project_id=project.id,
        total_files=len(files),
        valid_images=valid_images,
        corrupt_count=corrupt_count,
        duplicate_count=duplicate_count,
        gps_present_count=len(gps_points),
        detected_epsg=detected_epsg,
        can_process=can_process,
        issues_summary=issues,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Persist latest validation JSON in project logs/ folder.
    storage.ensure_project_layout(project.id)
    storage.write_bytes(
        f"{project.id}/logs/validation.json",
        json.dumps(
            {
                "validation_run_id": run.id,
                "total_files": run.total_files,
                "valid_images": run.valid_images,
                "corrupt_count": run.corrupt_count,
                "duplicate_count": run.duplicate_count,
                "gps_present_count": run.gps_present_count,
                "detected_epsg": run.detected_epsg,
                "can_process": run.can_process,
                "issues": run.issues_summary,
            },
            indent=2,
        ).encode("utf-8"),
    )
    return run
