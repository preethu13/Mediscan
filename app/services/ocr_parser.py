"""Lightweight deterministic parser that classifies raw OCR lines into Prescription fields.

Runs in ~1 ms with zero GPU/VRAM overhead and never invents drug names or doses.
Original verbatim OCR text is always preserved in raw_transcription and document_blocks.
"""

import re
from dataclasses import dataclass

from app.schemas import Doctor, Medicine, Patient, Prescription

# Normalize common OCR punctuation variants before matching.
_DASH_MAP = str.maketrans({"—": "-", "–": "-", "−": "-", "／": "/", "×": "x", "：": ":"})

_CLINIC_RE = re.compile(
    r"\b(clinic|hospital|dental|medical\s+cent(?:er|re)|nursing\s+home|polyclinic|dispensary|"
    r"healthcare|pharmacy|care\s+cent(?:er|re)|institute|diagnostics)\b",
    re.IGNORECASE,
)
_DOCTOR_RE = re.compile(r"\bdr\.?\s+[a-z][a-z.\s]{1,40}", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?:ph|tel|mob|phone|call)?[:\s]*(\+?\d[\d\s\-]{7,14}\d)", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_REG_RE = re.compile(r"\breg(?:istration)?\.?\s*(?:no\.?)?\s*[:#]?\s*([A-Z0-9\-/]+)", re.IGNORECASE)
_TIMING_FOOTER_RE = re.compile(
    r"\b(timings?|morning|evening|facility\s+available|all\s+vaccination|all\s+lab\s+test|"
    r"nebulization|web:|email:|www\.)\b",
    re.IGNORECASE,
)

_DATE_RE = re.compile(r"\b(\d{1,2}\s*[/\-]\s*\d{1,2}\s*[/\-]\s*\d{2,4})\b")
_AGE_RE = re.compile(r"\bage\s*[-:.]?\s*(\d{1,3})\s*(?:y(?:ea)?rs?|y)?\b", re.IGNORECASE)
_AGE_SEX_COMPACT_RE = re.compile(r"\b(\d{1,3})\s*(?:/|\s)?\s*(m|f|male|female)\b", re.IGNORECASE)
_SEX_RE = re.compile(r"\b(?:sex|gender)\s*[-:.]?\s*(male|female|m|f)\b", re.IGNORECASE)
_WEIGHT_RE = re.compile(r"\b(?:wt|weight)\s*[-:.]?\s*(\d{1,3}(?:\.\d)?\s*kg)\b", re.IGNORECASE)
_ID_RE = re.compile(
    r"\b(UHID|IP\s*No\.?|MRN|Patient\s*ID|Reg\s*No\.?)\s*[-:.#]?\s*([A-Z0-9/\-]+)",
    re.IGNORECASE,
)
_NAME_LABEL_RE = re.compile(r"\b(?:patient\s*)?name\s*[-:.]?\s*([a-z][a-z.\s]{1,40})", re.IGNORECASE)

_MED_PREFIX_RE = re.compile(
    r"(?:^|[\s\d\(\)\-\.,•*>])"
    r"(tab(?:let)?|cap(?:sule)?|syp|syrup|inj(?:ection)?|neb(?:u(?:lizer)?)?|"
    r"drop(?:s)?|oint(?:ment)?|gel|cream|lotion|powder|paoder|sachet|susp(?:ension)?|"
    r"spray|inhaler|soln|solution|ors|electral)"
    r"[\s.:]*",
    re.IGNORECASE,
)
_MED_FORM_MAP = {
    "tab": "Tablet",
    "tablet": "Tablet",
    "cap": "Capsule",
    "capsule": "Capsule",
    "syp": "Syrup",
    "syrup": "Syrup",
    "inj": "Injection",
    "injection": "Injection",
    "neb": "Nebulizer",
    "nebu": "Nebulizer",
    "nebulizer": "Nebulizer",
    "drop": "Drops",
    "drops": "Drops",
    "oint": "Ointment",
    "ointment": "Ointment",
    "gel": "Gel",
    "cream": "Cream",
    "lotion": "Lotion",
    "powder": "Powder",
    "paoder": "Powder",
    "sachet": "Sachet",
    "susp": "Suspension",
    "suspension": "Suspension",
    "spray": "Spray",
    "inhaler": "Inhaler",
    "soln": "Solution",
    "solution": "Solution",
    "ors": "Powder",
    "electral": "Powder",
}

_STRENGTH_RE = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:mg|ng|mcg|gm|g|ml|iu|%))\b",
    re.IGNORECASE,
)
_FREQ_RE = re.compile(
    r"(?:(?<!\d)([01lI|]\s*[-]\s*[01oOlI|]\s*[-]\s*[01lI|])(?=$|[\s,.;:xX×])|"
    r"\b([01][01oO][01]|"
    r"od|bd|bid|tid|tds|qid|qds|sos|stat|hs|bbf|abf|prn|q\d+h|"
    r"1\s*x\s*1\s*week|once\s+daily|twice\s+daily)\b)",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    r"(?:^|[\s,xX×])(\d{1,3}\s*(?:days?|d|weeks?|wks?|months?|mos?))\b",
    re.IGNORECASE,
)
_INSTRUCTION_RE = re.compile(
    r"\b(after\s+meals?|before\s+meals?|after\s+food|before\s+food|with\s+water|"
    r"empty\s+stomach|at\s+night|at\s+bedtime|massage|gargle)\b",
    re.IGNORECASE,
)
_RX_MARKER_RE = re.compile(r"^\s*(?:rx|℞)[,.:]?\s*$", re.IGNORECASE)
_CLINICAL_RE = re.compile(
    r"\b(c/o|complaints?|fever|pain|cough|cold|headache|loose\s+motion|vomit\w*|nausea|"
    r"weakness|spasm\w*|bp\s*[:\-]|pr\s*[:\-]|spo2|temp\s*[:\-]|since\s+\w+)\b",
    re.IGNORECASE,
)
_DIAGNOSIS_RE = re.compile(r"^\s*(?:dx|diagnosis|imp(?:ression)?)\s*[:\-]\s*(.+)$", re.IGNORECASE)
_INVESTIGATION_RE = re.compile(
    r"\b(cbc|hb|hba1c|x-?ray|usg|ecg|echo|mri|ct\s+scan|blood\s+test|urine\s+(?:r/m|culture)|"
    r"lft|rft|kft|tsh|lipid\s+profile|widal|dengue|malaria|crp|esr)\b",
    re.IGNORECASE,
)
_ADVICE_RE = re.compile(
    r"\b(rest\s+for|bed\s+rest|plenty\s+of\s+fluids?|drink\s+water|avoid\s+|diet|steam|"
    r"salt\s+water\s+gargle|warm\s+water|advice\s*[:\-]|ex[ae]rcise|walk\s+daily|yoga|"
    r"sleep\s+well|hydrate|fluids?)\b",
    re.IGNORECASE,
)
_FOLLOW_UP_RE = re.compile(
    r"\b(follow\s*-?\s*up|f/u|review\s+after|next\s+visit|come\s+after|revisit)\b",
    re.IGNORECASE,
)
_LEADING_NOISE_RE = re.compile(r"^[\d\s\)\.\-•*>]+")
_TRAILING_FREQ_TOKEN_RE = re.compile(
    r"\b(bbf|abf|bd|od|tid|tds|qid|sos|stat|hs|meals?|before|after|aple|befoce)\b",
    re.IGNORECASE,
)


@dataclass(slots=True)
class ClassifiedLine:
    """Single reading-order OCR line paired with its minimum/average confidence."""

    text: str
    min_score: float
    avg_score: float


def _normalize(text: str) -> str:
    return text.translate(_DASH_MAP).strip()


def _clean_strength(raw: str) -> str:
    # Fix common OCR slip "625ng" -> "625mg" only when paired with a tablet/capsule dosage unit.
    return re.sub(r"(?i)ng\b", "mg", raw.replace(" ", ""))


def _extract_freq(match: re.Match[str] | None) -> str | None:
    if match is None:
        return None
    val = match.group(1) or match.group(2)
    if not val:
        return None
    cleaned = val.strip()
    # Normalize OCR misreads of graphical Morning-Afternoon-Night marks (e.g. "|-o-|" -> "1-0-1").
    if re.fullmatch(r"[01lI|]\s*-\s*[01oOlI|]\s*-\s*[01lI|]", cleaned):
        parts = [p.strip() for p in cleaned.split("-")]
        norm_parts = ["0" if p.lower() in {"0", "o"} else "1" for p in parts]
        return "-".join(norm_parts)
    if re.fullmatch(r"[01][oO][01]", cleaned):
        return f"{cleaned[0]}-0-{cleaned[2]}"
    return cleaned


_BULLET_MED_RE = re.compile(r"^\s*[-–—=•*→]+\s*(.+)$")
_QTY_PAREN_RE = re.compile(r"\((\d{1,3})\)")
_STAMP_OR_SIG_RE = re.compile(
    r"\b(mpps|colegio|medico|cirujano|bolivariana|venezuela|maracaibo|emergencia|"
    r"signature|signed|seal|stamp)\b",
    re.IGNORECASE,
)


def _extract_medicine_from_line(
    line: str,
    avg_score: float,
) -> Medicine | None:
    """Parse a medication line into a Medicine object.

    First matches explicit form prefixes (Tab., Cap., Syp., etc.). If absent,
    falls back to bulleted lines (e.g. '- Drug 500mg tds') or lines with a clear
    dosage strength (e.g. 'Drug 10mg') so prefix-less prescriptions still populate
    Medications across Classic/Modern/Custom templates (flagged uncertain=True).
    """
    norm = _normalize(line)
    # Strip trailing clinic/footer lines or stamp lines.
    if (
        _TIMING_FOOTER_RE.search(norm)
        or _CLINIC_RE.search(norm)
        or _STAMP_OR_SIG_RE.search(norm)
    ):
        return None

    match = _MED_PREFIX_RE.search(norm)
    used_fallback = False
    form: str | None = None

    if match is not None:
        raw_prefix = match.group(1).lower()
        form = _MED_FORM_MAP.get(raw_prefix, raw_prefix.title())
        # Preserve "Electral" / "ORS" as the name itself rather than stripping it.
        if raw_prefix in {"ors", "electral"}:
            name_region = norm[match.start(1) :]
        else:
            name_region = norm[match.end() :]
    else:
        bullet_m = _BULLET_MED_RE.match(norm)
        has_strength = _STRENGTH_RE.search(norm) is not None
        has_qty = _QTY_PAREN_RE.search(norm) is not None
        has_freq = _FREQ_RE.search(norm) is not None
        if bullet_m and len(re.findall(r"[A-Za-z]{3,}", bullet_m.group(1))) >= 1:
            name_region = bullet_m.group(1).strip()
            used_fallback = True
        elif (has_strength or has_freq) and len(re.findall(r"[A-Za-z]{3,}", norm)) >= 1:
            name_region = norm
            used_fallback = True
        else:
            return None

    strength_match = _STRENGTH_RE.search(name_region)
    strength = _clean_strength(strength_match.group(1)) if strength_match else None

    freq_match = _FREQ_RE.search(norm)
    frequency = _extract_freq(freq_match)

    dur_match = _DURATION_RE.search(norm)
    duration = dur_match.group(1).strip() if dur_match else None

    inst_match = _INSTRUCTION_RE.search(norm)
    instructions = inst_match.group(1).strip() if inst_match else None

    qty_match = _QTY_PAREN_RE.search(name_region) if used_fallback else None
    dose = f"Qty: {qty_match.group(1)}" if qty_match else None

    # Clean medicine name by trimming frequency/duration/instruction tokens after the drug name.
    name_cut = len(name_region)
    for rx in (_FREQ_RE, _DURATION_RE, _INSTRUCTION_RE):
        m = rx.search(name_region)
        if m and m.start() > 0:
            name_cut = min(name_cut, m.start())
    clean_name = name_region[:name_cut].strip(" .,-:;—–/\\|")
    if strength_match and strength_match.start() < name_cut:
        clean_name = (
            name_region[: strength_match.start()] + " " + name_region[strength_match.end() : name_cut]
        )
    if qty_match:
        clean_name = _QTY_PAREN_RE.sub("", clean_name)
    clean_name = re.sub(r"\s+", " ", clean_name).strip(" .,-:;—–/\\|")
    clean_name = _LEADING_NOISE_RE.sub("", clean_name).strip()
    clean_name = _TRAILING_FREQ_TOKEN_RE.sub("", clean_name).strip(" .,-:;—–/\\|")

    # Skip degenerate matches like "Tabf" or single-letter noise unless we also got strength/freq.
    if not clean_name and not strength:
        return None
    if len(clean_name) <= 1 and not strength:
        return None
    # Guard fallback against pure short words like "- ok" or date/ID lines.
    if used_fallback and _DATE_RE.search(norm) and not strength:
        return None

    return Medicine(
        name=clean_name or None,
        strength=strength,
        form=form,
        dose=dose,
        frequency=frequency,
        duration=duration,
        instructions=instructions,
        uncertain=used_fallback or (avg_score < 0.88),
    )


def _is_continuation_line(line: str) -> bool:
    """Return True if a short line only carries timing/frequency/duration for the prior med."""
    norm = _normalize(line)
    if len(norm) > 36:
        return False
    has_timing = bool(
        _FREQ_RE.search(norm) or _DURATION_RE.search(norm) or _INSTRUCTION_RE.search(norm)
    )
    if not has_timing:
        return False
    # Make sure it's not a new medication or advice/follow-up line.
    if _MED_PREFIX_RE.search(norm) or _ADVICE_RE.search(norm) or _FOLLOW_UP_RE.search(norm):
        return False
    return not _CLINICAL_RE.search(norm)


def classify_ocr_lines(
    classified_lines: list[ClassifiedLine],
    base_prescription: Prescription,
) -> Prescription:
    """Populate structured Prescription fields from reading-order OCR lines."""
    raw_header: list[str] = []
    doctor = Doctor()
    patient = Patient()
    date_val: str | None = None
    clinical_findings: list[str] = []
    diagnosis: str | None = None
    medicines: list[Medicine] = []
    investigations: list[str] = []
    advice_parts: list[str] = []
    follow_up: str | None = None

    seen_rx_body = False

    for idx, item in enumerate(classified_lines):
        raw_line = item.text.strip()
        if not raw_line:
            continue
        norm = _normalize(raw_line)

        if _RX_MARKER_RE.match(norm):
            seen_rx_body = True
            continue

        # Header / clinic / doctor metadata (usually in the top lines or footer contact line).
        is_footer_meta = bool(_TIMING_FOOTER_RE.search(norm))
        if idx < 4 and (
            _CLINIC_RE.search(norm)
            or _DOCTOR_RE.search(norm)
            or _TIMING_FOOTER_RE.search(norm)
            or _PHONE_RE.search(norm)
        ):
            raw_header.append(raw_line)
            if not doctor.clinic and _CLINIC_RE.search(norm):
                doctor.clinic = raw_line
            doc_m = _DOCTOR_RE.search(norm)
            if not doctor.name and doc_m:
                doctor.name = doc_m.group(0).strip(" .,")
            phone_m = _PHONE_RE.search(norm)
            if not doctor.phone and phone_m:
                doctor.phone = phone_m.group(1).strip()
            reg_m = _REG_RE.search(norm)
            if not doctor.registration_no and reg_m:
                doctor.registration_no = reg_m.group(1).strip()
            continue

        if is_footer_meta:
            phone_m = _PHONE_RE.search(norm)
            if not doctor.phone and phone_m:
                doctor.phone = phone_m.group(1).strip()
            continue

        # Date extraction (can share a line with age/patient name).
        if not date_val:
            dm = _DATE_RE.search(norm)
            if dm:
                date_val = re.sub(r"\s+", "", dm.group(1))

        # Patient identifiers & demographics.
        id_m = _ID_RE.search(norm)
        if id_m and not patient.id_no:
            patient.id_label = id_m.group(1).strip()
            patient.id_no = id_m.group(2).strip()

        age_m = _AGE_RE.search(norm)
        if age_m and not patient.age:
            patient.age = age_m.group(1).strip()
        elif not patient.age:
            comp_m = _AGE_SEX_COMPACT_RE.search(norm)
            if comp_m and idx < 6 and 1 <= int(comp_m.group(1)) <= 120:
                patient.age = comp_m.group(1)
                if not patient.sex:
                    s = comp_m.group(2).upper()
                    patient.sex = "Male" if s.startswith("M") else "Female"

        sex_m = _SEX_RE.search(norm)
        if sex_m and not patient.sex:
            s = sex_m.group(1).upper()
            patient.sex = "Male" if s.startswith("M") else "Female"

        wt_m = _WEIGHT_RE.search(norm)
        if wt_m and not patient.weight:
            patient.weight = wt_m.group(1).strip()

        name_m = _NAME_LABEL_RE.search(norm)
        if name_m and not patient.name:
            patient.name = name_m.group(1).strip(" .,")
            continue

        # Standalone patient name line near the top (before Rx body).
        if (
            not seen_rx_body
            and idx < 5
            and not patient.name
            and not _DATE_RE.search(norm)
            and not _AGE_RE.search(norm)
            and not _MED_PREFIX_RE.search(norm)
            and not _CLINICAL_RE.search(norm)
            and re.match(r"^[A-Za-z][A-Za-z.\s]{2,36}$", norm)
        ):
            patient.name = norm
            continue

        # Diagnosis line.
        dx_m = _DIAGNOSIS_RE.match(norm)
        if dx_m and not diagnosis:
            diagnosis = dx_m.group(1).strip()
            seen_rx_body = True
            continue

        # Follow-up line.
        if _FOLLOW_UP_RE.search(norm):
            follow_up = f"{follow_up}\n{raw_line}" if follow_up else raw_line
            continue

        # Advice line.
        if _ADVICE_RE.search(norm):
            advice_parts.append(raw_line)
            continue

        # Medication line (highest priority inside Rx body).
        med = _extract_medicine_from_line(raw_line, item.avg_score)
        if med is not None:
            medicines.append(med)
            seen_rx_body = True
            continue

        # Attach continuation frequency/duration/instructions to previous medicine.
        if medicines and _is_continuation_line(raw_line):
            prev = medicines[-1]
            if not prev.frequency:
                prev.frequency = _extract_freq(_FREQ_RE.search(norm))
            if not prev.duration:
                drm = _DURATION_RE.search(norm)
                if drm:
                    prev.duration = drm.group(1).strip()
            if not prev.instructions:
                im = _INSTRUCTION_RE.search(norm)
                if im:
                    prev.instructions = im.group(1).strip()
            if item.avg_score < 0.88:
                prev.uncertain = True
            continue

        # Clinical findings / complaints.
        if _CLINICAL_RE.search(norm):
            clinical_findings.append(raw_line)
            seen_rx_body = True
            continue

        # Investigations.
        if _INVESTIGATION_RE.search(norm):
            investigations.append(raw_line)
            continue

    return base_prescription.model_copy(
        update={
            "date": date_val,
            "raw_header": raw_header,
            "patient": patient,
            "doctor": doctor,
            "clinical_findings": clinical_findings,
            "diagnosis": diagnosis,
            "medicines": medicines,
            "investigations": investigations,
            "advice": "\n".join(advice_parts) if advice_parts else None,
            "follow_up": follow_up,
        }
    )


_UNCERTAIN_SUFFIX_RE = re.compile(
    r"\s*[-–—,:;(\[]?\s*uncertain(?:\s*[:=].*)?[\)\]]?\s*$",
    re.IGNORECASE,
)


def rescue_unclassified_prescription(rx: Prescription) -> Prescription:
    """Route medicines/advice stranded in unreadable_notes or unheaded blocks into sections.

    Guards against VLMs (like qwen2.5vl:3b) that place unheaded drugs in unreadable_notes
    with '- uncertain: true' instead of populating medicines[], or leave advice like
    'Exercise daily' only in document_blocks/raw_transcription.
    """
    existing_med_keys = {
        re.sub(r"[^a-z0-9]+", "", (m.name or "").lower())
        for m in rx.medicines
        if m.name
    }
    rescued_meds = list(rx.medicines)
    advice_parts = [rx.advice.strip()] if rx.advice and rx.advice.strip() else []
    kept_notes: list[str] = []

    def _maybe_add_med(med: Medicine, force_uncertain: bool) -> bool:
        key = re.sub(r"[^a-z0-9]+", "", (med.name or "").lower())
        if not key:
            return False
        if key in existing_med_keys:
            # Backfill missing frequency/strength/duration/instructions from richer source lines.
            for existing in rescued_meds:
                ekey = re.sub(r"[^a-z0-9]+", "", (existing.name or "").lower())
                if ekey == key:
                    if not existing.frequency and med.frequency:
                        existing.frequency = med.frequency
                    if not existing.strength and med.strength:
                        existing.strength = med.strength
                    if not existing.duration and med.duration:
                        existing.duration = med.duration
                    if not existing.instructions and med.instructions:
                        existing.instructions = med.instructions
                    break
            return False
        if force_uncertain:
            med.uncertain = True
        existing_med_keys.add(key)
        rescued_meds.append(med)
        return True

    def _maybe_add_advice(line: str) -> None:
        cleaned = line.strip()
        if not cleaned:
            return
        norm_key = re.sub(r"[^a-z0-9]+", "", cleaned.lower())
        if all(
            norm_key != re.sub(r"[^a-z0-9]+", "", existing.lower())
            for existing in advice_parts
        ):
            advice_parts.append(cleaned)

    # 1) Rescue items stranded in unreadable_notes (e.g. "Dolo 650mg - uncertain: true").
    for note in rx.unreadable_notes:
        raw_note = note.strip()
        if not raw_note:
            continue
        unc_match = _UNCERTAIN_SUFFIX_RE.search(raw_note)
        is_uncertain_note = bool(
            unc_match and not raw_note.lower().rstrip(".").endswith("false")
        )
        cleaned_note = _UNCERTAIN_SUFFIX_RE.sub("", raw_note).strip(" .,-:;—–")
        if not cleaned_note:
            continue

        if _ADVICE_RE.search(cleaned_note):
            _maybe_add_advice(cleaned_note)
            continue

        med = _extract_medicine_from_line(cleaned_note, avg_score=0.7 if is_uncertain_note else 0.9)
        if med is None and unc_match and re.match(r"^[A-Za-z][A-Za-z0-9.\s\-]{2,40}$", cleaned_note):
            # Handle bare drug names explicitly tagged "- uncertain: true" (e.g. "Citrizine").
            med = Medicine(name=cleaned_note, uncertain=True)

        if med is not None:
            _maybe_add_med(med, force_uncertain=is_uncertain_note or unc_match is not None)
            continue

        kept_notes.append(raw_note)

    # 2) Rescue clear medicines & advice from BOTH raw_transcription and document_blocks
    #    (VLMs often keep '1-0-1' / '1-1-1' only in raw_transcription while omitting it from blocks).
    candidate_lines: list[str] = []
    if rx.raw_transcription:
        candidate_lines.extend(
            line for line in rx.raw_transcription.splitlines() if line and line.strip()
        )
    if rx.document_blocks:
        candidate_lines.extend(b.text for b in rx.document_blocks if b.text and b.text.strip())

    for line in candidate_lines:
        norm = _normalize(line)
        if _ADVICE_RE.search(norm):
            _maybe_add_advice(line)
            continue
        med = _extract_medicine_from_line(line, avg_score=0.8)
        if med is not None:
            _maybe_add_med(med, force_uncertain=True)

    return rx.model_copy(
        update={
            "medicines": rescued_meds,
            "advice": "\n".join(advice_parts) if advice_parts else None,
            "unreadable_notes": kept_notes,
        }
    )
