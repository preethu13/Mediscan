"""Shared pytest fixtures including FakeExtractor and isolated test app."""

from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app
from app.schemas import Doctor, Medicine, Patient, Prescription


class FakeExtractor:
    """Deterministic in-memory extractor for tests (no Ollama/network needed)."""

    backend_name = "fake"
    model_name = "fake-vision-v1"

    def __init__(
        self,
        result: Prescription | None = None,
        fail_exc: Exception | None = None,
    ) -> None:
        self.calls = 0
        self.fail_exc = fail_exc
        self.result = result or Prescription(
            date="2026-12-17",
            raw_header=["City Care Clinic", "Dr. Meera Nair — MBBS, MD"],
            patient=Patient(
                name="Aarav Sharma",
                age="34 yrs",
                sex="M",
                weight="72 kg",
                id_no="UHID-10193",
            ),
            doctor=Doctor(
                name="Dr. Meera Nair",
                qualification="MBBS, MD",
                registration_no="KMC-44219",
                clinic="City Care Clinic",
                address="MG Road, Bengaluru",
                phone="+91-98000-00001",
            ),
            clinical_findings=["C/o: cough, fever", "O/E - BP - 120/80"],
            diagnosis="Acute bronchitis",
            medicines=[
                Medicine(
                    name="Amoxicillin",
                    strength="500 mg",
                    form="Tablet",
                    dose="1 tablet",
                    frequency="twice daily (BD)",
                    duration="5 days",
                    route="Oral",
                    instructions="After food",
                    uncertain=False,
                ),
                Medicine(
                    name="Montelukast",
                    strength="10 mg",
                    form="Tablet",
                    dose="1 tablet",
                    frequency="at bedtime (HS)",
                    duration="7 days",
                    route="Oral",
                    instructions=None,
                    uncertain=True,
                ),
            ],
            investigations=["CBC", "Chest X-ray"],
            advice="Warm fluids and adequate rest.",
            follow_up="Review after 5 days.",
            raw_transcription=(
                "C/o: cough, fever\n"
                "O/E - BP - 120/80\n"
                "Imp: Acute bronchitis\n\n"
                "1. Amoxicillin 500 mg BD x 5 days\n"
                "2. Montelukast 10 mg HS x 7 days"
            ),
            legibility="medium",
            unreadable_notes=["Second line dosage smudged slightly"],
        )

    async def extract(self, image_bytes: bytes) -> Prescription:
        del image_bytes
        self.calls += 1
        if self.fail_exc is not None:
            raise self.fail_exc
        return self.result.model_copy(deep=True)


def make_image_bytes(
    fmt: str = "JPEG",
    size: tuple[int, int] = (240, 180),
    color: tuple[int, int, int] = (245, 245, 245),
) -> bytes:
    """Create valid encoded image bytes for testing."""
    img = Image.new("RGB", size, color)
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def make_pdf_bytes(num_pages: int = 1) -> bytes:
    """Create valid in-memory PDF bytes with num_pages pages."""
    doc = pymupdf.open()
    try:
        for i in range(num_pages):
            page = doc.new_page(width=595, height=842)
            page.insert_text((72, 72), f"Sample Prescription Page {i + 1}")
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture
def fake_extractor() -> FakeExtractor:
    return FakeExtractor()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        backend="ollama",
        storage_backend="local",
        data_dir=tmp_path / "data",
        max_upload_mb=2,
        max_image_edge=1280,
        retention_days=7,
    )


@pytest.fixture
def client(test_settings: Settings, fake_extractor: FakeExtractor) -> TestClient:
    app = create_app(settings_override=test_settings, extractor_override=fake_extractor)
    with TestClient(app) as test_client:
        yield test_client
