"""Health check endpoint."""

from fastapi import APIRouter, Depends

from app.config import Settings
from app.dependencies import get_app_settings
from app.extractors.base import check_extractor_health
from app.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=HealthResponse)
async def healthz(settings: Settings = Depends(get_app_settings)) -> HealthResponse:
    """Return service liveness and configured extractor reachability."""
    reachable = await check_extractor_health(settings)
    model_name = _active_model_name(settings)
    return HealthResponse(
        status="ok" if reachable else "degraded",
        backend=settings.backend,
        model=model_name,
        extractor_reachable=reachable,
        storage_backend=settings.storage_backend,
        hosted_backend=settings.is_hosted_backend,
        max_upload_mb=settings.max_upload_mb,
    )


def _active_model_name(settings: Settings) -> str:
    if settings.backend == "ollama":
        return settings.ollama_model
    if settings.backend == "openai_compat":
        return settings.openai_compat_model or "unconfigured"
    if settings.backend == "gemini":
        return settings.gemini_model
    if settings.backend == "paddleocr":
        return "PP-OCRv6 (ONNX)"
    return "unknown"
