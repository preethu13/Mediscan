"""Preview and export endpoints (HTML, PDF, DOCX, JPEG)."""

import asyncio

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import Engine
from sqlmodel import Session

from app.db import Job
from app.dependencies import get_db_engine
from app.errors import ApiError
from app.render.docx import render_prescription_docx
from app.render.html import render_prescription_html
from app.render.image import render_prescription_jpeg
from app.render.pdf import render_prescription_pdf
from app.schemas import ExportFormat, JobStatus, Prescription, TemplateName

router = APIRouter(prefix="/api/jobs", tags=["exports"])


def _load_ready_prescription(
    engine: Engine,
    job_id: str,
    template_override: TemplateName | None,
) -> tuple[Prescription, TemplateName]:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            raise ApiError(
                status_code=404,
                code="job_not_found",
                message="Job not found.",
                job_id=job_id,
            )
        if job.status != JobStatus.READY.value or job.edited_json is None:
            raise ApiError(
                status_code=409,
                code="job_not_ready",
                message="Prescription is not ready for preview or export yet.",
                job_id=job_id,
            )
        tpl: TemplateName = (
            template_override
            if template_override in ("plain", "classic", "modern")
            else (
                "classic"
                if job.template == "classic"
                else ("modern" if job.template == "modern" else "plain")
            )
        )
        return Prescription.model_validate(job.edited_json), tpl


@router.get("/{job_id}/preview", response_class=HTMLResponse)
async def preview_prescription(
    job_id: str,
    template: TemplateName | None = Query(default=None),
    engine: Engine = Depends(get_db_engine),
) -> HTMLResponse:
    """Render edited prescription HTML for the right-pane preview iframe."""
    rx, tpl = _load_ready_prescription(engine, job_id, template)
    html = render_prescription_html(rx, template=tpl, for_preview=True)
    return HTMLResponse(content=html)


@router.get("/{job_id}/download")
async def download_prescription(
    job_id: str,
    format: ExportFormat = Query(default="pdf"),
    template: TemplateName | None = Query(default=None),
    engine: Engine = Depends(get_db_engine),
) -> Response:
    """Render and download the latest edited prescription as PDF, DOCX, or JPEG."""
    rx, tpl = _load_ready_prescription(engine, job_id, template)
    short_id = job_id.split("-")[0]

    if format == "pdf":
        data = await asyncio.to_thread(render_prescription_pdf, rx, tpl)
        media_type = "application/pdf"
        filename = f"rx-{short_id}-{tpl}.pdf"
    elif format == "docx":
        data = await asyncio.to_thread(render_prescription_docx, rx, tpl)
        media_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        filename = f"rx-{short_id}-{tpl}.docx"
    else:
        data = await asyncio.to_thread(render_prescription_jpeg, rx, tpl)
        media_type = "image/jpeg"
        filename = f"rx-{short_id}-{tpl}.jpg"

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
