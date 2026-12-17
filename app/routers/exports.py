"""Preview and export endpoints (HTML, PDF, DOCX, JPEG)."""

import asyncio

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import Engine
from sqlmodel import Session

from app.db import Job, load_custom_template_config
from app.dependencies import get_db_engine
from app.errors import ApiError
from app.render.docx import render_prescription_docx
from app.render.html import render_prescription_html
from app.render.image import render_prescription_jpeg
from app.render.pdf import render_prescription_pdf
from app.schemas import CustomTemplateConfig, ExportFormat, JobStatus, Prescription, TemplateName

router = APIRouter(prefix="/api/jobs", tags=["exports"])


def _load_ready_prescription(
    engine: Engine,
    job_id: str,
    template_override: TemplateName | None,
    custom_template_id_override: str | None = None,
) -> tuple[Prescription, TemplateName, CustomTemplateConfig | None]:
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
        if template_override in ("plain", "classic", "modern", "custom"):
            tpl: TemplateName = template_override
        elif job.template in ("plain", "classic", "modern", "custom"):
            tpl = job.template  # type: ignore[assignment]
        else:
            tpl = "plain"
        eff_custom_id = (
            custom_template_id_override
            if custom_template_id_override is not None
            else job.custom_template_id
        )
    custom_cfg = (
        load_custom_template_config(engine, template_id=eff_custom_id)
        if tpl == "custom"
        else None
    )
    return Prescription.model_validate(job.edited_json), tpl, custom_cfg


@router.get("/{job_id}/preview", response_class=HTMLResponse)
async def preview_prescription(
    job_id: str,
    template: TemplateName | None = Query(default=None),
    custom_template_id: str | None = Query(default=None),
    engine: Engine = Depends(get_db_engine),
) -> HTMLResponse:
    """Render edited prescription HTML for the right-pane preview iframe."""
    rx, tpl, custom_cfg = _load_ready_prescription(
        engine,
        job_id,
        template,
        custom_template_id,
    )
    html = render_prescription_html(rx, template=tpl, for_preview=True, custom_config=custom_cfg)
    return HTMLResponse(content=html)


@router.get("/{job_id}/download")
async def download_prescription(
    job_id: str,
    format: ExportFormat = Query(default="pdf"),
    template: TemplateName | None = Query(default=None),
    custom_template_id: str | None = Query(default=None),
    engine: Engine = Depends(get_db_engine),
) -> Response:
    """Render and download the latest edited prescription as PDF, DOCX, or JPEG."""
    rx, tpl, custom_cfg = _load_ready_prescription(
        engine,
        job_id,
        template,
        custom_template_id,
    )
    short_id = job_id.split("-")[0]

    if format == "pdf":
        data = await asyncio.to_thread(render_prescription_pdf, rx, tpl, custom_cfg)
        media_type = "application/pdf"
        filename = f"rx-{short_id}-{tpl}.pdf"
    elif format == "docx":
        data = await asyncio.to_thread(render_prescription_docx, rx, tpl, custom_cfg)
        media_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        filename = f"rx-{short_id}-{tpl}.docx"
    else:
        data = await asyncio.to_thread(render_prescription_jpeg, rx, tpl, 150, 90, custom_cfg)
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
