"""Ollama vision extractor implementation (CPU-friendly default)."""

import base64
import re

import httpx

from app.extractors.base import ExtractionError, extract_with_retry
from app.extractors.prompts import SYSTEM_PROMPT, USER_PROMPT
from app.schemas import DocumentBlock, Prescription
from app.services.ocr_parser import ClassifiedLine, classify_ocr_lines

_LATEX_INLINE_RE = re.compile(r"\\\(\s*(.*?)\s*\\\)")
_CIRCLED_MAP = str.maketrans({"①": "1", "②": "2", "③": "3", "④": "4", "⑤": "5", "⑥": "6"})


def _clean_paddleocr_vl_text(raw: str) -> list[str]:
    """Strip inline LaTeX wrappers and circled bullets emitted by PaddleOCR-VL."""
    cleaned_lines: list[str] = []
    for line in raw.splitlines():
        text = _LATEX_INLINE_RE.sub(lambda m: m.group(1).strip(), line).translate(_CIRCLED_MAP)
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            cleaned_lines.append(text)
    return cleaned_lines


def _is_paddleocr_vl_model(model_name: str) -> bool:
    return "paddleocr-vl" in model_name.lower()


class OllamaExtractor:
    """Extract prescriptions using Ollama /api/chat with structured JSON schema output."""

    backend_name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_s: int = 240) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.timeout_s = timeout_s

    async def _extract_paddleocr_vl(self, image_b64: str) -> Prescription:
        """Use PaddleOCR-VL's native 'OCR:' prompt and classify lines into Prescription fields."""
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "user", "content": "OCR:", "images": [image_b64]},
            ],
            "stream": False,
            "options": {"temperature": 0},
        }
        url = f"{self.base_url}/api/chat"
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

        lines = _clean_paddleocr_vl_text(content)
        blocks = [DocumentBlock(text=line, align="left", size="md") for line in lines]
        base_rx = Prescription(
            raw_transcription="\n".join(lines),
            document_blocks=blocks,
            legibility="medium",
        )
        classified = [
            ClassifiedLine(text=line, min_score=0.9, avg_score=0.9) for line in lines
        ]
        return classify_ocr_lines(classified, base_rx)

    async def extract(self, image_bytes: bytes) -> Prescription:
        """Send image to Ollama and return validated Prescription."""
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
        if _is_paddleocr_vl_model(self.model_name):
            return await self._extract_paddleocr_vl(image_b64)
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
