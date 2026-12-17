"""API endpoints for managing the custom doctor prescription template."""

import base64
from io import BytesIO
from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from PIL import Image, ImageOps
from sqlalchemy import Engine

from app.config import Settings
from app.db import (
    create_saved_custom_template,
    delete_saved_custom_template,
    get_saved_custom_template,
    list_saved_custom_templates,
    load_custom_template_config,
    reset_custom_template_config,
    save_custom_template_config,
    update_saved_custom_template,
)
from app.dependencies import get_app_settings, get_db_engine
from app.errors import ApiError
from app.schemas import CustomTemplateConfig, SavedCustomTemplate
from app.services.validation import UploadValidationError, validate_upload

router = APIRouter(prefix="/api/templates", tags=["templates"])


def _reencode_template_asset(image_bytes: bytes, mime: str, max_edge: int) -> str:
    """Resize and re-encode a logo or letterhead banner into a safe base64 data URI."""
    with Image.open(BytesIO(image_bytes)) as img:
        img.load()
        oriented = ImageOps.exif_transpose(img)
        if max(oriented.size) > max_edge:
            oriented.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)

        buf = BytesIO()
        if mime == "image/png" or oriented.mode in ("RGBA", "LA", "PA"):
            oriented.save(buf, format="PNG", optimize=True)
            out_mime = "image/png"
        elif mime == "image/webp":
            oriented.save(buf, format="WEBP", quality=90)
            out_mime = "image/webp"
        else:
            oriented.convert("RGB").save(buf, format="JPEG", quality=90)
            out_mime = "image/jpeg"

    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:{out_mime};base64,{encoded}"


@router.get("/custom", response_model=CustomTemplateConfig)
async def get_custom_template(
    engine: Engine = Depends(get_db_engine),
) -> CustomTemplateConfig:
    """Return the saved custom doctor template configuration (or defaults)."""
    return load_custom_template_config(engine)


@router.put("/custom", response_model=CustomTemplateConfig)
async def update_custom_template(
    payload: CustomTemplateConfig,
    engine: Engine = Depends(get_db_engine),
) -> CustomTemplateConfig:
    """Validate and save the custom doctor template configuration."""
    return save_custom_template_config(engine, payload)


@router.delete("/custom", response_model=CustomTemplateConfig)
async def delete_custom_template(
    engine: Engine = Depends(get_db_engine),
) -> CustomTemplateConfig:
    """Reset the custom template configuration back to defaults."""
    return reset_custom_template_config(engine)


@router.post("/custom/upload-image")
async def upload_custom_template_image(
    kind: Literal["logo", "banner"] = Query(default="logo"),
    file: UploadFile = File(...),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, str]:
    """Validate, strip metadata, resize, and encode an uploaded logo or letterhead image."""
    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    try:
        validated = validate_upload(raw_bytes, max_bytes=settings.max_upload_bytes)
    except UploadValidationError as exc:
        raise ApiError(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
        ) from exc

    if validated.mime == "application/pdf":
        raise ApiError(
            status_code=415,
            code="unsupported_asset_type",
            message="Please upload a PNG, JPEG, or WEBP image for a logo or letterhead.",
        )

    max_edge = 360 if kind == "logo" else 1200
    data_url = _reencode_template_asset(raw_bytes, validated.mime, max_edge=max_edge)
    return {"data_url": data_url}


@router.get("/custom/saved", response_model=list[SavedCustomTemplate])
async def list_saved_templates(
    engine: Engine = Depends(get_db_engine),
) -> list[SavedCustomTemplate]:
    """Return all named custom doctor templates in the saved library."""
    return list_saved_custom_templates(engine)


@router.post(
    "/custom/saved",
    response_model=SavedCustomTemplate,
    status_code=status.HTTP_201_CREATED,
)
async def create_saved_template(
    payload: CustomTemplateConfig,
    engine: Engine = Depends(get_db_engine),
) -> SavedCustomTemplate:
    """Save a new named custom template to the reusable library."""
    return create_saved_custom_template(engine, payload)


@router.get("/custom/saved/{template_id}", response_model=SavedCustomTemplate)
async def get_saved_template(
    template_id: str,
    engine: Engine = Depends(get_db_engine),
) -> SavedCustomTemplate:
    """Fetch a saved custom template by ID."""
    found = get_saved_custom_template(engine, template_id)
    if found is None:
        raise ApiError(
            status_code=404,
            code="template_not_found",
            message="Saved template not found.",
        )
    return found


@router.put("/custom/saved/{template_id}", response_model=SavedCustomTemplate)
async def update_saved_template(
    template_id: str,
    payload: CustomTemplateConfig,
    engine: Engine = Depends(get_db_engine),
) -> SavedCustomTemplate:
    """Update an existing saved custom template."""
    updated = update_saved_custom_template(engine, template_id, payload)
    if updated is None:
        raise ApiError(
            status_code=404,
            code="template_not_found",
            message="Saved template not found.",
        )
    return updated


@router.delete("/custom/saved/{template_id}")
async def delete_saved_template(
    template_id: str,
    engine: Engine = Depends(get_db_engine),
) -> dict[str, object]:
    """Delete a saved custom template by ID."""
    deleted = delete_saved_custom_template(engine, template_id)
    if not deleted:
        raise ApiError(
            status_code=404,
            code="template_not_found",
            message="Saved template not found.",
        )
    return {"deleted": True, "id": template_id}
