"""PDF prescription renderer using WeasyPrint with PyMuPDF Story fallback."""

import logging
from io import BytesIO

import pymupdf

from app.render.html import render_prescription_html
from app.schemas import CustomTemplateConfig, Prescription, TemplateName

logger = logging.getLogger("rx_digitizer.render.pdf")


def _render_with_pymupdf_fallback(html_str: str) -> bytes:
    """Render HTML to A4 PDF using PyMuPDF Story when WeasyPrint native libs are missing."""
    buf = BytesIO()
    story = pymupdf.Story(html=html_str)
    writer = pymupdf.DocumentWriter(buf)
    mediabox = pymupdf.paper_rect("a4")
    margin = 42.5  # ~15 mm in points
    where = mediabox + (margin, margin, -margin, -margin)
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device, pymupdf.Identity)
        writer.end_page()
    writer.close()
    return buf.getvalue()


def render_prescription_pdf(
    prescription: Prescription,
    template: TemplateName = "classic",
    custom_config: CustomTemplateConfig | None = None,
) -> bytes:
    """Render a Prescription to A4 PDF bytes via WeasyPrint (or PyMuPDF fallback)."""
    html_str = render_prescription_html(
        prescription,
        template=template,
        for_preview=False,
        custom_config=custom_config,
    )
    try:
        from weasyprint import HTML

        pdf_bytes = HTML(string=html_str).write_pdf()
        if pdf_bytes is None:
            raise RuntimeError("WeasyPrint returned empty PDF output")
        return pdf_bytes
    except OSError as exc:
        logger.warning(
            "weasyprint_unavailable_using_fallback error_type=%s",
            type(exc).__name__,
        )
        return _render_with_pymupdf_fallback(html_str)
