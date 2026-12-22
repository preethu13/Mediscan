"""Unit tests for the local PaddleOCR (ONNX/RapidOCR) extractor."""

import pytest

from app.config import Settings
from app.extractors.base import ExtractionError, check_extractor_health, get_extractor
from app.extractors.paddle_ocr import (
    OcrSpan,
    PaddleOcrExtractor,
    build_prescription_from_ocr,
)


def test_build_prescription_groups_rows_and_alignment() -> None:
    spans = [
        # Centered clinic header on row 1
        OcrSpan("CITY CLINIC", 0.99, x_min=300, x_max=700, y_min=20, y_max=50),
        # Right-aligned date on row 2
        OcrSpan("12/10/2026", 0.95, x_min=780, x_max=960, y_min=70, y_max=96),
        # Two spans on the same medicine row (slightly different y)
        OcrSpan("1-0-1", 0.92, x_min=520, x_max=640, y_min=154, y_max=180),
        OcrSpan("Tab. Pan 40", 0.94, x_min=80, x_max=280, y_min=150, y_max=178),
        # Low-confidence span on row 4
        OcrSpan("unclear text", 0.41, x_min=80, x_max=250, y_min=220, y_max=248),
    ]

    rx = build_prescription_from_ocr(spans, image_width=1000, min_confidence=0.5)

    assert rx.raw_transcription is not None
    lines = rx.raw_transcription.splitlines()
    assert lines == [
        "CITY CLINIC",
        "12/10/2026",
        "Tab. Pan 40  1-0-1",
        "unclear text",
    ]
    assert [b.align for b in rx.document_blocks] == ["center", "right", "left", "left"]
    assert rx.legibility == "medium"
    assert len(rx.unreadable_notes) == 1
    assert "unclear text" in rx.unreadable_notes[0]


def test_build_prescription_empty_spans() -> None:
    rx = build_prescription_from_ocr([], image_width=800)
    assert rx.raw_transcription == ""
    assert rx.document_blocks == []
    assert rx.legibility == "low"
    assert rx.unreadable_notes


@pytest.mark.asyncio
async def test_paddleocr_rejects_invalid_bytes() -> None:
    extractor = PaddleOcrExtractor()
    with pytest.raises(ExtractionError, match="could not decode"):
        await extractor.extract(b"not-an-image")


@pytest.mark.asyncio
async def test_paddleocr_factory_and_health() -> None:
    settings = Settings(backend="paddleocr")
    assert settings.is_hosted_backend is False
    extractor = get_extractor(settings)
    assert isinstance(extractor, PaddleOcrExtractor)
    assert extractor.backend_name == "paddleocr"
    assert await check_extractor_health(settings) is True


def test_classify_ocr_lines_populates_sections_for_templates() -> None:
    from app.render.html import render_prescription_html

    spans = [
        OcrSpan("ISHNAVI CLINIC", 0.99, x_min=260, x_max=740, y_min=20, y_max=50),
        OcrSpan("Aayub khan", 0.95, x_min=60, x_max=320, y_min=70, y_max=96),
        OcrSpan("Age - 25 Year", 0.94, x_min=60, x_max=280, y_min=110, y_max=136),
        OcrSpan("23/04/25", 0.96, x_min=720, x_max=920, y_min=110, y_max=136),
        OcrSpan("c/o loose motion since yesterday", 0.92, x_min=60, x_max=600, y_min=160, y_max=186),
        OcrSpan("Tab. Augmentin 625mg 1-0-1x5days", 0.93, x_min=60, x_max=660, y_min=220, y_max=248),
        OcrSpan("Tab. Enzoflam", 0.94, x_min=60, x_max=320, y_min=270, y_max=298),
        OcrSpan("1—0—1×5days", 0.91, x_min=420, x_max=640, y_min=310, y_max=336),
        OcrSpan("electral powder SOS", 0.92, x_min=60, x_max=400, y_min=360, y_max=388),
        OcrSpan("Rest for 2 days", 0.94, x_min=60, x_max=300, y_min=420, y_max=446),
        OcrSpan("Please bring this prescription for next visit.", 0.95, x_min=60, x_max=700, y_min=470, y_max=496),
    ]

    rx = build_prescription_from_ocr(spans, image_width=1000)

    assert rx.doctor.clinic == "ISHNAVI CLINIC"
    assert rx.patient.name == "Aayub khan"
    assert rx.patient.age == "25"
    assert rx.date == "23/04/25"
    assert rx.clinical_findings == ["c/o loose motion since yesterday"]
    assert len(rx.medicines) == 3
    assert rx.medicines[0].name == "Augmentin"
    assert rx.medicines[0].strength == "625mg"
    assert rx.medicines[0].frequency == "1-0-1"
    assert rx.medicines[0].duration == "5days"
    assert rx.medicines[1].name == "Enzoflam"
    assert rx.medicines[1].frequency == "1-0-1"
    assert rx.medicines[1].duration == "5days"
    assert rx.medicines[2].form == "Powder"
    assert rx.medicines[2].frequency == "SOS"
    assert rx.advice == "Rest for 2 days"
    assert rx.follow_up == "Please bring this prescription for next visit."

    for tpl in ("plain", "classic", "modern", "custom"):
        html = render_prescription_html(rx, template=tpl)
        assert "Augmentin" in html
        assert "Enzoflam" in html
        assert "No medications listed." not in html


def test_classify_bulleted_prefixless_medicines() -> None:
    from app.render.html import render_prescription_html

    spans = [
        OcrSpan("28/04/26", 0.95, x_min=700, x_max=920, y_min=20, y_max=45),
        OcrSpan("- Denghaevane 500ng tdo", 0.90, x_min=60, x_max=600, y_min=80, y_max=108),
        OcrSpan("- decant crane 2ml. (3).", 0.90, x_min=60, x_max=600, y_min=130, y_max=158),
        OcrSpan("- Xorobet Jowlor (1) 2ugd", 0.90, x_min=60, x_max=600, y_min=180, y_max=208),
        OcrSpan("= Budecort en y ota", 0.90, x_min=60, x_max=600, y_min=230, y_max=258),
    ]

    rx = build_prescription_from_ocr(spans, image_width=1000)

    assert len(rx.medicines) == 4
    assert rx.medicines[0].name == "Denghaevane tdo"
    assert rx.medicines[0].strength == "500mg"
    assert rx.medicines[0].uncertain is True
    assert rx.medicines[1].strength == "2ml"
    assert rx.medicines[1].dose == "Qty: 3"
    assert rx.medicines[2].dose == "Qty: 1"
    assert "No medications listed." not in render_prescription_html(rx, template="custom")


def test_rescue_unclassified_notes_into_sections() -> None:
    from app.render.html import render_prescription_html
    from app.schemas import DocumentBlock, Prescription
    from app.services.ocr_parser import rescue_unclassified_prescription

    rx = Prescription(
        medicines=[],
        unreadable_notes=[
            "Dolo 650mg - uncertain: true",
            "Paracetamol 500mg - uncertain: true",
            "Citrizine - uncertain: true",
        ],
        document_blocks=[
            DocumentBlock(text="Dolo 650mg 1-0-1"),
            DocumentBlock(text="Paracetamol 500mg 1-0-1"),
            DocumentBlock(text="Citrizine 1-1-1"),
            DocumentBlock(text="Exercise daily"),
        ],
    )

    fixed = rescue_unclassified_prescription(rx)

    names = [m.name for m in fixed.medicines]
    assert "Dolo" in names
    assert "Paracetamol" in names
    assert "Citrizine" in names
    assert all(m.uncertain is True for m in fixed.medicines)
    assert fixed.advice is not None
    assert fixed.advice.rstrip(".") == "Exercise daily"
    assert fixed.unreadable_notes == []

    html = render_prescription_html(fixed, template="custom")
    assert "Dolo" in html
    assert "Paracetamol" in html
    assert "Citrizine" in html
    assert "Exercise daily" in html
    assert "No medications listed." not in html


def test_rescue_strips_free_text_uncertain_and_deduplicates() -> None:
    from app.schemas import DocumentBlock, Prescription
    from app.services.ocr_parser import rescue_unclassified_prescription

    rx = Prescription(
        medicines=[],
        unreadable_notes=[
            "Dolo 650mg - uncertain: the pattern is unclear",
            "Paracetamol 500mg - uncertain: the pattern is unclear",
            "Cetirizine - uncertain: the pattern is unclear.",
        ],
        document_blocks=[
            DocumentBlock(text="Dolo 650mg"),
            DocumentBlock(text="Paracetamol 500mg"),
            DocumentBlock(text="Cetirizine 1-1-1"),
            DocumentBlock(text="Exercise daily"),
        ],
    )

    fixed = rescue_unclassified_prescription(rx)

    names = [m.name for m in fixed.medicines]
    assert names == ["Dolo", "Paracetamol", "Cetirizine"]
    assert all("uncertain" not in (m.name or "").lower() for m in fixed.medicines)
    assert fixed.advice is not None
    assert fixed.advice.rstrip(".") == "Exercise daily"
    assert fixed.unreadable_notes == []


def test_rescue_reads_raw_transcription_and_backfills_frequency() -> None:
    from app.schemas import DocumentBlock, Medicine, Prescription
    from app.services.ocr_parser import rescue_unclassified_prescription

    rx = Prescription(
        medicines=[
            Medicine(name="Dolo", strength="650mg", uncertain=True),
            Medicine(name="Paracetamol 1", strength="500mg", uncertain=True),
        ],
        raw_transcription="Dolo 650mg - 1-0-1\nParacetamol 1-500mg 1-0-1\nCetirizine 1-1-1\nExercise daily.",
        document_blocks=[
            DocumentBlock(text="Dolo 650mg"),
            DocumentBlock(text="Paracetamol 1-500mg"),
            DocumentBlock(text="Cetirizine"),
            DocumentBlock(text="Exercise daily"),
        ],
        unreadable_notes=[],
    )

    fixed = rescue_unclassified_prescription(rx)

    assert [m.name for m in fixed.medicines] == ["Dolo", "Paracetamol 1", "Cetirizine"]
    assert [m.frequency for m in fixed.medicines] == ["1-0-1", "1-0-1", "1-1-1"]
    assert fixed.advice is not None
    assert fixed.advice.rstrip(".") == "Exercise daily"
