"""CLI tool for Milestone 1: preprocess an image or PDF and print validated Prescription JSON."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from app.config import get_settings
from app.extractors.base import get_extractor
from app.schemas import Prescription
from app.services.preprocess import preprocess_image, rasterize_pdf
from app.services.validation import validate_upload


def merge_prescriptions(pages: list[Prescription]) -> Prescription:
    """Merge multi-page Prescription extractions into a single Prescription object."""
    if not pages:
        return Prescription()
    if len(pages) == 1:
        return pages[0]

    merged = pages[0].model_copy(deep=True)
    for page in pages[1:]:
        if not merged.date and page.date:
            merged.date = page.date
        if not merged.raw_header and page.raw_header:
            merged.raw_header = list(page.raw_header)
        for field in ("name", "age", "sex", "weight", "id_label", "id_no"):
            if not getattr(merged.patient, field) and getattr(page.patient, field):
                setattr(merged.patient, field, getattr(page.patient, field))
        for field in ("name", "qualification", "registration_no", "clinic", "address", "phone"):
            if not getattr(merged.doctor, field) and getattr(page.doctor, field):
                setattr(merged.doctor, field, getattr(page.doctor, field))
        merged.clinical_findings.extend(page.clinical_findings)
        if not merged.diagnosis and page.diagnosis:
            merged.diagnosis = page.diagnosis
        merged.medicines.extend(page.medicines)
        merged.investigations.extend(page.investigations)
        if not merged.advice and page.advice:
            merged.advice = page.advice
        elif merged.advice and page.advice:
            merged.advice = f"{merged.advice}\n{page.advice}"
        if not merged.follow_up and page.follow_up:
            merged.follow_up = page.follow_up
        if page.raw_transcription:
            if merged.raw_transcription:
                merged.raw_transcription = f"{merged.raw_transcription}\n\n{page.raw_transcription}"
            else:
                merged.raw_transcription = page.raw_transcription
        if page.document_blocks:
            from app.schemas import DocumentBlock

            if merged.document_blocks:
                merged.document_blocks.append(DocumentBlock(text=""))
            merged.document_blocks.extend(page.document_blocks)
        merged.unreadable_notes.extend(page.unreadable_notes)
        if page.legibility == "low" or (
            page.legibility == "medium" and merged.legibility == "high"
        ):
            merged.legibility = page.legibility
    return merged


async def run_cli(file_path: Path, backend_override: str | None = None) -> Prescription:
    """Validate, preprocess, and run extraction on a local file."""
    settings = get_settings()
    if backend_override:
        settings = settings.model_copy(update={"backend": backend_override})

    raw_bytes = file_path.read_bytes()
    validated = validate_upload(raw_bytes, max_bytes=settings.max_upload_bytes)

    if validated.mime == "application/pdf":
        raw_pages = rasterize_pdf(validated.sanitized_bytes)
    else:
        raw_pages = [validated.sanitized_bytes]

    extractor = get_extractor(settings)
    results: list[Prescription] = []
    for page_bytes in raw_pages:
        cleaned = preprocess_image(page_bytes, max_edge=settings.max_image_edge)
        results.append(await extractor.extract(cleaned))

    return merge_prescriptions(results)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract structured Prescription JSON from a file."
    )
    parser.add_argument("input_path", type=Path, help="Path to prescription image or PDF")
    parser.add_argument(
        "--backend",
        choices=["ollama", "openai_compat", "gemini"],
        default=None,
        help="Override configured extraction backend",
    )
    args = parser.parse_args()

    if not args.input_path.is_file():
        print(f"File not found: {args.input_path}", file=sys.stderr)
        return 1

    prescription = asyncio.run(run_cli(args.input_path, args.backend))
    print(json.dumps(prescription.model_dump(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
