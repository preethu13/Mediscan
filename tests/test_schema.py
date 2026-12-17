"""Unit tests for Prescription schema and defensive JSON parsing."""

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.extractors.base import ExtractionError, extract_with_retry, parse_prescription_response
from app.extractors.gemini import GeminiExtractor
from app.extractors.openai_compat import OpenAICompatExtractor
from app.schemas import Prescription


def test_schema_accepts_empty_and_all_null_payload() -> None:
    empty = Prescription()
    assert empty.medicines == []
    assert empty.legibility == "medium"

    all_null = Prescription.model_validate(
        {
            "date": None,
            "raw_header": None,
            "patient": None,
            "doctor": None,
            "clinical_findings": None,
            "diagnosis": None,
            "medicines": None,
            "investigations": None,
            "advice": None,
            "follow_up": None,
            "raw_transcription": None,
            "legibility": None,
            "unreadable_notes": None,
        }
    )
    assert all_null.patient.name is None
    assert all_null.doctor.clinic is None
    assert all_null.raw_header == []
    assert all_null.clinical_findings == []
    assert all_null.medicines == []
    assert all_null.investigations == []
    assert all_null.unreadable_notes == []
    assert all_null.raw_transcription is None
    assert all_null.legibility == "medium"


def test_medicine_uncertain_none_coerced_to_false() -> None:
    rx = Prescription.model_validate(
        {"medicines": [{"name": "Paracetamol", "strength": "500 mg", "uncertain": None}]}
    )
    assert len(rx.medicines) == 1
    assert rx.medicines[0].uncertain is False


def test_parse_prescription_response_strips_code_fences() -> None:
    raw = """<think>thinking with {braces} inside</think>
    ```json
    {
      "date": "2026-12-17",
      "patient": {"name": "Test Patient"},
      "medicines": [{"name": "Ibuprofen", "strength": "400 mg", "uncertain": true}],
      "legibility": "high"
    }
    ```"""
    rx = parse_prescription_response(raw)
    assert rx.patient.name == "Test Patient"
    assert rx.medicines[0].name == "Ibuprofen"
    assert rx.medicines[0].uncertain is True
    assert rx.legibility == "high"


@pytest.mark.asyncio
async def test_extract_with_retry_recovers_on_second_attempt() -> None:
    responses = iter(["not valid json", '{"legibility": "low", "medicines": []}'])

    async def _attempt() -> str:
        return next(responses)

    rx = await extract_with_retry(_attempt, "TestBackend")
    assert rx.legibility == "low"


@pytest.mark.asyncio
async def test_extract_with_retry_raises_after_two_invalid_attempts() -> None:
    async def _bad_attempt() -> str:
        return "still invalid json"

    with pytest.raises(ExtractionError):
        await extract_with_retry(_bad_attempt, "TestBackend")


@pytest.mark.asyncio
async def test_gemini_retries_transient_503_and_succeeds() -> None:
    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/test")
    resp_503 = httpx.Response(503, request=req)
    resp_200 = httpx.Response(
        200,
        request=req,
        json={
            "candidates": [
                {"content": {"parts": [{"text": '{"legibility": "high", "medicines": []}'}]}}
            ]
        },
    )
    mock_post = AsyncMock(side_effect=[resp_503, resp_200])

    with (
        patch("app.extractors.gemini.asyncio.sleep", new=AsyncMock()),
        patch("app.extractors.gemini.httpx.AsyncClient.post", new=mock_post),
    ):
        extractor = GeminiExtractor(api_key="test-key")
        rx = await extractor.extract(b"\xff\xd8\xff\xd9")

    assert rx.legibility == "high"
    assert mock_post.call_count == 2


@pytest.mark.asyncio
async def test_gemini_503_after_retries_gives_helpful_message() -> None:
    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/test")
    resp_503 = httpx.Response(503, request=req)
    mock_post = AsyncMock(side_effect=[resp_503, resp_503, resp_503])

    with (
        patch("app.extractors.gemini.asyncio.sleep", new=AsyncMock()),
        patch("app.extractors.gemini.httpx.AsyncClient.post", new=mock_post),
        pytest.raises(ExtractionError, match="HTTP 503"),
    ):
        extractor = GeminiExtractor(api_key="test-key")
        await extractor.extract(b"\xff\xd8\xff\xd9")

    assert mock_post.call_count == 3


@pytest.mark.asyncio
async def test_openai_compat_strips_response_format_on_400_and_succeeds() -> None:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp_400 = httpx.Response(400, request=req, text='{"error":"response_format unsupported"}')
    resp_200 = httpx.Response(
        200,
        request=req,
        json={"choices": [{"message": {"content": '{"legibility": "medium", "medicines": []}'}}]},
    )
    mock_post = AsyncMock(side_effect=[resp_400, resp_200])

    with patch("app.extractors.openai_compat.httpx.AsyncClient.post", new=mock_post):
        extractor = OpenAICompatExtractor(
            base_url="https://api.groq.com/openai/v1",
            model="qwen/qwen3.8-27b",
            api_key="gsk_test",
        )
        rx = await extractor.extract(b"\xff\xd8\xff\xd9")

    assert rx.legibility == "medium"
    assert mock_post.call_count == 2
    assert "response_format" in mock_post.call_args_list[0].kwargs["json"]
    assert "response_format" not in mock_post.call_args_list[1].kwargs["json"]
