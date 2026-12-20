"""Ollama vision extractor implementation (CPU-friendly default)."""

import base64

import httpx

from app.extractors.base import ExtractionError, extract_with_retry
from app.extractors.prompts import SYSTEM_PROMPT, USER_PROMPT
from app.schemas import Prescription


class OllamaExtractor:
    """Extract prescriptions using Ollama /api/chat with structured JSON schema output."""

    backend_name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_s: int = 240) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.timeout_s = timeout_s

    async def extract(self, image_bytes: bytes) -> Prescription:
        """Send image to Ollama and return validated Prescription."""
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_PROMPT, "images": [image_b64]},
            ],
            "stream": False,
            "think": False,
            "format": Prescription.model_json_schema(),
            "options": {
                "temperature": 0,
                "num_ctx": 4096,
                "num_predict": 2048,
            },
        }
        url = f"{self.base_url}/api/chat"

        async def _call() -> str:
            try:
                async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                    response = await client.post(url, json=payload)
                    response.raise_for_status()
            except httpx.TimeoutException as exc:
                raise ExtractionError(
                    f"Ollama timed out after {self.timeout_s}s"
                ) from exc
            except httpx.HTTPStatusError as exc:
                raise ExtractionError(
                    f"Ollama returned HTTP {exc.response.status_code}"
                ) from exc
            except httpx.HTTPError as exc:
                raise ExtractionError(
                    f"Failed to connect to Ollama ({type(exc).__name__})"
                ) from exc

            data = response.json()
            content = data.get("message", {}).get("content", "")
            if not isinstance(content, str) or not content.strip():
                raise ExtractionError("Ollama returned an empty response")
            return content

        return await extract_with_retry(_call, "Ollama")
