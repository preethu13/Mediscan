"""Image preprocessing (OpenCV) and PDF rasterization (PyMuPDF)."""

from io import BytesIO

import cv2
import numpy as np
import pymupdf
from PIL import Image, ImageOps, UnidentifiedImageError

from app.services.validation import MAX_PDF_PAGES


class PreprocessingError(Exception):
    """Raised when an image or PDF cannot be preprocessed."""


def rasterize_pdf(
    pdf_bytes: bytes,
    max_pages: int = MAX_PDF_PAGES,
    dpi: int = 200,
) -> list[bytes]:
    """Rasterize the first N pages of a PDF into JPEG byte buffers."""
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise PreprocessingError("Failed to open PDF for rasterization") from exc

    pages: list[bytes] = []
    try:
        zoom = dpi / 72.0
        matrix = pymupdf.Matrix(zoom, zoom)
        count = min(doc.page_count, max_pages)
        if count < 1:
            raise PreprocessingError("PDF contains zero pages")
        for idx in range(count):
            page = doc.load_page(idx)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            pages.append(pix.tobytes("jpeg", jpg_quality=92))
    finally:
        doc.close()
    return pages


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate skew angle in degrees using near-horizontal Hough lines."""
    height, width = gray.shape[:2]
    if min(height, width) < 64:
        return 0.0

    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150, apertureSize=3)
    min_line_len = max(30, width // 8)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180.0,
        threshold=60,
        minLineLength=min_line_len,
        maxLineGap=20,
    )
    if lines is None or len(lines) == 0:
        return 0.0

    angles: list[float] = []
    for line in lines:
        coords = np.asarray(line).reshape(-1)
        if len(coords) < 4:
            continue
        x1, y1, x2, y2 = (int(coords[0]), int(coords[1]), int(coords[2]), int(coords[3]))
        dx = x2 - x1
        dy = y2 - y1
        if dx == 0:
            continue
        angle_deg = float(np.degrees(np.arctan2(dy, dx)))
        if abs(angle_deg) <= 20.0:
            angles.append(angle_deg)

    if len(angles) < 3:
        return 0.0
    return float(np.median(angles))


def _rotate_image(bgr: np.ndarray, angle_deg: float) -> np.ndarray:
    """Rotate image around center to correct skew without clipping edges harshly."""
    height, width = bgr.shape[:2]
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    return cv2.warpAffine(
        bgr,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def preprocess_image(image_bytes: bytes, max_edge: int = 1280) -> bytes:
    """Decode, EXIF-orient, downscale, denoise, CLAHE-enhance, and optionally deskew.

    Never binarizes the output so vision-language models retain natural contrast.
    """
    if not image_bytes:
        raise PreprocessingError("Image payload is empty")

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            img.load()
            oriented = ImageOps.exif_transpose(img)
            if oriented.mode in ("RGBA", "LA", "PA"):
                canvas = Image.new("RGB", oriented.size, (255, 255, 255))
                canvas.paste(oriented.convert("RGB"), mask=oriented.split()[-1])
                rgb_img = canvas
            elif oriented.mode != "RGB":
                rgb_img = oriented.convert("RGB")
            else:
                rgb_img = oriented
            rgb_arr = np.asarray(rgb_img, dtype=np.uint8)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise PreprocessingError("Corrupt or unsupported image data") from exc

    bgr = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2BGR)
    height, width = bgr.shape[:2]
    if height < 1 or width < 1:
        raise PreprocessingError("Image has zero dimensions")

    longest = max(height, width)
    if max_edge > 0 and longest > max_edge:
        scale = max_edge / float(longest)
        new_w = max(1, int(round(width * scale)))
        new_h = max(1, int(round(height * scale)))
        bgr = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)

    # Grayscale only used for skew angle detection
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # Light denoise preserving handwriting strokes
    if min(bgr.shape[:2]) >= 16:
        bgr = cv2.bilateralFilter(bgr, d=5, sigmaColor=25, sigmaSpace=25)

    # CLAHE contrast enhancement on luminance channel
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_chan)
    bgr = cv2.cvtColor(cv2.merge((l_enhanced, a_chan, b_chan)), cv2.COLOR_LAB2BGR)

    # Optional deskew when detected angle is between 1 and 15 degrees
    skew_angle = _estimate_skew_angle(gray)
    if 1.0 <= abs(skew_angle) <= 15.0:
        bgr = _rotate_image(bgr, skew_angle)

    success, encoded = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not success:
        raise PreprocessingError("Failed to encode preprocessed image")
    return encoded.tobytes()
