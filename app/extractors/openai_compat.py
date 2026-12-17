"""OpenAI-compatible vision extractor (Groq, OpenRouter, vLLM via Colab/Kaggle tunnel)."""

import asyncio
import base64
import json

import httpx

from app.extractors.base import ExtractionError, extract_with_retry
from app.extractors.prompts import SYSTEM_PROMPT, USER_PROMPT
from app.schemas import Prescription

_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
_RETRY_BACKOFF_S = (2.0, 4.0)


class OpenAICompatExtractor:
    """Extract prescriptions via an OpenAI-compatible chat completions endpoint."""

    backend_name = "openai_compat"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_s: int = 240,
    ) -> None:
        if not base_url:
            raise ExtractionError("OPENAI_COMPAT_URL is not configured")
        if not model:
            raise ExtractionError("OPENAI_COMPAT_MODEL is not configured")
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.api_key = api_key
        self.timeout_s = timeout_s

    async def extract(self, image_bytes: bytes) -> Prescription:
        """Send image to OpenAI-compatible /chat/completions endpoint."""
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
        schema_str = json.dumps(Prescription.model_json_schema(), separators=(",", ":"))
        system_content = f"{SYSTEM_PROMPT}\n\nJSON Schema:\n{schema_str}"

        url = (
            f"{self.base_url}/chat/completions"
            if self.base_url.endswith("/v1")
            else f"{self.base_url}/v1/chat/completions"
        )
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        base_payload: dict[str, object] = {
            "model": self.model_name,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_content},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": USER_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                        },
                    ],
                },
            ],
        }

        async def _call() -> str:
            payload = dict(base_payload)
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
                        f"OpenAI-compatible endpoint timed out after {self.timeout_s}s"
                    ) from exc
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code
                    if (
                        status_code == 400
                        and "response_format" in payload
                        and "response_format" in exc.response.text.lower()
                    ):
                        payload = {k: v for k, v in payload.items() if k != "response_format"}
                        continue
                    if status_code in _TRANSIENT_STATUS_CODES and attempt < len(_RETRY_BACKOFF_S):
                        await asyncio.sleep(_RETRY_BACKOFF_S[attempt])
                        continue
                    raise ExtractionError(
                        f"OpenAI-compatible endpoint returned HTTP {status_code}"
                    ) from exc
                except httpx.HTTPError as exc:
                    if attempt < len(_RETRY_BACKOFF_S):
                        await asyncio.sleep(_RETRY_BACKOFF_S[attempt])
                        continue
                    raise ExtractionError(
                        f"Failed to connect to OpenAI-compatible endpoint ({type(exc).__name__})"
                    ) from exc

            assert response is not None
            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                raise ExtractionError("OpenAI-compatible endpoint returned no choices")
            content = choices[0].get("message", {}).get("content", "")
            if not isinstance(content, str) or not content.strip():
                raise ExtractionError("OpenAI-compatible endpoint returned empty content")
            return content

        return await extract_with_retry(_call, "OpenAI-compatible")
