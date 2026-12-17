"""Optional hosted Gemini vision extractor fallback (non-open-source)."""

import asyncio
import base64
import json

import httpx

from app.extractors.base import ExtractionError, extract_with_retry
from app.extractors.prompts import SYSTEM_PROMPT, USER_PROMPT
from app.schemas import Prescription

_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
_RETRY_BACKOFF_S = (2.0, 4.0)


class GeminiExtractor:
    """Extract prescriptions via Google Gemini REST API when GEMINI_API_KEY is configured."""

    backend_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        timeout_s: int = 240,
    ) -> None:
        if not api_key.strip():
            raise ExtractionError("GEMINI_API_KEY is required for the gemini backend")
        self.api_key = api_key.strip()
        self.model_name = model
        self.timeout_s = timeout_s

    async def extract(self, image_bytes: bytes) -> Prescription:
        """Send image to Gemini generateContent API and validate JSON response."""
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
        schema_str = json.dumps(Prescription.model_json_schema(), separators=(",", ":"))
        system_text = f"{SYSTEM_PROMPT}\n\nJSON Schema:\n{schema_str}"

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        payload = {
            "system_instruction": {"parts": [{"text": system_text}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": USER_PROMPT},
                        {"inline_data": {"mime_type": "image/jpeg", "data": image_b64}},
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }

        async def _call() -> str:
            max_attempts = len(_RETRY_BACKOFF_S) + 1
            response: httpx.Response | None = None
            for attempt in range(max_attempts):
                try:
                    async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                        response = await client.post(url, json=payload, headers=headers)
                        response.raise_for_status()
                    break
                except httpx.TimeoutException as exc:
                    if attempt < len(_RETRY_BACKOFF_S):
                        await asyncio.sleep(_RETRY_BACKOFF_S[attempt])
                        continue
                    raise ExtractionError(
                        f"Gemini timed out after {self.timeout_s}s"
                    ) from exc
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code
                    if status_code in _TRANSIENT_STATUS_CODES and attempt < len(_RETRY_BACKOFF_S):
                        await asyncio.sleep(_RETRY_BACKOFF_S[attempt])
                        continue
                    if status_code == 503:
                        raise ExtractionError(
                            "Gemini API is temporarily overloaded (HTTP 503). "
                            "Please retry shortly or switch GEMINI_MODEL / BACKEND in .env."
                        ) from exc
                    raise ExtractionError(
                        f"Gemini returned HTTP {status_code}"
                    ) from exc
                except httpx.HTTPError as exc:
                    if attempt < len(_RETRY_BACKOFF_S):
                        await asyncio.sleep(_RETRY_BACKOFF_S[attempt])
                        continue
                    raise ExtractionError(
                        f"Failed to connect to Gemini ({type(exc).__name__})"
                    ) from exc

            assert response is not None
            data = response.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise ExtractionError("Gemini returned no candidates")
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
            if not text.strip():
                raise ExtractionError("Gemini returned an empty response")
            return text

        return await extract_with_retry(_call, "Gemini")
