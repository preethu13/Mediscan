"""Upload validation using magic bytes, size caps, and structural verification."""

from dataclasses import dataclass
from io import BytesIO

import pymupdf
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
}

MAX_PDF_PAGES = 3


class UploadValidationError(Exception):
    """Error raised when an uploaded file fails validation."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedUpload:
    """Result of validating and sanitizing an uploaded file."""

    mime: str
    sanitized_bytes: bytes
    extension: str
    page_count: int


def detect_mime_from_magic(data: bytes) -> str | None:
    """Detect supported MIME type solely from file magic bytes."""
    if len(data) < 5:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    return None


def _sanitize_image(data: bytes, mime: str) -> tuple[bytes, str]:
    """Decode and re-encode an image with Pillow to strip EXIF/metadata and verify integrity."""
    try:
        with Image.open(BytesIO(data)) as img:
            img.load()
            transposed = ImageOps.exif_transpose(img)
            if transposed.mode in ("RGBA", "LA", "PA"):
                background = Image.new("RGB", transposed.size, (255, 255, 255))
                alpha = transposed.split()[-1]
                background.paste(transposed.convert("RGB"), mask=alpha)
                clean_img = background
            elif transposed.mode != "RGB":
                clean_img = transposed.convert("RGB")
            else:
                clean_img = transposed

            out = BytesIO()
            if mime == "image/png":
                clean_img.save(out, format="PNG", optimize=True)
                return out.getvalue(), ".png"
            if mime == "image/webp":
                clean_img.save(out, format="WEBP", quality=92)
                return out.getvalue(), ".webp"
            clean_img.save(out, format="JPEG", quality=92)
            return out.getvalue(), ".jpg"
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise UploadValidationError(
            code="corrupt_image",
            message="The uploaded image file is corrupt or unreadable.",
            status_code=400,
        ) from exc


def validate_upload(data: bytes, max_bytes: int) -> ValidatedUpload:
    """Validate upload size, magic bytes, and structural integrity."""
    if not data:
        raise UploadValidationError(
            code="empty_file",
            message="The uploaded file is empty.",
            status_code=400,
        )

    if len(data) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise UploadValidationError(
            code="file_too_large",
            message=f"File exceeds the maximum allowed size of {max_mb} MB.",
            status_code=413,
        )

    mime = detect_mime_from_magic(data)
    if mime is None or mime not in ALLOWED_MIME_TYPES:
        raise UploadValidationError(
            code="unsupported_media_type",
            message="Unsupported file type. Please upload a JPEG, PNG, WEBP, or PDF file.",
            status_code=415,
        )

    if mime == "application/pdf":
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise UploadValidationError(
                code="corrupt_pdf",
                message="The uploaded PDF file is corrupt or unreadable.",
                status_code=400,
            ) from exc

        try:
            if doc.needs_pass:
                raise UploadValidationError(
                    code="encrypted_pdf",
                    message="Password-protected PDFs are not supported.",
                    status_code=400,
                )
            if doc.page_count < 1:
                raise UploadValidationError(
                    code="empty_pdf",
                    message="The uploaded PDF has no pages.",
                    status_code=400,
                )
            page_count = min(doc.page_count, MAX_PDF_PAGES)
        finally:
            doc.close()

        return ValidatedUpload(
            mime=mime,
            sanitized_bytes=data,
            extension=".pdf",
            page_count=page_count,
        )

    sanitized_bytes, ext = _sanitize_image(data, mime)
    return ValidatedUpload(
        mime=mime,
        sanitized_bytes=sanitized_bytes,
        extension=ext,
        page_count=1,
    )
