"""Tests for HTML, PDF, DOCX, and JPEG renderers across both templates."""

import base64
from io import BytesIO

import pymupdf
import pytest
from docx import Document
from PIL import Image

from app.render.docx import render_prescription_docx
from app.render.html import (
    DISCLAIMER_TEXT,
    build_plain_body_lines,
    format_med_dose,
    format_med_title,
    render_prescription_html,
)
from app.render.image import render_prescription_jpeg
from app.render.pdf import render_prescription_pdf
from app.schemas import (
    CustomSectionConfig,
    CustomTemplateConfig,
    Doctor,
    DocumentBlock,
    Medicine,
    Patient,
    Prescription,
    TemplateName,
)


def _build_15_med_prescription() -> Prescription:
    meds = [
        Medicine(
            name=f"Medication {i}",
            strength=f"{100 * i} mg",
            form="Tablet",
            dose="1 tablet",
            frequency="twice daily (BD)",
            duration="5 days",
            route="Oral",
            instructions="After food",
            uncertain=(i % 4 == 0),
        )
        for i in range(1, 16)
    ]
    return Prescription(
        date="2026-12-17",
        raw_header=["Sunrise Polyclinic", "Indiranagar, Bengaluru"],
        patient=Patient(name="Riya Verma", age="29 yrs", sex="F", weight="58 kg", id_no="IP-42"),
        doctor=Doctor(
            name="Dr. Vikram Rao",
            qualification="MBBS, DNB",
            registration_no="DMC-98112",
            clinic="Sunrise Polyclinic",
            address="Indiranagar, Bengaluru",
            phone="+91-98000-00099",
        ),
        clinical_findings=["C/o: sore throat", "O/E - BP 118/78"],
        diagnosis="Upper respiratory tract infection",
        medicines=meds,
        investigations=["CBC", "CRP"],
        advice="Drink warm water and avoid cold beverages.",
        follow_up="Review after 5 days.",
        raw_transcription="C/o: sore throat\nO/E - BP 118/78\nAdv:\nMedication 1..15",
        legibility="high",
        unreadable_notes=["Note at bottom partially cropped"],
    )


@pytest.mark.parametrize("template", ["plain", "classic", "modern", "custom"])
@pytest.mark.parametrize("rx_factory", [Prescription, _build_15_med_prescription])
def test_render_all_formats_empty_and_15_meds(
    template: TemplateName,
    rx_factory: object,
) -> None:
    rx: Prescription = rx_factory()  # type: ignore[operator]

    html_preview = render_prescription_html(rx, template=template, for_preview=True)
    html_export = render_prescription_html(rx, template=template, for_preview=False)
    assert DISCLAIMER_TEXT in html_preview
    assert DISCLAIMER_TEXT in html_export

    if rx.medicines:
        assert "uncertain-preview" in html_preview
        assert "uncertain-preview" not in html_export
        assert "(verify)" in html_export

    pdf_bytes = render_prescription_pdf(rx, template=template)
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert doc.page_count >= 1
    finally:
        doc.close()

    docx_bytes = render_prescription_docx(rx, template=template)
    parsed_docx = Document(BytesIO(docx_bytes))
    assert len(parsed_docx.paragraphs) >= 1

    jpg_bytes = render_prescription_jpeg(rx, template=template)
    with Image.open(BytesIO(jpg_bytes)) as img:
        assert img.format == "JPEG"
        assert img.width > 100
        assert img.height > 100


def test_format_med_deduplicates_tokens() -> None:
    dextrose = Medicine(name="5% Dextrose", strength="5%", dose="iv", form=None)
    assert format_med_title(dextrose) == "5% Dextrose"
    assert format_med_dose(dextrose) == "iv"

    ors = Medicine(name="ORS", strength=None, dose="2 sachets", form="sachets")
    assert format_med_title(ors) == "ORS"
    assert format_med_dose(ors) == "2 sachets"


def test_document_blocks_alignment_and_deduplication() -> None:
    rx = Prescription(
        date="22/12/22",
        raw_header=["Adichunchanagiri University", "Hospital & Research Centre"],
        patient=Patient(name="Vivek. S.", age="19", sex="M", id_no="10193"),
        raw_transcription="Name Vivek. S. (19/M)\nUHID/IP No. 10193\nRx\nC/o : giddiness",
        document_blocks=[
            DocumentBlock(text="22/12/22", align="right", size="sm"),
            DocumentBlock(text="Adichunchanagiri University", align="center", size="sm"),
            DocumentBlock(
                text="Adichunchanagiri Institute of Medical Sciences",
                align="center",
                size="lg",
                bold=True,
            ),
            DocumentBlock(text="Name: Vivek. S. (19/M)", align="left", size="md"),
            DocumentBlock(text="O/E - BP - 110/70", align="left", size="md", indent=1),
        ],
    )

    body_lines = build_plain_body_lines(rx)
    assert body_lines == ["C/o : giddiness"]

    html = render_prescription_html(rx, template="plain", for_preview=True)
    assert "align-center size-lg weight-bold" in html
    assert "align-right size-sm" in html
    assert "indent-1" in html
    # No duplicate patient strip when document_blocks is used
    assert html.count("Vivek. S.") == 1
    # No Jinja indentation whitespace inside .doc-flow
    assert '"><div class="doc-line' in html

    pdf_bytes = render_prescription_pdf(rx, template="plain")
    assert len(pdf_bytes) > 500
    docx_bytes = render_prescription_docx(rx, template="plain")
    parsed = Document(BytesIO(docx_bytes))
    assert any(
        "Adichunchanagiri Institute of Medical Sciences" in p.text for p in parsed.paragraphs
    )

    # Custom id_label is preserved in Classic/Modern/fallback instead of hardcoded "UHID/ID"
    fallback_rx = Prescription(patient=Patient(id_label="UHID/IP No.", id_no="10193"))
    classic_html = render_prescription_html(fallback_rx, template="classic", for_preview=True)
    assert "UHID/IP No.:" in classic_html
    assert "UHID/ID:" not in classic_html


def test_document_blocks_group_braces() -> None:
    rx = Prescription(
        document_blocks=[
            DocumentBlock(text="Rx", align="left", size="lg", bold=True),
            DocumentBlock(text="Tab. Augmentin 625mg", group="after meals"),
            DocumentBlock(text="1 - 0 - 1 x 5days", indent=1, group="after meals"),
            DocumentBlock(text="Tab. Enzoflam", group="after meals"),
            DocumentBlock(text="1 - 0 - 1 x 5days", indent=1, group="after meals"),
            DocumentBlock(text="Tab. Pan D 40mg", group="before meals"),
            DocumentBlock(text="1 - 0 - 0 x 5days", indent=1, group="before meals"),
            DocumentBlock(text="Adv: Hexigel gum paint", bold=True),
        ]
    )
    html = render_prescription_html(rx, template="plain", for_preview=True)
    assert 'class="rx-group"' in html
    assert "after meals" in html
    assert "before meals" in html
    assert html.index("after meals") < html.index("Tab. Augmentin 625mg")
    assert html.index("before meals") < html.index("Tab. Pan D 40mg")

    pdf_bytes = render_prescription_pdf(rx, template="plain")
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert doc.page_count >= 1
    finally:
        doc.close()

    docx_bytes = render_prescription_docx(rx, template="plain")
    parsed = Document(BytesIO(docx_bytes))
    assert len(parsed.tables) == 2
    assert "after meals" in parsed.tables[0].rows[0].cells[0].text
    assert "{" in parsed.tables[0].rows[0].cells[1].text
    assert "Tab. Augmentin 625mg" in parsed.tables[0].rows[0].cells[2].text
    assert "before meals" in parsed.tables[1].rows[0].cells[0].text


def test_classic_and_modern_show_doctor_fields_alongside_raw_header() -> None:
    rx = Prescription(
        raw_header=["THE WHITE TUSK"],
        doctor=Doctor(name="Dr. Priya Mehta", qualification="MDS", phone="+91-99999-11111"),
    )
    for tpl in ("classic", "modern"):
        html = render_prescription_html(rx, template=tpl, for_preview=True)
        assert "THE WHITE TUSK" in html
        assert "Dr. Priya Mehta" in html
        assert "+91-99999-11111" in html
        docx_bytes = render_prescription_docx(rx, template=tpl)
        parsed = Document(BytesIO(docx_bytes))
        joined = "\n".join(p.text for p in parsed.paragraphs)
        assert "THE WHITE TUSK" in joined
        assert "Dr. Priya Mehta" in joined


def _make_png_data_url(color: tuple[int, int, int] = (11, 122, 117)) -> str:
    buf = BytesIO()
    Image.new("RGB", (48, 48), color=color).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def test_custom_template_logo_banner_reordering_and_hidden_sections() -> None:
    rx = _build_15_med_prescription()
    logo_url = _make_png_data_url((11, 122, 117))
    banner_url = _make_png_data_url((30, 64, 175))
    cfg = CustomTemplateConfig(
        name="Heart Centre Pad",
        clinic_title="City Heart Centre",
        subtitle="Cardiac & Metabolic Care",
        doctor_line="Dr. Kavita Sen, DM Cardiology",
        contact_line="Reg 9912 · +91-98765-43210",
        footer_note="Open Mon-Sat 9AM to 6PM",
        signature_text="Dr. Kavita Sen",
        logo_data_url=logo_url,
        banner_data_url=banner_url,
        header_align="split",
        logo_position="left",
        logo_size_px=72,
        accent_color="#7C3AED",
        font_family="serif",
        medicines_style="list",
        use_rx_header_fallback=False,
        sections=[
            CustomSectionConfig(id="header", label="Clinic Header", visible=True),
            CustomSectionConfig(id="diagnosis", label="Clinical Impressions", visible=True),
            CustomSectionConfig(id="medicines", label="Prescribed Drugs", visible=True),
            CustomSectionConfig(id="patient", label="Patient Info", visible=True),
            CustomSectionConfig(id="advice", label="Advice", visible=False),
            CustomSectionConfig(id="signature", label="Signature", visible=True),
        ],
    )

    html = render_prescription_html(rx, template="custom", for_preview=True, custom_config=cfg)
    assert "City Heart Centre" in html
    assert "Cardiac &amp; Metabolic Care" in html
    assert "Dr. Kavita Sen, DM Cardiology" in html
    assert "Open Mon-Sat 9AM to 6PM" in html
    assert banner_url in html
    assert logo_url in html
    assert "#7C3AED" in html
    assert html.index("Clinical Impressions") < html.index("Prescribed Drugs")
    assert "Drink warm water and avoid cold beverages." not in html

    pdf_bytes = render_prescription_pdf(rx, template="custom", custom_config=cfg)
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert doc.page_count >= 1
        assert len(doc.load_page(0).get_images()) >= 2
    finally:
        doc.close()

    docx_bytes = render_prescription_docx(rx, template="custom", custom_config=cfg)
    parsed = Document(BytesIO(docx_bytes))
    all_text = "\n".join(p.text for p in parsed.paragraphs)
    table_text = "\n".join(
        cell.text for tbl in parsed.tables for row in tbl.rows for cell in row.cells
    )
    assert "City Heart Centre" in table_text
    assert "Clinical Impressions:" in all_text
    assert "PRESCRIBED DRUGS" in all_text
    assert all_text.index("Clinical Impressions:") < all_text.index("PRESCRIBED DRUGS")
    assert "Open Mon-Sat 9AM to 6PM" in all_text
    assert "Dr. Kavita Sen" in all_text
    assert "Drink warm water and avoid cold beverages." not in all_text
    assert len(parsed.inline_shapes) >= 1

    jpg_bytes = render_prescription_jpeg(rx, template="custom", custom_config=cfg)
    with Image.open(BytesIO(jpg_bytes)) as img:
        assert img.format == "JPEG"
        assert img.width > 100
