"""Job management API endpoints."""

import logging
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import Engine
from sqlmodel import Session, select

from app.config import Settings
from app.db import Job, get_saved_custom_template, utcnow
from app.dependencies import (
    get_app_settings,
    get_db_engine,
    get_optional_extractor,
    get_storage_backend,
)
from app.errors import ApiError
from app.extractors.base import Extractor
from app.schemas import (
    JobCreatedResponse,
    JobDetail,
    JobPatchRequest,
    JobStatus,
    JobSummary,
    Prescription,
    TemplateName,
)
from app.services.pipeline import run_job_pipeline
from app.services.validation import UploadValidationError, validate_upload
from app.storage.base import Storage

logger = logging.getLogger("rx_digitizer.jobs")
router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _sanitize_display_name(filename: str | None) -> str:
    base = Path(filename or "prescription").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return (cleaned or "prescription")[:120]


def _normalize_template(value: str | None) -> TemplateName:
    if value == "classic":
        return "classic"
    if value == "modern":
        return "modern"
    if value == "custom":
        return "custom"
    return "plain"


def _job_to_detail(job: Job, settings: Settings) -> JobDetail:
    edited = Prescription.model_validate(job.edited_json) if job.edited_json is not None else None
    tpl: TemplateName = _normalize_template(job.template)
    return JobDetail(
        id=job.id,
        status=JobStatus(job.status),
        original_name=job.original_name,
        mime=job.mime,
        template=tpl,
        custom_template_id=job.custom_template_id,
        edited_json=edited,
        error=job.error,
        backend=job.backend,
        model=job.model,
        duration_ms=job.duration_ms,
        page_count=job.page_count,
        hosted_backend=settings.is_hosted_backend,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _get_job_or_404(engine: Engine, job_id: str) -> Job:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise ApiError(
                status_code=404,
                code="job_not_found",
                message="Job not found.",
                job_id=job_id,
            )
        return job


@router.post("", response_model=JobCreatedResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    settings: Settings = Depends(get_app_settings),
    engine: Engine = Depends(get_db_engine),
    storage: Storage = Depends(get_storage_backend),
    extractor: Extractor | None = Depends(get_optional_extractor),
) -> JobCreatedResponse:
    """Upload a prescription image or PDF and queue background digitization."""
    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    try:
        validated = validate_upload(raw_bytes, max_bytes=settings.max_upload_bytes)
    except UploadValidationError as exc:
        raise ApiError(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
        ) from exc

    job_id = str(uuid.uuid4())
    original_key = f"jobs/{job_id}/original{validated.extension}"
    await storage.put(original_key, validated.sanitized_bytes, content_type=validated.mime)

    display_name = _sanitize_display_name(file.filename)
    now = utcnow()
    job = Job(
        id=job_id,
        status=JobStatus.QUEUED.value,
        original_key=original_key,
        processed_key=None,
        page_count=validated.page_count,
        original_name=display_name,
        mime=validated.mime,
        template="plain",
        created_at=now,
        updated_at=now,
    )
    with Session(engine) as session:
        session.add(job)
        session.commit()

    logger.info(
        "job_id=%s status=queued mime=%s pages=%d",
        job_id,
        validated.mime,
        validated.page_count,
    )
    background_tasks.add_task(run_job_pipeline, job_id, settings, engine, storage, extractor)
    return JobCreatedResponse(job_id=job_id)


@router.get("", response_model=list[JobSummary])
async def list_jobs(
    limit: int = Query(default=50, ge=1, le=200),
    engine: Engine = Depends(get_db_engine),
) -> list[JobSummary]:
    """List recent jobs ordered newest-first."""
    with Session(engine) as session:
        stmt = select(Job).order_by(Job.created_at.desc()).limit(limit)  # type: ignore[attr-defined]
        jobs = session.exec(stmt).all()
    return [
        JobSummary(
            id=job.id,
            status=JobStatus(job.status),
            original_name=job.original_name,
            template=_normalize_template(job.template),
            custom_template_id=job.custom_template_id,
            created_at=job.created_at,
            updated_at=job.updated_at,
            page_count=job.page_count,
            error=job.error,
        )
        for job in jobs
    ]


@router.get("/{job_id}", response_model=JobDetail)
async def get_job(
    job_id: str,
    settings: Settings = Depends(get_app_settings),
    engine: Engine = Depends(get_db_engine),
) -> JobDetail:
    """Retrieve job status and edited prescription JSON when ready."""
    job = _get_job_or_404(engine, job_id)
    return _job_to_detail(job, settings)


@router.patch("/{job_id}", response_model=JobDetail)
async def patch_job(
    job_id: str,
    payload: JobPatchRequest,
    settings: Settings = Depends(get_app_settings),
    engine: Engine = Depends(get_db_engine),
) -> JobDetail:
    """Persist user edits to the prescription data and/or selected template."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise ApiError(
                status_code=404,
                code="job_not_found",
                message="Job not found.",
                job_id=job_id,
            )

        if payload.edited_json is not None:
            if job.status != JobStatus.READY.value:
                raise ApiError(
                    status_code=409,
                    code="job_not_ready",
                    message="Job cannot be edited before extraction completes.",
                    job_id=job_id,
                )
            job.edited_json = payload.edited_json.model_dump()

        if payload.template is not None:
            job.template = payload.template
            if (
                payload.template != "custom"
                and "custom_template_id" not in payload.model_fields_set
            ):
                job.custom_template_id = None

        if "custom_template_id" in payload.model_fields_set:
            if payload.custom_template_id is not None and (
                get_saved_custom_template(engine, payload.custom_template_id) is None
            ):
                raise ApiError(
                    status_code=404,
                    code="template_not_found",
                    message="Saved custom template not found.",
                    job_id=job_id,
                )
            job.custom_template_id = payload.custom_template_id

        job.updated_at = utcnow()
        session.add(job)
        session.commit()
        session.refresh(job)
        logger.info("job_id=%s action=patched template=%s", job_id, job.template)
        return _job_to_detail(job, settings)


@router.post(
    "/{job_id}/retry",
    response_model=JobCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_app_settings),
    engine: Engine = Depends(get_db_engine),
    storage: Storage = Depends(get_storage_backend),
    extractor: Extractor | None = Depends(get_optional_extractor),
) -> JobCreatedResponse:
    """Re-queue an existing failed or completed job for extraction."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise ApiError(
                status_code=404,
                code="job_not_found",
                message="Job not found.",
                job_id=job_id,
            )
        if job.status in {
            JobStatus.QUEUED.value,
            JobStatus.PREPROCESSING.value,
            JobStatus.EXTRACTING.value,
        }:
            raise ApiError(
                status_code=409,
                code="job_in_progress",
                message="Job is already processing.",
                job_id=job_id,
            )
        job.status = JobStatus.QUEUED.value
        job.error = None
        job.updated_at = utcnow()
        session.add(job)
        session.commit()

    background_tasks.add_task(run_job_pipeline, job_id, settings, engine, storage, extractor)
    return JobCreatedResponse(job_id=job_id)


@router.delete("/{job_id}")
async def delete_job(
    job_id: str,
    engine: Engine = Depends(get_db_engine),
    storage: Storage = Depends(get_storage_backend),
) -> dict[str, object]:
    """Delete a job record and all associated stored files."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise ApiError(
                status_code=404,
                code="job_not_found",
                message="Job not found.",
                job_id=job_id,
            )
        session.delete(job)
        session.commit()

    await storage.delete_prefix(f"jobs/{job_id}/")
    logger.info("job_id=%s action=deleted", job_id)
    return {"deleted": True, "job_id": job_id}


@router.get("/{job_id}/original")
async def get_original_file(
    job_id: str,
    page: int | None = Query(default=None, ge=0, le=2),
    engine: Engine = Depends(get_db_engine),
    storage: Storage = Depends(get_storage_backend),
) -> Response:
    """Return the uploaded original file, or a rasterized page image when page is specified."""
    job = _get_job_or_404(engine, job_id)

    if page is not None:
        page_key = f"jobs/{job_id}/page_{page}.jpg"
        try:
            data = await storage.get(page_key)
            return Response(
                content=data,
                media_type="image/jpeg",
                headers={"X-Content-Type-Options": "nosniff"},
            )
        except FileNotFoundError as exc:
            raise ApiError(
                status_code=404,
                code="page_not_found",
                message="Requested page image is not available yet.",
                job_id=job_id,
            ) from exc

    try:
        data = await storage.get(job.original_key)
    except FileNotFoundError as exc:
        raise ApiError(
            status_code=404,
            code="original_not_found",
            message="Original file could not be located in storage.",
            job_id=job_id,
        ) from exc

    return Response(
        content=data,
        media_type=job.mime,
        headers={"X-Content-Type-Options": "nosniff"},
    )
