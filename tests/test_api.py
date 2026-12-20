"""End-to-end API tests using FakeExtractor, plus recovery, retention, and log-privacy checks."""

import logging
import re
from datetime import timedelta
from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import Session

from app.config import Settings
from app.db import Job, create_db_engine, init_db, recover_stuck_jobs, utcnow
from app.extractors.base import ExtractionError
from app.main import create_app
from app.schemas import JobStatus
from app.services.retention import cleanup_expired_jobs
from app.storage.local import LocalStorage
from tests.conftest import FakeExtractor, make_image_bytes, make_pdf_bytes


def test_health_and_ui_root(client: TestClient) -> None:
    res = client.get("/healthz")
    assert res.status_code == 200
    body = res.json()
    assert body["backend"] == "ollama"
    assert body["storage_backend"] == "local"

    ui = client.get("/")
    assert ui.status_code == 200
    assert "MediScan" in ui.text
    assert "/_next/static/" in ui.text
    assert "X-Content-Type-Options" in ui.headers
    assert "Content-Security-Policy" in ui.headers

    asset_matches = re.findall(r"/_next/static/[^\"'\\]+", ui.text)
    assert asset_matches
    for asset_path in asset_matches[:4]:
        asset_res = client.get(asset_path)
        assert asset_res.status_code == 200

    docs = client.get("/docs")
    assert docs.status_code == 200
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200


@pytest.mark.parametrize(
    ("filename", "payload", "expected_mime"),
    [
        ("rx.jpg", make_image_bytes("JPEG"), "image/jpeg"),
        ("rx.png", make_image_bytes("PNG"), "image/png"),
        ("rx.webp", make_image_bytes("WEBP"), "image/webp"),
        ("rx.pdf", make_pdf_bytes(2), "application/pdf"),
    ],
)
def test_upload_all_supported_formats_and_export(
    client: TestClient,
    filename: str,
    payload: bytes,
    expected_mime: str,
) -> None:
    upload = client.post(
        "/api/jobs",
        files={"file": (filename, payload, expected_mime)},
    )
    assert upload.status_code == 202
    job_id = upload.json()["job_id"]

    detail = client.get(f"/api/jobs/{job_id}")
    assert detail.status_code == 200
    data = detail.json()
    assert data["status"] == "ready"
    assert data["template"] == "plain"
    assert data["mime"] == expected_mime
    assert data["edited_json"]["patient"]["name"] == "Aarav Sharma"

    # Default Exact (As Written) preview & DOCX check
    plain_preview = client.get(f"/api/jobs/{job_id}/preview")
    assert plain_preview.status_code == 200
    assert "C/o: cough, fever" in plain_preview.text
    plain_docx = client.get(f"/api/jobs/{job_id}/download?format=docx&template=plain")
    assert plain_docx.status_code == 200
    plain_doc = Document(BytesIO(plain_docx.content))
    assert any("C/o: cough, fever" in p.text for p in plain_doc.paragraphs)

    # Original and page endpoints
    orig = client.get(f"/api/jobs/{job_id}/original")
    assert orig.status_code == 200
    assert orig.headers["x-content-type-options"] == "nosniff"
    page0 = client.get(f"/api/jobs/{job_id}/original?page=0")
    assert page0.status_code == 200

    # Patch edits and switch template
    edited = data["edited_json"]
    edited["patient"]["name"] = "Edited Patient"
    patch = client.patch(
        f"/api/jobs/{job_id}",
        json={"edited_json": edited, "template": "modern"},
    )
    assert patch.status_code == 200
    assert patch.json()["template"] == "modern"
    assert patch.json()["edited_json"]["patient"]["name"] == "Edited Patient"

    # Preview reflects updated edit & uncertain highlight
    preview = client.get(f"/api/jobs/{job_id}/preview?template=modern")
    assert preview.status_code == 200
    assert "Edited Patient" in preview.text
    assert "uncertain-preview" in preview.text

    # Download PDF, DOCX, JPEG
    pdf_resp = client.get(f"/api/jobs/{job_id}/download?format=pdf&template=modern")
    assert pdf_resp.status_code == 200
    pdf_doc = pymupdf.open(stream=pdf_resp.content, filetype="pdf")
    assert pdf_doc.page_count >= 1
    pdf_doc.close()

    docx_resp = client.get(f"/api/jobs/{job_id}/download?format=docx&template=modern")
    assert docx_resp.status_code == 200
    docx_doc = Document(BytesIO(docx_resp.content))
    assert any("Edited Patient" in p.text for p in docx_doc.paragraphs)

    jpg_resp = client.get(f"/api/jobs/{job_id}/download?format=jpg&template=modern")
    assert jpg_resp.status_code == 200
    with Image.open(BytesIO(jpg_resp.content)) as img:
        assert img.format == "JPEG"

    # History list contains job
    listing = client.get("/api/jobs")
    assert listing.status_code == 200
    assert any(item["id"] == job_id for item in listing.json())

    # Delete removes DB row and files
    deleted = client.delete(f"/api/jobs/{job_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.get(f"/api/jobs/{job_id}/original").status_code == 404


def test_api_error_codes_and_not_ready_409(
    test_settings: Settings,
    fake_extractor: FakeExtractor,
) -> None:
    app = create_app(settings_override=test_settings, extractor_override=fake_extractor)
    with TestClient(app) as client:
        # 400 empty file
        r_empty = client.post("/api/jobs", files={"file": ("empty.jpg", b"", "image/jpeg")})
        assert r_empty.status_code == 400
        assert r_empty.json()["code"] == "empty_file"

        # 415 renamed/unsupported file
        r_bad_type = client.post(
            "/api/jobs",
            files={"file": ("fake.jpg", b"not really a jpeg", "image/jpeg")},
        )
        assert r_bad_type.status_code == 415
        assert r_bad_type.json()["code"] == "unsupported_media_type"

        # 413 oversize (> 2 MB in test_settings)
        oversize = b"\xff\xd8\xff" + b"a" * (2 * 1024 * 1024 + 64)
        r_big = client.post("/api/jobs", files={"file": ("big.jpg", oversize, "image/jpeg")})
        assert r_big.status_code == 413
        assert r_big.json()["code"] == "file_too_large"

        # 404 unknown job
        r_missing = client.get("/api/jobs/nonexistent-id")
        assert r_missing.status_code == 404
        assert r_missing.json()["job_id"] == "nonexistent-id"

        # 409 when downloading before ready
        with Session(app.state.engine) as session:
            session.add(
                Job(
                    id="queued-job",
                    status=JobStatus.EXTRACTING.value,
                    original_key="jobs/queued-job/original.jpg",
                    original_name="queued.jpg",
                    mime="image/jpeg",
                )
            )
            session.commit()

        r_not_ready = client.get("/api/jobs/queued-job/download?format=pdf")
        assert r_not_ready.status_code == 409
        assert r_not_ready.json()["code"] == "job_not_ready"


def test_failed_extraction_and_retry(test_settings: Settings) -> None:
    failing_extractor = FakeExtractor(fail_exc=ExtractionError("Ollama unavailable"))
    app = create_app(settings_override=test_settings, extractor_override=failing_extractor)
    with TestClient(app) as client:
        res = client.post(
            "/api/jobs",
            files={"file": ("rx.png", make_image_bytes("PNG"), "image/png")},
        )
        job_id = res.json()["job_id"]
        detail = client.get(f"/api/jobs/{job_id}")
        assert detail.status_code == 200
        assert detail.json()["status"] == "failed"
        assert "Ollama unavailable" in detail.json()["error"]

        # Fix extractor and retry
        app.state.extractor_override = FakeExtractor()
        retry = client.post(f"/api/jobs/{job_id}/retry")
        assert retry.status_code == 202
        after = client.get(f"/api/jobs/{job_id}")
        assert after.json()["status"] == "ready"


def test_startup_recovery_marks_stuck_jobs_failed(tmp_path: Path) -> None:
    engine = create_db_engine(tmp_path / "test.db")
    init_db(engine)
    with Session(engine) as session:
        session.add(
            Job(
                id="stuck-1",
                status=JobStatus.EXTRACTING.value,
                original_key="jobs/stuck-1/original.jpg",
                original_name="stuck.jpg",
                mime="image/jpeg",
            )
        )
        session.commit()

    recovered = recover_stuck_jobs(engine)
    assert recovered == 1
    with Session(engine) as session:
        job = session.get(Job, "stuck-1")
        assert job is not None
        assert job.status == JobStatus.FAILED.value


@pytest.mark.asyncio
async def test_retention_deletes_expired_jobs_and_files(tmp_path: Path) -> None:
    engine = create_db_engine(tmp_path / "ret.db")
    init_db(engine)
    storage = LocalStorage(tmp_path / "uploads")

    await storage.put("jobs/old-job/original.jpg", b"old-bytes")
    await storage.put("jobs/fresh-job/original.jpg", b"fresh-bytes")

    with Session(engine) as session:
        session.add(
            Job(
                id="old-job",
                status=JobStatus.READY.value,
                original_key="jobs/old-job/original.jpg",
                original_name="old.jpg",
                mime="image/jpeg",
                created_at=utcnow() - timedelta(days=10),
            )
        )
        session.add(
            Job(
                id="fresh-job",
                status=JobStatus.READY.value,
                original_key="jobs/fresh-job/original.jpg",
                original_name="fresh.jpg",
                mime="image/jpeg",
                created_at=utcnow() - timedelta(days=1),
            )
        )
        session.commit()

    deleted = await cleanup_expired_jobs(engine, storage, retention_days=7)
    assert deleted == 1
    assert not await storage.exists("jobs/old-job/original.jpg")
    assert await storage.exists("jobs/fresh-job/original.jpg")


def test_no_phi_in_logs(
    test_settings: Settings,
    fake_extractor: FakeExtractor,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    app = create_app(settings_override=test_settings, extractor_override=fake_extractor)
    with TestClient(app) as client:
        res = client.post(
            "/api/jobs",
            files={"file": ("rx.jpg", make_image_bytes("JPEG"), "image/jpeg")},
        )
        job_id = res.json()["job_id"]
        client.get(f"/api/jobs/{job_id}")
        client.get(f"/api/jobs/{job_id}/download?format=pdf")

    full_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    sensitive_terms = (
        "Aarav Sharma",
        "Meera Nair",
        "Amoxicillin",
        "Montelukast",
        "Acute bronchitis",
    )
    for sensitive in sensitive_terms:
        assert sensitive not in full_logs


def test_custom_template_crud_upload_and_exports(
    test_settings: Settings,
    fake_extractor: FakeExtractor,
) -> None:
    app = create_app(settings_override=test_settings, extractor_override=fake_extractor)
    with TestClient(app) as client:
        default_res = client.get("/api/templates/custom")
        assert default_res.status_code == 200
        default_cfg = default_res.json()
        assert default_cfg["accent_color"] == "#0B7A75"
        assert len(default_cfg["sections"]) == 9

        logo_up = client.post(
            "/api/templates/custom/upload-image?kind=logo",
            files={"file": ("logo.png", make_image_bytes("PNG"), "image/png")},
        )
        assert logo_up.status_code == 200
        logo_url = logo_up.json()["data_url"]
        assert logo_url.startswith("data:image/png;base64,")

        banner_up = client.post(
            "/api/templates/custom/upload-image?kind=banner",
            files={"file": ("banner.jpg", make_image_bytes("JPEG"), "image/jpeg")},
        )
        assert banner_up.status_code == 200
        banner_url = banner_up.json()["data_url"]
        assert banner_url.startswith("data:image/jpeg;base64,")

        pdf_bad = client.post(
            "/api/templates/custom/upload-image?kind=logo",
            files={"file": ("bad.pdf", make_pdf_bytes(1), "application/pdf")},
        )
        assert pdf_bad.status_code == 415

        payload = {
            **default_cfg,
            "name": "Apex Pad",
            "clinic_title": "Apex Care Clinic",
            "subtitle": "Family Medicine",
            "logo_data_url": logo_url,
            "banner_data_url": banner_url,
            "medicines_style": "list",
            "accent_color": "#1D4ED8",
        }
        put_res = client.put("/api/templates/custom", json=payload)
        assert put_res.status_code == 200
        assert put_res.json()["clinic_title"] == "Apex Care Clinic"

        get_res = client.get("/api/templates/custom")
        assert get_res.status_code == 200
        assert get_res.json()["clinic_title"] == "Apex Care Clinic"
        assert get_res.json()["logo_data_url"] == logo_url

        up = client.post(
            "/api/jobs",
            files={"file": ("rx.jpg", make_image_bytes("JPEG"), "image/jpeg")},
        )
        assert up.status_code == 202
        job_id = up.json()["job_id"]

        preview = client.get(f"/api/jobs/{job_id}/preview?template=custom")
        assert preview.status_code == 200
        assert "Apex Care Clinic" in preview.text
        assert logo_url in preview.text

        pdf_res = client.get(f"/api/jobs/{job_id}/download?format=pdf&template=custom")
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF")

        docx_res = client.get(f"/api/jobs/{job_id}/download?format=docx&template=custom")
        assert docx_res.status_code == 200
        parsed = Document(BytesIO(docx_res.content))
        assert len(parsed.inline_shapes) >= 1

        jpg_res = client.get(f"/api/jobs/{job_id}/download?format=jpg&template=custom")
        assert jpg_res.status_code == 200
        with Image.open(BytesIO(jpg_res.content)) as img:
            assert img.format == "JPEG"

        del_res = client.delete("/api/templates/custom")
        assert del_res.status_code == 200
        assert del_res.json()["clinic_title"] is None
        assert del_res.json()["accent_color"] == "#0B7A75"


def test_saved_custom_template_library_crud_and_reuse(
    test_settings: Settings,
    fake_extractor: FakeExtractor,
) -> None:
    app = create_app(settings_override=test_settings, extractor_override=fake_extractor)
    with TestClient(app) as client:
        assert client.get("/api/templates/custom/saved").json() == []
        default_cfg = client.get("/api/templates/custom").json()

        tpl1_res = client.post(
            "/api/templates/custom/saved",
            json={**default_cfg, "name": "Cardio Pad", "clinic_title": "Heart Care Clinic"},
        )
        assert tpl1_res.status_code == 201
        tpl1_id = tpl1_res.json()["id"]

        tpl2_res = client.post(
            "/api/templates/custom/saved",
            json={**default_cfg, "name": "Dental Pad", "clinic_title": "White Tusk Dental"},
        )
        assert tpl2_res.status_code == 201
        tpl2_id = tpl2_res.json()["id"]

        listed = client.get("/api/templates/custom/saved")
        assert listed.status_code == 200
        names = {item["config"]["name"] for item in listed.json()}
        assert names == {"Cardio Pad", "Dental Pad"}

        upd = client.put(
            f"/api/templates/custom/saved/{tpl1_id}",
            json={
                **default_cfg,
                "name": "Cardio Pad v2",
                "clinic_title": "Heart Care Center",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["config"]["clinic_title"] == "Heart Care Center"

        up = client.post(
            "/api/jobs",
            files={"file": ("rx.jpg", make_image_bytes("JPEG"), "image/jpeg")},
        )
        assert up.status_code == 202
        job_id = up.json()["job_id"]

        bad_patch = client.patch(
            f"/api/jobs/{job_id}",
            json={"template": "custom", "custom_template_id": "missing-id"},
        )
        assert bad_patch.status_code == 404

        ok_patch = client.patch(
            f"/api/jobs/{job_id}",
            json={"template": "custom", "custom_template_id": tpl1_id},
        )
        assert ok_patch.status_code == 200
        assert ok_patch.json()["custom_template_id"] == tpl1_id

        prev1 = client.get(f"/api/jobs/{job_id}/preview")
        assert prev1.status_code == 200
        assert "Heart Care Center" in prev1.text

        prev2 = client.get(
            f"/api/jobs/{job_id}/preview?template=custom&custom_template_id={tpl2_id}"
        )
        assert prev2.status_code == 200
        assert "White Tusk Dental" in prev2.text

        dl2 = client.get(
            f"/api/jobs/{job_id}/download?format=pdf&template=custom&custom_template_id={tpl2_id}"
        )
        assert dl2.status_code == 200
        assert dl2.content.startswith(b"%PDF")

        del1 = client.delete(f"/api/templates/custom/saved/{tpl1_id}")
        assert del1.status_code == 200
        assert client.get(f"/api/templates/custom/saved/{tpl1_id}").status_code == 404
        assert client.get(f"/api/jobs/{job_id}").json()["custom_template_id"] is None
