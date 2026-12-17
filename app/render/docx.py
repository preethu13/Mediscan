"""DOCX prescription renderer using python-docx."""

import base64
from io import BytesIO

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor
from PIL import Image

from app.render.html import (
    DISCLAIMER_TEXT,
    build_header_lines,
    build_plain_body_lines,
    build_plain_flow_items,
    build_structured_header,
    format_med_dose,
    format_med_title,
)
from app.schemas import CustomTemplateConfig, Prescription, TemplateName


def _set_cell_shading(cell: object, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()  # type: ignore[attr-defined]
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tc_pr.append(shd)


def _set_cell_margins(
    cell: object,
    top: int = 80,
    bottom: int = 80,
    left: int = 120,
    right: int = 120,
) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()  # type: ignore[attr-defined]
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _add_label_value(
    doc: Document,
    label: str,
    value: str,
    font_name: str,
    accent: RGBColor,
) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    r_label = p.add_run(f"{label}: ")
    r_label.bold = True
    r_label.font.name = font_name
    r_label.font.size = Pt(10)
    r_label.font.color.rgb = accent
    r_val = p.add_run(value)
    r_val.font.name = font_name
    r_val.font.size = Pt(10)


def _remove_table_borders(table: object) -> None:
    tbl_pr = table._tbl.tblPr  # type: ignore[attr-defined]
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        borders.append(el)
    tbl_pr.append(borders)


def _render_plain_docx(prescription: Prescription) -> bytes:
    """Render an unstyled, as-written DOCX matching the plain HTML template."""
    doc = Document()
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(15)
    section.bottom_margin = Mm(15)
    section.left_margin = Mm(15)
    section.right_margin = Mm(15)

    font_name = "Arial"
    muted = RGBColor(0x6B, 0x72, 0x80)
    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(10.5)

    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }
    size_map = {
        "xs": Pt(8.5),
        "sm": Pt(9.5),
        "md": Pt(10.5),
        "lg": Pt(13),
    }

    if prescription.document_blocks:
        flow_items = build_plain_flow_items(prescription)
        for item in flow_items:
            if item["type"] == "group":
                grouped_blocks = item["blocks"]
                tbl = doc.add_table(rows=1, cols=3)
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                _remove_table_borders(tbl)
                c_label, c_brace, c_lines = tbl.rows[0].cells
                c_label.width = Inches(1.1)
                c_brace.width = Inches(0.3)
                c_lines.width = Inches(5.3)
                for cell in (c_label, c_brace, c_lines):
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

                p_lbl = c_label.paragraphs[0]
                p_lbl.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                p_lbl.paragraph_format.space_after = Pt(0)
                r_lbl = p_lbl.add_run(str(item["label"]))
                r_lbl.bold = True
                r_lbl.font.name = font_name
                r_lbl.font.size = Pt(9.5)
                r_lbl.font.color.rgb = RGBColor(0x37, 0x41, 0x51)

                p_br = c_brace.paragraphs[0]
                p_br.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_br.paragraph_format.space_after = Pt(0)
                r_br = p_br.add_run("{")
                r_br.font.name = "Georgia"
                r_br.font.size = Pt(int(item["brace_pt"]))  # type: ignore[arg-type]
                r_br.font.color.rgb = RGBColor(0x37, 0x41, 0x51)

                for b_idx, blk in enumerate(grouped_blocks):  # type: ignore[arg-type]
                    p = c_lines.paragraphs[0] if b_idx == 0 else c_lines.add_paragraph()
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(2 if blk.text.strip() else 4)
                    p.alignment = align_map.get(blk.align, WD_ALIGN_PARAGRAPH.LEFT)
                    if blk.indent > 0:
                        p.paragraph_format.left_indent = Inches(blk.indent * 0.22)
                    if blk.text.strip():
                        run = p.add_run(blk.text)
                        run.font.name = font_name
                        run.font.size = size_map.get(blk.size, Pt(10.5))
                        run.bold = blk.bold
            else:
                blk = item["block"]
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(2 if blk.text.strip() else 6)  # type: ignore[attr-defined]
                p.alignment = align_map.get(blk.align, WD_ALIGN_PARAGRAPH.LEFT)  # type: ignore[attr-defined]
                if blk.indent > 0:  # type: ignore[attr-defined]
                    p.paragraph_format.left_indent = Inches(blk.indent * 0.25)  # type: ignore[attr-defined]
                if blk.text.strip():  # type: ignore[attr-defined]
                    run = p.add_run(blk.text)  # type: ignore[attr-defined]
                    run.font.name = font_name
                    run.font.size = size_map.get(blk.size, Pt(10.5))  # type: ignore[attr-defined]
                    run.bold = blk.bold  # type: ignore[attr-defined]
    else:
        header_lines = build_header_lines(prescription)
        for idx, line in enumerate(header_lines):
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            run = p.add_run(line)
            run.font.name = font_name
            run.font.size = Pt(11.5 if idx == 0 else 9.5)
            if idx == 0:
                run.bold = True

        if prescription.date:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(6)
            run = p.add_run(f"Date: {prescription.date}")
            run.font.name = font_name
            run.font.size = Pt(10)

        pat = prescription.patient
        pat_parts: list[str] = []
        if pat.name:
            pat_parts.append(f"Name: {pat.name}")
        if pat.age or pat.sex:
            age_sex = "/".join(p for p in (pat.age, pat.sex) if p)
            pat_parts.append(f"Age/Sex: {age_sex}")
        if pat.weight:
            pat_parts.append(f"Weight: {pat.weight}")
        if pat.id_no:
            pat_parts.append(f"{pat.id_label or 'ID No.'}: {pat.id_no}")
        if pat_parts:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(8)
            run = p.add_run("   |   ".join(pat_parts))
            run.font.name = font_name
            run.font.size = Pt(10)

        rx_p = doc.add_paragraph()
        rx_p.paragraph_format.space_before = Pt(4)
        rx_p.paragraph_format.space_after = Pt(4)
        rx_run = rx_p.add_run("℞")
        rx_run.bold = True
        rx_run.font.size = Pt(14)

        body_lines = build_plain_body_lines(prescription)
        if body_lines:
            for line in body_lines:
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(2)
                run = p.add_run(line)
                run.font.name = font_name
                run.font.size = Pt(10.5)
        else:
            p = doc.add_paragraph("No prescription text recorded.")
            p.runs[0].font.color.rgb = muted

    if prescription.unreadable_notes:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        run = p.add_run("Notes: " + "; ".join(prescription.unreadable_notes))
        run.font.name = font_name
        run.font.size = Pt(9)
        run.font.color.rgb = muted

    footer_p = section.footer.paragraphs[0]
    footer_run = footer_p.add_run(f"Generated by MediScan  •  {DISCLAIMER_TEXT}")
    footer_run.font.name = font_name
    footer_run.font.size = Pt(8)
    footer_run.font.color.rgb = muted

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _hex_to_rgb(hex_color: str) -> RGBColor:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return RGBColor(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
        except ValueError:
            pass
    return RGBColor(0x0B, 0x7A, 0x75)


def _decode_data_url_png(data_url: str | None) -> BytesIO | None:
    """Decode a PNG/JPEG/WEBP data URL into PNG bytes safe for python-docx."""
    if not data_url or "," not in data_url:
        return None
    try:
        _, b64_part = data_url.split(",", 1)
        raw = base64.b64decode(b64_part)
        with Image.open(BytesIO(raw)) as img:
            out = BytesIO()
            img.save(out, format="PNG")
            out.seek(0)
            return out
    except Exception:
        return None


def _render_custom_docx(prescription: Prescription, cfg: CustomTemplateConfig) -> bytes:
    """Render a Prescription into DOCX using the doctor's CustomTemplateConfig."""
    doc = Document()
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(14)
    section.bottom_margin = Mm(16)
    section.left_margin = Mm(15)
    section.right_margin = Mm(15)

    font_name = "Georgia" if cfg.font_family == "serif" else "Calibri"
    accent = _hex_to_rgb(cfg.accent_color)
    header_fill = cfg.accent_color.lstrip("#").upper()
    if len(header_fill) != 6:
        header_fill = "0B7A75"
    ink = RGBColor(0x0F, 0x17, 0x2A)
    muted = RGBColor(0x64, 0x74, 0x8B)
    white = RGBColor(0xFF, 0xFF, 0xFF)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(10.5)

    fallback = cfg.use_rx_header_fallback
    doc_info = prescription.doctor
    eff_clinic = (
        cfg.clinic_title
        or (doc_info.clinic if fallback else None)
        or (prescription.raw_header[0] if fallback and prescription.raw_header else None)
        or ""
    )
    eff_subtitle = (
        cfg.subtitle
        or (
            " | ".join(prescription.raw_header[1:])
            if fallback
            and not cfg.clinic_title
            and not doc_info.clinic
            and len(prescription.raw_header) > 1
            else ""
        )
    )
    eff_doctor = cfg.doctor_line or (
        f"{doc_info.name}, {doc_info.qualification}"
        if fallback and doc_info.name and doc_info.qualification
        else (doc_info.name if fallback and doc_info.name else "")
    )
    contact_parts: list[str] = []
    if fallback:
        if doc_info.address:
            contact_parts.append(doc_info.address)
        if doc_info.phone:
            contact_parts.append(doc_info.phone)
        if doc_info.registration_no:
            contact_parts.append(f"Reg: {doc_info.registration_no}")
    eff_contact = cfg.contact_line or " | ".join(contact_parts)

    def _add_sec_title(label: str) -> None:
        if not label.strip():
            return
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(label.upper())
        r.bold = True
        r.font.name = font_name
        r.font.size = Pt(9.5)
        r.font.color.rgb = accent

    for sec in cfg.sections:
        if not sec.visible:
            continue

        if sec.id == "header":
            banner_io = _decode_data_url_png(cfg.banner_data_url)
            if banner_io is not None:
                bp = doc.add_paragraph()
                bp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                bp.paragraph_format.space_after = Pt(6)
                bp.add_run().add_picture(banner_io, width=Inches(6.8))

            logo_io = _decode_data_url_png(cfg.logo_data_url)
            logo_w = Inches(min(max(cfg.logo_size_px, 28), 140) / 96.0)
            date_str = f"Date: {prescription.date}" if prescription.date else ""

            if cfg.header_align == "center" or cfg.logo_position == "center":
                if logo_io is not None:
                    lp = doc.add_paragraph()
                    lp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    lp.paragraph_format.space_after = Pt(4)
                    lp.add_run().add_picture(logo_io, width=logo_w)
                for txt, sz, bold, clr in [
                    (eff_clinic, 16, True, accent),
                    (eff_subtitle, 9.5, False, muted),
                    (eff_doctor, 10.5, True, ink),
                    (eff_contact, 9, False, muted),
                    (date_str, 9, True, ink),
                ]:
                    if txt:
                        cp = doc.add_paragraph()
                        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        cp.paragraph_format.space_after = Pt(2)
                        cr = cp.add_run(txt)
                        cr.bold = bold
                        cr.font.name = font_name
                        cr.font.size = Pt(sz)
                        cr.font.color.rgb = clr
            else:
                cols = 1
                has_logo = logo_io is not None
                has_right_split = cfg.header_align == "split"
                if has_logo:
                    cols += 1
                if has_right_split:
                    cols += 1
                tbl = doc.add_table(rows=1, cols=cols)
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                cells = tbl.rows[0].cells
                col_idx = 0
                if has_logo and cfg.logo_position == "left" and logo_io is not None:
                    lp = cells[col_idx].paragraphs[0]
                    lp.paragraph_format.space_after = Pt(0)
                    lp.add_run().add_picture(logo_io, width=logo_w)
                    cells[col_idx].vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    col_idx += 1

                main_cell = cells[col_idx]
                main_cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                mp = main_cell.paragraphs[0]
                mp.paragraph_format.space_after = Pt(2)
                if eff_clinic:
                    mr = mp.add_run(eff_clinic)
                    mr.bold = True
                    mr.font.name = font_name
                    mr.font.size = Pt(16)
                    mr.font.color.rgb = accent
                if eff_subtitle:
                    sp = main_cell.add_paragraph()
                    sp.paragraph_format.space_after = Pt(2)
                    sr = sp.add_run(eff_subtitle)
                    sr.font.name = font_name
                    sr.font.size = Pt(9.5)
                    sr.font.color.rgb = muted
                if not has_right_split:
                    for txt, sz, bold, clr in [
                        (eff_doctor, 10.5, True, ink),
                        (eff_contact, 9, False, muted),
                        (date_str, 9, True, ink),
                    ]:
                        if txt:
                            xp = main_cell.add_paragraph()
                            xp.paragraph_format.space_after = Pt(1)
                            xr = xp.add_run(txt)
                            xr.bold = bold
                            xr.font.name = font_name
                            xr.font.size = Pt(sz)
                            xr.font.color.rgb = clr
                col_idx += 1

                if has_right_split:
                    rc = cells[col_idx]
                    rc.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    first = True
                    for txt, sz, bold, clr in [
                        (eff_doctor, 10.5, True, ink),
                        (eff_contact, 9, False, muted),
                        (date_str, 9, True, ink),
                    ]:
                        if txt:
                            rp = rc.paragraphs[0] if first else rc.add_paragraph()
                            first = False
                            rp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                            rp.paragraph_format.space_after = Pt(1)
                            rr = rp.add_run(txt)
                            rr.bold = bold
                            rr.font.name = font_name
                            rr.font.size = Pt(sz)
                            rr.font.color.rgb = clr
                    col_idx += 1

                if has_logo and cfg.logo_position == "right" and logo_io is not None:
                    lp = cells[col_idx].paragraphs[0]
                    lp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    lp.paragraph_format.space_after = Pt(0)
                    lp.add_run().add_picture(logo_io, width=logo_w)
                    cells[col_idx].vertical_alignment = WD_ALIGN_VERTICAL.CENTER

            div_p = doc.add_paragraph()
            div_p.paragraph_format.space_before = Pt(2)
            div_p.paragraph_format.space_after = Pt(6)
            p_bdr = OxmlElement("w:pBdr")
            btm = OxmlElement("w:bottom")
            btm.set(qn("w:val"), "single")
            btm.set(qn("w:sz"), "12")
            btm.set(qn("w:color"), header_fill)
            p_bdr.append(btm)
            div_p._p.get_or_add_pPr().append(p_bdr)

        elif sec.id == "patient":
            pat = prescription.patient
            patient_parts: list[str] = []
            if pat.name:
                patient_parts.append(f"Patient: {pat.name}")
            if pat.age:
                patient_parts.append(f"Age: {pat.age}")
            if pat.sex:
                patient_parts.append(f"Sex: {pat.sex}")
            if pat.weight:
                patient_parts.append(f"Weight: {pat.weight}")
            if pat.id_no:
                patient_parts.append(f"{pat.id_label or 'ID No.'}: {pat.id_no}")
            if prescription.date:
                patient_parts.append(f"Date: {prescription.date}")
            if patient_parts:
                _add_sec_title(sec.label)
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(6)
                r = p.add_run("   •   ".join(patient_parts))
                r.bold = True
                r.font.name = font_name
                r.font.size = Pt(10)

        elif sec.id == "clinical_findings" and prescription.clinical_findings:
            _add_label_value(
                doc,
                sec.label or "Clinical Notes",
                "\n".join(prescription.clinical_findings),
                font_name,
                accent,
            )

        elif sec.id == "diagnosis" and prescription.diagnosis:
            _add_label_value(
                doc,
                sec.label or "Diagnosis",
                prescription.diagnosis,
                font_name,
                accent,
            )

        elif sec.id == "medicines":
            _add_sec_title(sec.label or "Rx — Medications")
            if prescription.medicines:
                if cfg.medicines_style == "list":
                    for idx, med in enumerate(prescription.medicines, start=1):
                        mp = doc.add_paragraph()
                        mp.paragraph_format.space_before = Pt(3)
                        mp.paragraph_format.space_after = Pt(1)
                        label = f"{idx}. {format_med_title(med)}"
                        if med.uncertain:
                            label = f"{label} (verify)"
                        mr = mp.add_run(label)
                        mr.bold = True
                        mr.font.name = font_name
                        mr.font.size = Pt(10)
                        meta = [
                            x
                            for x in (
                                format_med_dose(med),
                                med.frequency,
                                med.duration,
                                med.instructions,
                            )
                            if x and x != "—"
                        ]
                        if meta:
                            sub_p = doc.add_paragraph()
                            sub_p.paragraph_format.left_indent = Inches(0.25)
                            sub_p.paragraph_format.space_after = Pt(3)
                            sub_r = sub_p.add_run(" • ".join(meta))
                            sub_r.font.name = font_name
                            sub_r.font.size = Pt(9.2)
                            sub_r.font.color.rgb = muted
                else:
                    headers = [
                        "#",
                        "Medicine",
                        "Dose & Form",
                        "Frequency",
                        "Duration",
                        "Instructions",
                    ]
                    table = doc.add_table(rows=1, cols=len(headers))
                    table.alignment = WD_TABLE_ALIGNMENT.CENTER
                    table.style = "Table Grid"
                    col_widths = [
                        Inches(0.35),
                        Inches(1.9),
                        Inches(1.2),
                        Inches(1.1),
                        Inches(0.85),
                        Inches(1.4),
                    ]
                    hdr_cells = table.rows[0].cells
                    for idx, title in enumerate(headers):
                        hdr_cells[idx].width = col_widths[idx]
                        _set_cell_shading(hdr_cells[idx], header_fill)
                        _set_cell_margins(hdr_cells[idx])
                        hp = hdr_cells[idx].paragraphs[0]
                        hp.paragraph_format.space_after = Pt(0)
                        hr = hp.add_run(title)
                        hr.bold = True
                        hr.font.name = font_name
                        hr.font.size = Pt(9)
                        hr.font.color.rgb = white
                    for idx, med in enumerate(prescription.medicines, start=1):
                        row_cells = table.add_row().cells
                        med_label = format_med_title(med)
                        if med.uncertain:
                            med_label = f"{med_label} (verify)"
                        values = [
                            str(idx),
                            med_label,
                            format_med_dose(med),
                            med.frequency or "—",
                            med.duration or "—",
                            med.instructions or "—",
                        ]
                        for c_idx, text in enumerate(values):
                            row_cells[c_idx].width = col_widths[c_idx]
                            _set_cell_margins(row_cells[c_idx])
                            if idx % 2 == 0:
                                _set_cell_shading(row_cells[c_idx], "F8FAFC")
                            cp = row_cells[c_idx].paragraphs[0]
                            cp.paragraph_format.space_after = Pt(0)
                            cr = cp.add_run(text)
                            cr.font.name = font_name
                            cr.font.size = Pt(9.5)
                            if c_idx == 1:
                                cr.bold = True
            else:
                np = doc.add_paragraph("No medications listed.")
                np.runs[0].font.color.rgb = muted

        elif sec.id == "investigations" and prescription.investigations:
            _add_label_value(
                doc,
                sec.label or "Investigations",
                ", ".join(prescription.investigations),
                font_name,
                accent,
            )

        elif sec.id == "advice" and prescription.advice:
            _add_label_value(doc, sec.label or "Advice", prescription.advice, font_name, accent)

        elif sec.id == "follow_up" and prescription.follow_up:
            _add_label_value(
                doc,
                sec.label or "Follow-up",
                prescription.follow_up,
                font_name,
                accent,
            )

        elif sec.id == "signature":
            sig_text = (
                cfg.signature_text
                or (doc_info.name if fallback and doc_info.name else None)
                or "Authorized Signature"
            )
            sp = doc.add_paragraph()
            sp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            sp.paragraph_format.space_before = Pt(14)
            sp.paragraph_format.space_after = Pt(2)
            sr = sp.add_run(f"_________________________\n{sig_text}")
            sr.font.name = font_name
            sr.font.size = Pt(9.5)
            sr.font.color.rgb = ink
            if sec.label.strip():
                cr = sp.add_run(f"\n{sec.label}")
                cr.font.name = font_name
                cr.font.size = Pt(8)
                cr.font.color.rgb = muted

    if prescription.unreadable_notes:
        _add_label_value(
            doc,
            "Transcription Notes",
            "; ".join(prescription.unreadable_notes),
            font_name,
            muted,
        )

    if cfg.footer_note:
        fn = doc.add_paragraph()
        fn.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fn.paragraph_format.space_before = Pt(10)
        fr = fn.add_run(cfg.footer_note)
        fr.font.name = font_name
        fr.font.size = Pt(8.8)
        fr.font.color.rgb = muted

    footer_p = section.footer.paragraphs[0]
    footer_run = footer_p.add_run(f"Generated by MediScan  •  {DISCLAIMER_TEXT}")
    footer_run.font.name = font_name
    footer_run.font.size = Pt(8)
    footer_run.font.color.rgb = muted

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def render_prescription_docx(
    prescription: Prescription,
    template: TemplateName = "plain",
    custom_config: CustomTemplateConfig | None = None,
) -> bytes:
    """Render a Prescription into DOCX bytes matching the requested template styling."""
    if template == "plain":
        return _render_plain_docx(prescription)
    if template == "custom":
        return _render_custom_docx(prescription, custom_config or CustomTemplateConfig())

    is_modern = template == "modern"
    font_name = "Calibri" if is_modern else "Georgia"
    accent = RGBColor(0x0F, 0x76, 0x6E) if is_modern else RGBColor(0x1E, 0x29, 0x3B)
    muted = RGBColor(0x47, 0x55, 0x69)
    header_fill = "0F766E" if is_modern else "E2E8F0"
    header_text_color = RGBColor(0xFF, 0xFF, 0xFF) if is_modern else RGBColor(0x0F, 0x17, 0x2A)

    doc = Document()
    section = doc.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(15)
    section.bottom_margin = Mm(15)
    section.left_margin = Mm(15)
    section.right_margin = Mm(15)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(10)

    s_hdr = build_structured_header(prescription)
    for idx, line in enumerate(s_hdr["raw_lines"]):  # type: ignore[arg-type]
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(line)
        run.font.name = font_name
        if idx == 0:
            run.bold = True
            run.font.size = Pt(14)
            run.font.color.rgb = accent
        else:
            run.font.size = Pt(9.5)
            run.font.color.rgb = muted

    if s_hdr["clinic"]:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(str(s_hdr["clinic"]))
        run.bold = True
        run.font.name = font_name
        run.font.size = Pt(15)
        run.font.color.rgb = accent

    if s_hdr["doctor_line"]:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(str(s_hdr["doctor_line"]))
        run.bold = True
        run.font.name = font_name
        run.font.size = Pt(11.5)

    meta_items: list[str] = []
    if s_hdr["meta_line"]:
        meta_items.append(str(s_hdr["meta_line"]))
    if prescription.date:
        meta_items.append(f"Date: {prescription.date}")
    if meta_items:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(8)
        run = p.add_run("  |  ".join(meta_items))
        run.font.name = font_name
        run.font.size = Pt(9)
        run.font.color.rgb = muted

    # Patient strip
    pat = prescription.patient
    patient_parts: list[str] = []
    if pat.name:
        patient_parts.append(f"Patient: {pat.name}")
    if pat.age:
        patient_parts.append(f"Age: {pat.age}")
    if pat.sex:
        patient_parts.append(f"Sex: {pat.sex}")
    if pat.weight:
        patient_parts.append(f"Weight: {pat.weight}")
    if pat.id_no:
        patient_parts.append(f"{pat.id_label or 'ID No.'}: {pat.id_no}")
    if patient_parts:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(8)
        run = p.add_run("   •   ".join(patient_parts))
        run.bold = True
        run.font.name = font_name
        run.font.size = Pt(10)

    if prescription.clinical_findings:
        _add_label_value(
            doc,
            "Clinical Notes",
            "\n".join(prescription.clinical_findings),
            font_name,
            accent,
        )

    if prescription.diagnosis:
        _add_label_value(doc, "Diagnosis", prescription.diagnosis, font_name, accent)

    # Medicines
    rx_heading = doc.add_paragraph()
    rx_heading.paragraph_format.space_before = Pt(6)
    rx_heading.paragraph_format.space_after = Pt(4)
    rx_run = rx_heading.add_run("Rx — Medications")
    rx_run.bold = True
    rx_run.font.name = font_name
    rx_run.font.size = Pt(12)
    rx_run.font.color.rgb = accent

    if prescription.medicines:
        headers = ["#", "Medicine", "Dose & Form", "Frequency", "Duration", "Instructions"]
        table = doc.add_table(rows=1, cols=len(headers))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.style = "Table Grid"
        col_widths = [
            Inches(0.35),
            Inches(1.9),
            Inches(1.2),
            Inches(1.1),
            Inches(0.85),
            Inches(1.4),
        ]

        hdr_cells = table.rows[0].cells
        for idx, title in enumerate(headers):
            hdr_cells[idx].width = col_widths[idx]
            _set_cell_shading(hdr_cells[idx], header_fill)
            _set_cell_margins(hdr_cells[idx])
            p = hdr_cells[idx].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(title)
            r.bold = True
            r.font.name = font_name
            r.font.size = Pt(9)
            r.font.color.rgb = header_text_color

        for idx, med in enumerate(prescription.medicines, start=1):
            row_cells = table.add_row().cells
            med_label = format_med_title(med)
            if med.uncertain:
                med_label = f"{med_label} (verify)"

            values = [
                str(idx),
                med_label,
                format_med_dose(med),
                med.frequency or "—",
                med.duration or "—",
                med.instructions or "—",
            ]
            for c_idx, text in enumerate(values):
                row_cells[c_idx].width = col_widths[c_idx]
                _set_cell_margins(row_cells[c_idx])
                if is_modern and idx % 2 == 0:
                    _set_cell_shading(row_cells[c_idx], "F8FAFC")
                p = row_cells[c_idx].paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                r = p.add_run(text)
                r.font.name = font_name
                r.font.size = Pt(9.5)
                if c_idx == 1:
                    r.bold = True
    else:
        p = doc.add_paragraph("No medications listed.")
        p.runs[0].font.color.rgb = muted

    if prescription.investigations:
        _add_label_value(
            doc,
            "Investigations",
            ", ".join(prescription.investigations),
            font_name,
            accent,
        )

    if prescription.advice:
        _add_label_value(doc, "Advice", prescription.advice, font_name, accent)
    if prescription.follow_up:
        _add_label_value(doc, "Follow-up", prescription.follow_up, font_name, accent)

    if prescription.unreadable_notes:
        _add_label_value(
            doc,
            "Transcription Notes",
            "; ".join(prescription.unreadable_notes),
            font_name,
            muted,
        )

    footer_p = section.footer.paragraphs[0]
    footer_run = footer_p.add_run(f"Generated by MediScan  •  {DISCLAIMER_TEXT}")
    footer_run.font.name = font_name
    footer_run.font.size = Pt(8)
    footer_run.font.color.rgb = muted

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
