"""PaddleOCR (PP-OCRv6 via ONNX Runtime / RapidOCR) local text extractor."""

import asyncio
import importlib.util
import threading
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from app.extractors.base import ExtractionError
from app.schemas import DocumentBlock, Prescription
from app.services.ocr_parser import ClassifiedLine, classify_ocr_lines

_ENGINE_LOCK = threading.Lock()
_ENGINE: Any | None = None


@dataclass(slots=True)
class OcrSpan:
    """Single detected text box with coordinates and confidence score."""

    text: str
    score: float
    x_min: float
    x_max: float
    y_min: float
    y_max: float

    @property
    def y_center(self) -> float:
        return (self.y_min + self.y_max) * 0.5

    @property
    def height(self) -> float:
        return max(1.0, self.y_max - self.y_min)


def is_paddleocr_available() -> bool:
    """Return True if rapidocr (ONNX PaddleOCR runtime) is installed."""
    return importlib.util.find_spec("rapidocr") is not None


def _get_engine() -> Any:
    """Lazily initialize and cache the RapidOCR engine for fast repeated inference."""
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is not None:
            return _ENGINE
        try:
            from rapidocr import RapidOCR
        except ImportError as exc:
            raise ExtractionError(
                "PaddleOCR runtime (rapidocr) is not installed. Run: pip install rapidocr"
            ) from exc
        _ENGINE = RapidOCR()
        return _ENGINE


def _auto_crop_paper(bgr: np.ndarray) -> np.ndarray:
    """Crop away dark/desk background when a clear bright paper sheet is detected."""
    height, width = bgr.shape[:2]
    if min(height, width) < 120:
        return bgr
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (7, 7), 0)
    _, thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return bgr
    largest = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(largest)
    if 0.25 * height * width <= area <= 0.94 * height * width:
        x, y, cw, ch = cv2.boundingRect(largest)
        pad = 12
        return bgr[
            max(0, y - pad) : min(height, y + ch + pad),
            max(0, x - pad) : min(width, x + cw + pad),
        ]
    return bgr


def enhance_image_for_ocr(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Prepare preprocessed image for OCR: paper auto-crop + clean grayscale.

    Avoids double-applying CLAHE/unsharp on top of preprocess.py so faint cursive strokes stay intact.
    Returns (bgr_3ch_for_ocr, gray_1ch_for_geometry).
    """
    cropped = _auto_crop_paper(bgr)
    gray = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), gray


def _detect_graphical_dosage(
    gray: np.ndarray,
    y_min: float,
    y_max: float,
    x_start: float,
) -> str | None:
    """Experimental OpenCV detector for hand-drawn |—o—| / |—|—| Morning-Afternoon-Night marks.

    Looks to the right of a medicine line for a horizontal bar with 3 markers:
    a tall vertical stroke -> '1', a shorter/hollow circle -> '0'.
    Returns normalized 'X-Y-Z' only when confident enough, else None.
    """
    h, w = gray.shape[:2]
    row_h = max(16.0, y_max - y_min)
    pad_y = max(4.0, row_h * 0.35)
    y0 = max(0, int(y_min - pad_y))
    y1 = min(h, int(y_max + pad_y))
    x0 = max(0, int(x_start + 8))
    x1 = min(w, int(w * 0.94))
    if x1 - x0 < 50 or y1 - y0 < 14:
        return None

    strip = gray[y0:y1, x0:x1]
    ink = cv2.adaptiveThreshold(
        strip,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        15,
        9,
    )
    sh, sw = ink.shape
    ink_ratio = float(np.count_nonzero(ink)) / float(sh * sw)
    if ink_ratio < 0.015 or ink_ratio > 0.35:
        return None

    # Find horizontal span containing the drawn dash/bar.
    col_sums = ink.sum(axis=0) / 255.0
    active_cols = np.where(col_sums >= 2.0)[0]
    if active_cols.size < 25:
        return None
    bx0, bx1 = int(active_cols[0]), int(active_cols[-1])
    span_w = bx1 - bx0
    if span_w < 30 or span_w > sw * 0.92:
        return None

    # Check 3 stations (left, center, right) for tall vertical stroke (1) vs hollow/short circle (0).
    station_w = max(8, span_w // 5)
    centers = [bx0 + station_w // 2, (bx0 + bx1) // 2, bx1 - station_w // 2]
    digits: list[str] = []
    for cx in centers:
        sx0 = max(0, cx - station_w // 2)
        sx1 = min(sw, cx + station_w // 2)
        roi = ink[:, sx0:sx1]
        if roi.size == 0:
            return None
        ys, _ = np.where(roi > 0)
        if ys.size < 4:
            return None
        vertical_span = float(ys.max() - ys.min() + 1) / float(sh)
        # Check for an enclosed white hole inside a drawn 'o' / '0'.
        contours, hierarchy = cv2.findContours(roi, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        has_hole = False
        if hierarchy is not None:
            for idx, hier in enumerate(hierarchy[0]):
                if hier[3] != -1 and cv2.contourArea(contours[idx]) >= 6.0:
                    has_hole = True
                    break
        if has_hole:
            digits.append("0")
        elif vertical_span >= 0.38:
            digits.append("1")
        else:
            digits.append("0")

    pattern = "-".join(digits)
    return pattern if pattern != "0-0-0" else None


def _parse_spans(output: Any) -> list[OcrSpan]:
    """Convert RapidOCROutput into normalized OcrSpan records."""
    boxes = getattr(output, "boxes", None)
    txts = getattr(output, "txts", None)
    scores = getattr(output, "scores", None)
    if boxes is None or txts is None:
        return []

    spans: list[OcrSpan] = []
    for idx, raw_text in enumerate(txts):
        text = str(raw_text).strip()
        if not text:
            continue
        box = np.asarray(boxes[idx], dtype=float)
        if box.ndim != 2 or box.shape[1] < 2:
            continue
        score = float(scores[idx]) if scores is not None and idx < len(scores) else 0.0
        xs = box[:, 0]
        ys = box[:, 1]
        spans.append(
            OcrSpan(
                text=text,
                score=score,
                x_min=float(xs.min()),
                x_max=float(xs.max()),
                y_min=float(ys.min()),
                y_max=float(ys.max()),
            )
        )
    return spans


def _infer_alignment(
    row: list[OcrSpan],
    image_width: int,
) -> str:
    """Estimate left/center/right alignment for a visual row."""
    if image_width <= 0 or not row:
        return "left"
    left_margin = min(s.x_min for s in row) / image_width
    right_margin = (image_width - max(s.x_max for s in row)) / image_width
    row_width_ratio = (max(s.x_max for s in row) - min(s.x_min for s in row)) / image_width

    if row_width_ratio < 0.72:
        if left_margin >= 0.45 and right_margin <= 0.25:
            return "right"
        if left_margin >= 0.14 and right_margin >= 0.14 and abs(left_margin - right_margin) <= 0.14:
            return "center"
    return "left"


def build_prescription_from_ocr(
    spans: list[OcrSpan],
    image_width: int,
    min_confidence: float = 0.5,
    gray_image: np.ndarray | None = None,
) -> Prescription:
    """Group OCR spans into reading-order lines and build a validated Prescription."""
    if not spans:
        return Prescription(
            raw_transcription="",
            document_blocks=[],
            legibility="low",
            unreadable_notes=["No readable text detected by PaddleOCR."],
        )

    sorted_spans = sorted(spans, key=lambda s: (s.y_center, s.x_min))

    rows: list[list[OcrSpan]] = []
    row_meta: list[tuple[float, float]] = []  # (avg_y_center, avg_height)

    for span in sorted_spans:
        placed = False
        for row_idx in range(len(rows) - 1, -1, -1):
            avg_y, avg_h = row_meta[row_idx]
            tolerance = 0.6 * min(span.height, avg_h)
            if abs(span.y_center - avg_y) <= tolerance:
                rows[row_idx].append(span)
                r = rows[row_idx]
                row_meta[row_idx] = (
                    sum(s.y_center for s in r) / len(r),
                    sum(s.height for s in r) / len(r),
                )
                placed = True
                break
        if not placed:
            rows.append([span])
            row_meta.append((span.y_center, span.height))

    lines: list[str] = []
    classified_lines: list[ClassifiedLine] = []
    blocks: list[DocumentBlock] = []
    low_conf_notes: list[str] = []

    for row in rows:
        row.sort(key=lambda s: s.x_min)
        line_text = "  ".join(s.text for s in row)
        lines.append(line_text)
        classified_lines.append(
            ClassifiedLine(
                text=line_text,
                min_score=min(s.score for s in row),
                avg_score=sum(s.score for s in row) / len(row),
            )
        )
        align = _infer_alignment(row, image_width)
        blocks.append(DocumentBlock(text=line_text, align=align, size="md"))
        for span in row:
            if span.score < min_confidence:
                low_conf_notes.append(f'Low confidence ({span.score:.2f}): "{span.text}"')

    avg_score = sum(s.score for s in spans) / len(spans)
    if avg_score >= 0.85:
        legibility = "high"
    elif avg_score >= 0.65:
        legibility = "medium"
    else:
        legibility = "low"

    base_rx = Prescription(
        raw_transcription="\n".join(lines),
        document_blocks=blocks,
        legibility=legibility,
        confidence_score=round(float(avg_score), 3),
        unreadable_notes=low_conf_notes[:12],
    )
    rx = classify_ocr_lines(classified_lines, base_rx)

    # Experimental OpenCV pass: try to detect drawn |—o—| / |—|—| marks to the right of meds
    # that did not already have a text-parsed frequency.
    if gray_image is not None and rx.medicines:
        for med in rx.medicines:
            if med.frequency or not med.name:
                continue
            name_key = med.name.split()[0].lower()
            if len(name_key) < 3:
                continue
            for row in rows:
                joined = " ".join(s.text for s in row).lower()
                if name_key in joined:
                    detected = _detect_graphical_dosage(
                        gray_image,
                        y_min=min(s.y_min for s in row),
                        y_max=max(s.y_max for s in row),
                        x_start=max(s.x_max for s in row),
                    )
                    if detected:
                        med.frequency = detected
                        med.uncertain = True
                    break
    return rx


class PaddleOcrExtractor:
    """Extract verbatim text from prescription images using PaddleOCR PP-OCRv6 (ONNX)."""

    backend_name = "paddleocr"
    model_name = "PP-OCRv6 (ONNX)"

    def __init__(self, min_confidence: float = 0.5) -> None:
        self.min_confidence = min_confidence

    def _run_sync(self, image_bytes: bytes) -> Prescription:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if image is None:
            raise ExtractionError("PaddleOCR could not decode image bytes.")

        enhanced_bgr, enhanced_gray = enhance_image_for_ocr(image)

        engine = _get_engine()
        try:
            output = engine(enhanced_bgr)
        except Exception as exc:
            raise ExtractionError(f"PaddleOCR failed ({type(exc).__name__})") from exc

        spans = _parse_spans(output)
        return build_prescription_from_ocr(
            spans,
            image_width=int(enhanced_bgr.shape[1]),
            min_confidence=self.min_confidence,
            gray_image=enhanced_gray,
        )

    async def extract(self, image_bytes: bytes) -> Prescription:
        """Run local PaddleOCR extraction on a worker thread."""
        return await asyncio.to_thread(self._run_sync, image_bytes)
