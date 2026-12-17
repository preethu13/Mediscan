"""HTML prescription renderer using Jinja2 templates."""

import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.schemas import CustomTemplateConfig, Medicine, Prescription, TemplateName

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_ENV = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)

DISCLAIMER_TEXT = (
    "AI-generated draft — please verify all fields against the original prescription before use."
)

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def format_med_title(med: Medicine) -> str:
    """Format medicine name and strength without duplicating repeated tokens."""
    name = (med.name or "").strip()
    strength = (med.strength or "").strip()
    if name and strength:
        if strength.lower() in name.lower():
            return name
        return f"{name} {strength}"
    return name or strength or "—"


def format_med_dose(med: Medicine) -> str:
    """Format dose/form/route without duplicating words already present in dose."""
    parts: list[str] = []
    for candidate in (med.dose, med.form, med.route):
        text = (candidate or "").strip()
        if not text:
            continue
        if any(text.lower() in existing.lower() for existing in parts):
            continue
        parts.append(text)
    return " · ".join(parts) if parts else "—"


def build_header_lines(rx: Prescription) -> list[str]:
    """Return verbatim header lines when captured, falling back to structured doctor fields."""
    raw = [line.strip() for line in rx.raw_header if line and line.strip()]
    if raw:
        return raw

    lines: list[str] = []
    if rx.doctor.clinic:
        lines.append(rx.doctor.clinic)
    doc_parts = [p for p in (rx.doctor.name, rx.doctor.qualification) if p]
    if doc_parts:
        lines.append(" — ".join(doc_parts))
    meta_parts: list[str] = []
    if rx.doctor.registration_no:
        meta_parts.append(f"Reg. No: {rx.doctor.registration_no}")
    if rx.doctor.phone:
        meta_parts.append(f"Tel: {rx.doctor.phone}")
    if rx.doctor.address:
        meta_parts.append(rx.doctor.address)
    if meta_parts:
        lines.append(" · ".join(meta_parts))
    return lines


def build_structured_header(rx: Prescription) -> dict[str, object]:
    """Combine raw_header with any non-duplicate doctor fields for Classic/Modern templates."""
    raw = [line.strip() for line in rx.raw_header if line and line.strip()]
    joined_raw = "\n".join(raw).lower()

    clinic = rx.doctor.clinic if (rx.doctor.clinic and not raw) else None
    if rx.doctor.clinic and raw and rx.doctor.clinic.strip().lower() not in joined_raw:
        clinic = rx.doctor.clinic

    doc_parts = []
    if rx.doctor.name and rx.doctor.name.strip().lower() not in joined_raw:
        doc_parts.append(rx.doctor.name.strip())
    if rx.doctor.qualification and rx.doctor.qualification.strip().lower() not in joined_raw:
        doc_parts.append(rx.doctor.qualification.strip())

    meta_parts: list[str] = []
    if rx.doctor.registration_no and rx.doctor.registration_no.strip().lower() not in joined_raw:
        meta_parts.append(f"Reg. No: {rx.doctor.registration_no.strip()}")
    if rx.doctor.phone and rx.doctor.phone.strip().lower() not in joined_raw:
        meta_parts.append(f"Tel: {rx.doctor.phone.strip()}")
    if rx.doctor.address and rx.doctor.address.strip().lower() not in joined_raw:
        meta_parts.append(rx.doctor.address.strip())

    return {
        "raw_lines": raw,
        "clinic": clinic,
        "doctor_line": " — ".join(doc_parts) if doc_parts else None,
        "meta_line": " · ".join(meta_parts) if meta_parts else None,
    }


def _norm_key(value: str) -> str:
    return _NON_ALNUM_RE.sub("", value.lower())


def _is_duplicate_header_or_patient_line(line: str, rx: Prescription) -> bool:
    """Return True if a raw_transcription line merely repeats header, patient, or bare Rx."""
    stripped = line.strip()
    if not stripped:
        return False
    norm = _norm_key(stripped)
    if norm in {"rx", "℞"} or stripped in {"Rx", "℞", "R"}:
        return True

    for hdr in build_header_lines(rx):
        if norm and norm == _norm_key(hdr):
            return True

    if rx.date and norm == _norm_key(rx.date):
        return True
    if rx.patient.name and _norm_key(rx.patient.name) in norm and (
        "name" in norm or "patient" in norm or norm == _norm_key(rx.patient.name)
    ):
        return True
    return bool(rx.patient.id_no and _norm_key(rx.patient.id_no) in norm and (
        "uhid" in norm or "ipno" in norm or "id" in norm
    ))


def build_plain_body_lines(rx: Prescription) -> list[str]:
    """Return deduplicated verbatim line-by-line body text or clean plain fallback lines."""
    if rx.raw_transcription is not None and rx.raw_transcription.strip():
        filtered: list[str] = []
        for line in rx.raw_transcription.splitlines():
            if not filtered and _is_duplicate_header_or_patient_line(line, rx):
                continue
            if _is_duplicate_header_or_patient_line(line, rx):
                continue
            filtered.append(line)
        # Collapse consecutive blank lines
        collapsed: list[str] = []
        for line in filtered:
            if not line.strip() and (not collapsed or not collapsed[-1].strip()):
                continue
            collapsed.append(line)
        return collapsed

    lines: list[str] = []
    for finding in rx.clinical_findings:
        if finding.strip():
            lines.append(finding.strip())
    if rx.diagnosis:
        lines.append(f"Diagnosis: {rx.diagnosis}")
    if lines and rx.medicines:
        lines.append("")
    for idx, med in enumerate(rx.medicines, start=1):
        segments = [format_med_title(med)]
        dose_text = format_med_dose(med)
        if dose_text != "—":
            segments.append(dose_text)
        for extra in (med.frequency, med.duration, med.instructions):
            if extra and extra.strip():
                segments.append(extra.strip())
        line = f"{idx}. " + " — ".join(segments)
        if med.uncertain:
            line += " (verify)"
        lines.append(line)
    if rx.investigations:
        if lines:
            lines.append("")
        lines.append("Investigations: " + ", ".join(rx.investigations))
    if rx.advice:
        if lines:
            lines.append("")
        lines.append(rx.advice)
    if rx.follow_up:
        lines.append(f"Follow-up: {rx.follow_up}")
    return lines


def build_plain_flow_items(rx: Prescription) -> list[dict[str, object]]:
    """Group consecutive document_blocks that share the same margin group label."""
    items: list[dict[str, object]] = []
    idx = 0
    blocks = rx.document_blocks
    while idx < len(blocks):
        blk = blocks[idx]
        group_label = (blk.group or "").strip() if blk.group else ""
        if group_label:
            grouped = [blk]
            idx += 1
            while idx < len(blocks) and ((blocks[idx].group or "").strip() == group_label):
                grouped.append(blocks[idx])
                idx += 1
            items.append(
                {
                    "type": "group",
                    "label": group_label,
                    "blocks": grouped,
                    "brace_pt": min(64, max(24, len(grouped) * 14)),
                }
            )
        else:
            items.append({"type": "line", "block": blk})
            idx += 1
    return items


def render_prescription_html(
    prescription: Prescription,
    template: TemplateName = "plain",
    for_preview: bool = True,
    custom_config: CustomTemplateConfig | None = None,
) -> str:
    """Render a Prescription into standalone A4-ready HTML."""
    tpl_name = (
        f"{template}.html"
        if template in ("plain", "classic", "modern", "custom")
        else "plain.html"
    )
    tpl = _ENV.get_template(tpl_name)
    return tpl.render(
        rx=prescription,
        for_preview=for_preview,
        disclaimer=DISCLAIMER_TEXT,
        header_lines=build_header_lines(prescription),
        structured_header=build_structured_header(prescription),
        plain_body_lines=build_plain_body_lines(prescription),
        plain_flow_items=build_plain_flow_items(prescription),
        custom=custom_config or CustomTemplateConfig(),
        format_med_title=format_med_title,
        format_med_dose=format_med_dose,
    )
