"""Phase 2 API routes: health, projects, chunked uploads, validation, jobs, logs, downloads."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse
from redis import Redis
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import get_engine, get_job_enqueuer, get_storage, require_user
from app.api.schemas import (
    JobCreateRequest,
    JobLogOut,
    JobOut,
    OutputOut,
    ProjectCreate,
    ProjectOut,
    ProjectSummaryOut,
    UploadedFileOut,
    UploadInitRequest,
    UploadSessionOut,
    ValidationRunOut,
)
from app.config import settings
from app.dataset.service import (
    DatasetError,
    complete_chunked_upload,
    init_chunked_upload,
    store_upload_chunk,
    validate_project_dataset,
)
from app.db.models import Job, JobLog, Output, Project, UploadedFile, UploadSession, ValidationRun
from app.db.session import get_db
from app.reporting.project_report import build_project_report
from app.inspection.rasters import (
    InspectionUnavailableError,
    get_raster_info,
    render_raster_tile_png,
    sample_point_cloud,
)
from app.reconstruction.base import EngineError, ReconstructionEngine
from app.storage.base import StorageBackend
from app.db.models import User

router = APIRouter()


def _get_project_or_404(db: Session, project_id: str, user: User) -> Project:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.owner_id == user.id)
    )
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _get_owned_job_or_404(db: Session, job_id: str, user: User) -> Job:
    job = db.scalar(
        select(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Job.id == job_id, Project.owner_id == user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


def _get_owned_output_or_404(db: Session, output_id: str, user: User) -> Output:
    output = db.scalar(
        select(Output)
        .join(Project, Output.project_id == Project.id)
        .where(Output.id == output_id, Project.owner_id == user.id)
    )
    if not output:
        raise HTTPException(status_code=404, detail="Output not found.")
    return output


@router.get("/health")
def health_check(
    db: Session = Depends(get_db),
    engine: ReconstructionEngine = Depends(get_engine),
) -> dict:
    db_ok = False
    db_error = None
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_error = "Database health check failed."

    redis_ok = False
    redis_error = None
    runner_mode = settings.job_runner_mode.strip().lower()
    if runner_mode == "rq":
        try:
            Redis.from_url(settings.redis_url, socket_connect_timeout=2).ping()
            redis_ok = True
        except Exception:  # noqa: BLE001
            redis_error = "Redis health check failed."

    engine_health = engine.health_check()
    queue_ready = True if runner_mode == "local_thread" else redis_ok
    overall = "ok" if (db_ok and queue_ready and engine_health.get("reachable")) else "degraded"
    return {
        "status": overall,
        "job_runner_mode": runner_mode,
        "database": {"reachable": db_ok, "error": db_error},
        "redis": {"reachable": redis_ok, "required": runner_mode == "rq", "error": redis_error},
        "engine": engine_health,
    }


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> Project:
    project = Project(
        owner_id=user.id,
        name=payload.name.strip(),
        location_label=payload.location_label.strip(),
        requested_crs=payload.requested_crs.strip() or "auto",
        status="draft",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    storage.ensure_project_layout(project.id)
    return project


@router.get("/projects", response_model=list[ProjectSummaryOut])
def list_projects(
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> list[ProjectSummaryOut]:
    projects = list(
        db.scalars(
            select(Project)
            .where(Project.owner_id == user.id)
            .order_by(Project.created_at.desc())
        ).all()
    )
    out: list[ProjectSummaryOut] = []
    for p in projects:
        total_files = db.scalar(
            select(func.count(UploadedFile.id)).where(UploadedFile.project_id == p.id)
        ) or 0
        valid_files = db.scalar(
            select(func.count(UploadedFile.id)).where(
                UploadedFile.project_id == p.id,
                UploadedFile.is_valid.is_(True),
                UploadedFile.is_duplicate.is_(False),
            )
        ) or 0
        latest_job = db.scalar(
            select(Job).where(Job.project_id == p.id).order_by(Job.created_at.desc()).limit(1)
        )
        out.append(
            ProjectSummaryOut(
                **ProjectOut.model_validate(p).model_dump(),
                file_count=int(total_files),
                valid_file_count=int(valid_files),
                latest_job_state=latest_job.state if latest_job else None,
            )
        )
    return out


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> Project:
    return _get_project_or_404(db, project_id, user)


@router.get("/projects/{project_id}/report")
def download_project_report(
    project_id: str,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> Response:
    project = _get_project_or_404(db, project_id, user)
    files = list(
        db.scalars(
            select(UploadedFile)
            .where(UploadedFile.project_id == project_id)
            .order_by(UploadedFile.uploaded_at, UploadedFile.id)
        ).all()
    )
    validation = db.scalar(
        select(ValidationRun)
        .where(ValidationRun.project_id == project_id)
        .order_by(ValidationRun.created_at.desc())
        .limit(1)
    )
    jobs = list(
        db.scalars(
            select(Job).where(Job.project_id == project_id).order_by(Job.created_at)
        ).all()
    )
    outputs = list(
        db.scalars(
            select(Output).where(Output.project_id == project_id).order_by(Output.created_at)
        ).all()
    )
    stored_output_ids = {
        output.id
        for output in outputs
        if output.available and output.storage_key and storage.exists(output.storage_key)
    }
    report_bytes = build_project_report(
        project,
        files,
        validation,
        jobs,
        outputs,
        stored_output_ids,
    )
    return Response(
        content=report_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="project-report-{project.id}.pdf"'
        },
    )


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> None:
    project = _get_project_or_404(db, project_id, user)
    db.delete(project)
    db.commit()
    storage.delete_tree(project_id)


@router.post(
    "/projects/{project_id}/uploads/init",
    response_model=UploadSessionOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_init(
    project_id: str,
    payload: UploadInitRequest,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> UploadSession:
    project = _get_project_or_404(db, project_id, user)
    try:
        return init_chunked_upload(
            db,
            storage,
            project,
            filename=payload.filename,
            total_size_bytes=payload.total_size_bytes,
            chunk_size_bytes=payload.chunk_size_bytes,
            expected_sha256=payload.expected_sha256,
        )
    except DatasetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put(
    "/projects/{project_id}/uploads/{upload_id}/chunks/{chunk_index}",
    response_model=UploadSessionOut,
)
async def upload_chunk(
    project_id: str,
    upload_id: str,
    chunk_index: int,
    request: Request,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> UploadSession:
    _get_project_or_404(db, project_id, user)
    session = db.get(UploadSession, upload_id)
    if not session or session.project_id != project_id:
        raise HTTPException(status_code=404, detail="Upload session not found.")

    body = await request.body()
    try:
        return store_upload_chunk(db, storage, session, chunk_index=chunk_index, data=body)
    except DatasetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/uploads/{upload_id}/complete",
    response_model=UploadedFileOut,
)
def upload_complete(
    project_id: str,
    upload_id: str,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> UploadedFile:
    project = _get_project_or_404(db, project_id, user)
    session = db.get(UploadSession, upload_id)
    if not session or session.project_id != project_id:
        raise HTTPException(status_code=404, detail="Upload session not found.")
    try:
        return complete_chunked_upload(db, storage, project, session)
    except DatasetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/projects/{project_id}/files", response_model=list[UploadedFileOut])
def list_files(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> list[UploadedFile]:
    _get_project_or_404(db, project_id, user)
    return list(
        db.scalars(
            select(UploadedFile)
            .where(UploadedFile.project_id == project_id)
            .order_by(UploadedFile.uploaded_at, UploadedFile.id)
        ).all()
    )


@router.delete(
    "/projects/{project_id}/files/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_file(
    project_id: str,
    file_id: str,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> None:
    _get_project_or_404(db, project_id, user)
    record = db.get(UploadedFile, file_id)
    if not record or record.project_id != project_id:
        raise HTTPException(status_code=404, detail="File not found.")
    storage.delete(record.storage_key)
    db.delete(record)
    db.commit()


@router.post("/projects/{project_id}/validate", response_model=ValidationRunOut)
def run_validation(
    project_id: str,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> ValidationRun:
    project = _get_project_or_404(db, project_id, user)
    return validate_project_dataset(db, storage, project)


@router.get("/projects/{project_id}/validation", response_model=ValidationRunOut)
def get_latest_validation(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> ValidationRun:
    _get_project_or_404(db, project_id, user)
    latest = db.scalar(
        select(ValidationRun)
        .where(ValidationRun.project_id == project_id)
        .order_by(ValidationRun.created_at.desc())
        .limit(1)
    )
    if not latest:
        raise HTTPException(status_code=404, detail="No validation run exists for this project yet.")
    return latest


@router.post(
    "/projects/{project_id}/jobs",
    response_model=JobOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_job(
    project_id: str,
    payload: JobCreateRequest,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    enqueuer: Callable[[str], str] = Depends(get_job_enqueuer),
    user: User = Depends(require_user),
) -> Job:
    project = _get_project_or_404(db, project_id, user)
    validation = validate_project_dataset(db, storage, project)
    if not validation.can_process:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cannot start processing: only {validation.valid_images} valid image(s) available. "
                f"At least {settings.min_images_for_reconstruction} are required."
            ),
        )

    prior_count = db.scalar(
        select(func.count(Job.id)).where(Job.project_id == project.id)
    ) or 0

    job = Job(
        project_id=project.id,
        engine_name="nodeodm",
        state="queued",
        progress_pct=0,
        requested_outputs=list(dict.fromkeys(payload.requested_outputs)),
        engine_options=payload.engine_options,
        input_image_count=validation.valid_images,
        attempt_number=int(prior_count) + 1,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        job.rq_job_id = enqueuer(job.id)
        db.commit()
        db.refresh(job)
    except Exception as exc:  # noqa: BLE001
        job.state = "failed"
        job.error_message = f"Could not queue job in Redis: {exc}"
        db.commit()
        raise HTTPException(status_code=503, detail=job.error_message) from exc

    return job


@router.get("/projects/{project_id}/jobs", response_model=list[JobOut])
def list_project_jobs(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> list[Job]:
    _get_project_or_404(db, project_id, user)
    return list(
        db.scalars(
            select(Job).where(Job.project_id == project_id).order_by(Job.created_at.desc())
        ).all()
    )


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> Job:
    return _get_owned_job_or_404(db, job_id, user)


@router.get("/jobs/{job_id}/logs", response_model=list[JobLogOut])
def get_job_logs(
    job_id: str,
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> list[JobLog]:
    _get_owned_job_or_404(db, job_id, user)
    return list(
        db.scalars(
            select(JobLog)
            .where(JobLog.job_id == job_id, JobLog.id > after_id)
            .order_by(JobLog.id)
            .limit(limit)
        ).all()
    )


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: str,
    db: Session = Depends(get_db),
    engine: ReconstructionEngine = Depends(get_engine),
    user: User = Depends(require_user),
) -> Job:
    job = _get_owned_job_or_404(db, job_id, user)
    if job.state in ("complete", "failed", "cancelled"):
        raise HTTPException(status_code=409, detail=f"Job is already '{job.state}' and cannot be cancelled.")

    job.cancel_requested = True
    if job.state == "queued" and not job.engine_task_id:
        job.state = "cancelled"
    elif job.engine_task_id:
        try:
            engine.cancel_task(job.engine_task_id)
        except EngineError as exc:
            db.add(JobLog(job_id=job.id, level="warn", source="api", message=f"Engine cancel failed: {exc}"))
    db.commit()
    db.refresh(job)
    return job


@router.post("/jobs/{job_id}/retry", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def retry_job(
    job_id: str,
    db: Session = Depends(get_db),
    enqueuer: Callable[[str], str] = Depends(get_job_enqueuer),
    user: User = Depends(require_user),
) -> Job:
    previous = _get_owned_job_or_404(db, job_id, user)
    if previous.state not in ("failed", "cancelled"):
        raise HTTPException(status_code=409, detail="Only failed or cancelled jobs can be retried.")

    new_job = Job(
        project_id=previous.project_id,
        engine_name=previous.engine_name,
        state="queued",
        progress_pct=0,
        requested_outputs=list(previous.requested_outputs),
        engine_options=dict(previous.engine_options),
        input_image_count=previous.input_image_count,
        attempt_number=previous.attempt_number + 1,
    )
    db.add(new_job)
    db.commit()
    db.refresh(new_job)

    try:
        new_job.rq_job_id = enqueuer(new_job.id)
        db.commit()
        db.refresh(new_job)
    except Exception as exc:  # noqa: BLE001
        new_job.state = "failed"
        new_job.error_message = f"Could not queue retry in Redis: {exc}"
        db.commit()
        raise HTTPException(status_code=503, detail=new_job.error_message) from exc
    return new_job


@router.get("/projects/{project_id}/outputs", response_model=list[OutputOut])
def list_outputs(
    project_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> list[Output]:
    _get_project_or_404(db, project_id, user)
    return list(
        db.scalars(
            select(Output).where(Output.project_id == project_id).order_by(Output.created_at.desc())
        ).all()
    )


@router.get("/outputs/{output_id}/download")
def download_output(
    output_id: str,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> StreamingResponse:
    output = _get_owned_output_or_404(db, output_id, user)
    if not output.available or not output.storage_key:
        raise HTTPException(
            status_code=404,
            detail=output.unavailable_reason or "This output is not available for download.",
        )
    if not storage.exists(output.storage_key):
        raise HTTPException(status_code=404, detail="Output file is missing from storage.")

    filename = f"{output.output_type}.{output.format}"
    handle = storage.open_read(output.storage_key)

    def _iter_file():
        try:
            while chunk := handle.read(64 * 1024):
                yield chunk
        finally:
            handle.close()

    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(_iter_file(), media_type="application/octet-stream", headers=headers)


@router.get("/outputs/{output_id}/info")
def get_output_info(
    output_id: str,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> dict:
    output = _get_owned_output_or_404(db, output_id, user)
    if not output.available or not output.storage_key:
        raise HTTPException(
            status_code=404,
            detail=output.unavailable_reason or "This output is not available.",
        )
    if output.output_type not in ("orthomosaic", "dsm", "dtm"):
        return {
            "output_id": output.id,
            "output_type": output.output_type,
            "format": output.format,
            "crs": output.crs,
            "size_bytes": output.size_bytes,
            "legend_stops": [],
        }
    local_path = storage.resolve_local_path(output.storage_key)
    if not local_path.is_file():
        raise HTTPException(status_code=404, detail="Output file is missing from storage.")
    try:
        info = get_raster_info(local_path, output_type=output.output_type)
    except InspectionUnavailableError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    return {
        "output_id": output.id,
        "output_type": output.output_type,
        "format": output.format,
        "crs": output.crs,
        "size_bytes": output.size_bytes,
        **info,
    }


@router.get("/outputs/{output_id}/tiles/{z}/{x}/{y}.png")
def get_output_tile(
    output_id: str,
    z: int,
    x: int,
    y: int,
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> Response:
    if z < 0 or z > 24 or x < 0 or y < 0 or x >= 2**z or y >= 2**z:
        raise HTTPException(status_code=400, detail="Invalid tile coordinates.")
    output = _get_owned_output_or_404(db, output_id, user)
    if not output.available or not output.storage_key:
        raise HTTPException(status_code=404, detail=output.unavailable_reason or "Output unavailable.")
    if output.output_type not in ("orthomosaic", "dsm", "dtm"):
        raise HTTPException(status_code=400, detail="Tile streaming is only supported for raster layers.")
    local_path = storage.resolve_local_path(output.storage_key)
    if not local_path.is_file():
        raise HTTPException(status_code=404, detail="Output file is missing from storage.")
    try:
        png = render_raster_tile_png(local_path, output_type=output.output_type, z=z, x=x, y=y)
    except InspectionUnavailableError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    return Response(content=png, media_type="image/png")


@router.get("/outputs/{output_id}/points")
def get_output_points(
    output_id: str,
    max_points: int = Query(default=20000, ge=100, le=100000),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
    user: User = Depends(require_user),
) -> dict:
    output = _get_owned_output_or_404(db, output_id, user)
    if output.output_type != "pointcloud":
        raise HTTPException(status_code=400, detail="Output is not a point cloud.")
    if not output.available or not output.storage_key:
        raise HTTPException(status_code=404, detail=output.unavailable_reason or "Point cloud unavailable.")
    local_path = storage.resolve_local_path(output.storage_key)
    if not local_path.is_file():
        raise HTTPException(status_code=404, detail="Point cloud file is missing from storage.")
    try:
        return sample_point_cloud(local_path, max_points=max_points)
    except InspectionUnavailableError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
