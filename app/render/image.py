"""JPEG prescription renderer using PyMuPDF from the generated PDF."""

import pymupdf

from app.render.pdf import render_prescription_pdf
from app.schemas import Prescription, TemplateName


def render_prescription_jpeg(
    prescription: Prescription,
    template: TemplateName = "classic",
    dpi: int = 150,
    quality: int = 90,
) -> bytes:
    """Render page 1 of the prescription PDF to JPEG bytes."""
    pdf_bytes = render_prescription_pdf(prescription, template=template)
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        if doc.page_count < 1:
            raise RuntimeError("Generated PDF has zero pages")
        page = doc.load_page(0)
        zoom = dpi / 72.0
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("jpeg", jpg_quality=quality)
    finally:
        doc.close()
