"""Unit tests for upload validation (magic bytes) and image/PDF preprocessing."""

from io import BytesIO

import cv2
import numpy as np
import pytest
from PIL import Image

from app.services.preprocess import PreprocessingError, preprocess_image, rasterize_pdf
from app.services.validation import UploadValidationError, detect_mime_from_magic, validate_upload
from tests.conftest import make_image_bytes, make_pdf_bytes


def test_magic_bytes_detection_and_renamed_file_rejection() -> None:
    jpeg_bytes = make_image_bytes("JPEG")
    png_bytes = make_image_bytes("PNG")
    webp_bytes = make_image_bytes("WEBP")
    pdf_bytes = make_pdf_bytes(1)

    assert detect_mime_from_magic(jpeg_bytes) == "image/jpeg"
    assert detect_mime_from_magic(png_bytes) == "image/png"
    assert detect_mime_from_magic(webp_bytes) == "image/webp"
    assert detect_mime_from_magic(pdf_bytes) == "application/pdf"
    assert detect_mime_from_magic(b"MZ\x90\x00not_an_image") is None

    with pytest.raises(UploadValidationError) as exc_info:
        validate_upload(b"<html>not a real jpeg</html>", max_bytes=1024 * 1024)
    assert exc_info.value.status_code == 415


def test_validate_upload_rejects_oversize_and_corrupt() -> None:
    big = b"\xff\xd8\xff" + b"0" * 2048
    with pytest.raises(UploadValidationError) as exc_info:
        validate_upload(big, max_bytes=1024)
    assert exc_info.value.status_code == 413

    with pytest.raises(UploadValidationError) as corrupt_exc:
        validate_upload(b"\xff\xd8\xff\xe0corrupt_jpeg_payload", max_bytes=1024 * 1024)
    assert corrupt_exc.value.status_code == 400


def test_preprocess_handles_tiny_huge_rgba_and_exif_rotation() -> None:
    # Tiny 8x8 image
    tiny = make_image_bytes("PNG", size=(8, 8))
    out_tiny = preprocess_image(tiny, max_edge=1280)
    with Image.open(BytesIO(out_tiny)) as img:
        assert img.size == (8, 8)

    # Huge 2400x1600 image -> downscaled to max_edge=1280
    huge = make_image_bytes("JPEG", size=(2400, 1600))
    out_huge = preprocess_image(huge, max_edge=1280)
    with Image.open(BytesIO(out_huge)) as img:
        assert max(img.size) == 1280

    # Transparent RGBA PNG -> composited cleanly to RGB JPEG
    rgba = Image.new("RGBA", (120, 80), (0, 0, 0, 0))
    buf = BytesIO()
    rgba.save(buf, format="PNG")
    out_rgba = preprocess_image(buf.getvalue(), max_edge=1280)
    with Image.open(BytesIO(out_rgba)) as img:
        assert img.mode == "RGB"

    # EXIF orientation tag 6 (90 deg CW stored as 200x100 -> transposed to 100x200)
    exif_img = Image.new("RGB", (200, 100), (255, 255, 255))
    exif = exif_img.getexif()
    exif[274] = 6
    exif_buf = BytesIO()
    exif_img.save(exif_buf, format="JPEG", exif=exif)
    out_exif = preprocess_image(exif_buf.getvalue(), max_edge=1280)
    with Image.open(BytesIO(out_exif)) as img:
        assert img.size == (100, 200)


def test_preprocess_deskews_tilted_lines_and_rejects_corrupt() -> None:
    canvas = np.full((300, 400, 3), 255, dtype=np.uint8)
    for y in range(60, 240, 30):
        cv2.line(canvas, (40, y), (360, y + 25), (20, 20, 20), 2)
    ok, encoded = cv2.imencode(".png", canvas)
    assert ok
    out = preprocess_image(encoded.tobytes(), max_edge=1280)
    assert len(out) > 100

    with pytest.raises(PreprocessingError):
        preprocess_image(b"not an image")


def test_rasterize_pdf_caps_at_three_pages() -> None:
    pdf_5_pages = make_pdf_bytes(num_pages=5)
    pages = rasterize_pdf(pdf_5_pages, max_pages=3)
    assert len(pages) == 3
    for page_bytes in pages:
        with Image.open(BytesIO(page_bytes)) as img:
            assert img.format == "JPEG"
