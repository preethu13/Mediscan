"""Extractor protocol, defensive JSON parsing, retry logic, and factory."""

import json
import re
from collections.abc import Awaitable, Callable
from typing import Protocol

import httpx
from pydantic import ValidationError

from app.config import Settings
from app.schemas import Prescription

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)
_THINK_BLOCK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)


class ExtractionError(Exception):
    """Non-PHI error raised when prescription extraction fails."""


class Extractor(Protocol):
    """Interface implemented by all prescription vision extractors."""

    backend_name: str
    model_name: str

    async def extract(self, image_bytes: bytes) -> Prescription:
        """Extract structured prescription data from preprocessed JPEG bytes."""
        ...


def parse_prescription_response(raw_text: str) -> Prescription:
    """Strip think blocks/markdown fences, parse JSON, and validate Prescription schema."""
    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()

    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        payload = json.loads(cleaned[start : end + 1])

    return Prescription.model_validate(payload)


async def extract_with_retry(
    attempt_fn: Callable[[], Awaitable[str]],
    backend_label: str,
) -> Prescription:
    """Run extraction and retry once if the model emits invalid JSON or schema."""
    last_exc: Exception | None = None
    for _attempt in range(2):
        raw_text = await attempt_fn()
        try:
            return parse_prescription_response(raw_text)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_exc = exc
            continue
    raise ExtractionError(
        f"{backend_label} returned invalid prescription JSON after retry "
        f"({type(last_exc).__name__})"
    )


def get_extractor(settings: Settings) -> Extractor:
    """Instantiate the configured extractor backend."""
    if settings.backend == "ollama":
        from app.extractors.ollama import OllamaExtractor

        return OllamaExtractor(
            base_url=settings.ollama_url,
            model=settings.ollama_model,
            timeout_s=settings.inference_timeout_s,
        )
    if settings.backend == "openai_compat":
        from app.extractors.openai_compat import OpenAICompatExtractor

        return OpenAICompatExtractor(
            base_url=settings.openai_compat_url,
            model=settings.openai_compat_model,
            api_key=settings.openai_compat_key,
            timeout_s=settings.inference_timeout_s,
        )
    if settings.backend == "gemini":
        from app.extractors.gemini import GeminiExtractor

        return GeminiExtractor(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_s=settings.inference_timeout_s,
        )
    if settings.backend == "paddleocr":
        from app.extractors.paddle_ocr import PaddleOcrExtractor

        return PaddleOcrExtractor(min_confidence=settings.paddleocr_min_confidence)
    raise ExtractionError(f"Unsupported backend: {settings.backend}")


async def check_extractor_health(settings: Settings) -> bool:
    """Check whether the configured extraction backend is reachable."""
    try:
        if settings.backend == "ollama":
            url = f"{settings.ollama_url.rstrip('/')}/api/tags"
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url)
                return resp.status_code == 200

        if settings.backend == "openai_compat":
            if not settings.openai_compat_url:
                return False
            base = settings.openai_compat_url.rstrip("/")
            url = f"{base}/models" if base.endswith("/v1") else f"{base}/v1/models"
            headers = (
                {"Authorization": f"Bearer {settings.openai_compat_key}"}
                if settings.openai_compat_key
                else {}
            )
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url, headers=headers)
                return resp.status_code == 200

        if settings.backend == "gemini":
            return bool(settings.gemini_api_key.strip())

        if settings.backend == "paddleocr":
            from app.extractors.paddle_ocr import is_paddleocr_available

            return is_paddleocr_available()
    except httpx.HTTPError:
        return False

    return False
