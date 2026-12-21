"""Pydantic schemas for extracted prescriptions and API payloads."""

import re
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class JobStatus(StrEnum):
    """Lifecycle states for a digitization job."""

    QUEUED = "queued"
    PREPROCESSING = "preprocessing"
    EXTRACTING = "extracting"
    READY = "ready"
    FAILED = "failed"


TemplateName = Literal["plain", "classic", "modern", "custom"]
ExportFormat = Literal["pdf", "docx", "jpg"]
CustomSectionId = Literal[
    "header",
    "patient",
    "clinical_findings",
    "diagnosis",
    "medicines",
    "investigations",
    "advice",
    "follow_up",
    "signature",
]

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_DATA_IMAGE_RE = re.compile(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")


class Patient(BaseModel):
    """Patient metadata extracted from a prescription."""

    name: str | None = None
    age: str | None = None
    sex: str | None = None
    weight: str | None = None
    id_label: str | None = None
    id_no: str | None = None


class Doctor(BaseModel):
    """Prescriber and clinic metadata."""

    name: str | None = None
    qualification: str | None = None
    registration_no: str | None = None
    clinic: str | None = None
    address: str | None = None
    phone: str | None = None


class Medicine(BaseModel):
    """Single medication line item."""

    name: str | None = None
    strength: str | None = None
    form: str | None = None
    dose: str | None = None
    frequency: str | None = None
    duration: str | None = None
    route: str | None = None
    instructions: str | None = None
    uncertain: bool = False

    @field_validator("uncertain", mode="before")
    @classmethod
    def _coerce_uncertain(cls, value: Any) -> bool:
        if value is None:
            return False
        return bool(value)


class DocumentBlock(BaseModel):
    """Single visual line/block preserving original alignment, size, weight, and indent."""

    text: str = ""
    align: Literal["left", "center", "right"] = "left"
    size: Literal["xs", "sm", "md", "lg"] = "md"
    bold: bool = False
    indent: int = 0
    group: str | None = None

    @field_validator("text", mode="before")
    @classmethod
    def _coerce_text(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("align", mode="before")
    @classmethod
    def _coerce_align(cls, value: Any) -> str:
        return value if value in ("left", "center", "right") else "left"

    @field_validator("size", mode="before")
    @classmethod
    def _coerce_size(cls, value: Any) -> str:
        return value if value in ("xs", "sm", "md", "lg") else "md"

    @field_validator("bold", mode="before")
    @classmethod
    def _coerce_bold(cls, value: Any) -> bool:
        return False if value is None else bool(value)

    @field_validator("indent", mode="before")
    @classmethod
    def _coerce_indent(cls, value: Any) -> int:
        if value is None:
            return 0
        try:
            return max(0, min(6, int(value)))
        except (TypeError, ValueError):
            return 0

    @field_validator("group", mode="before")
    @classmethod
    def _coerce_group(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned if cleaned else None


class Prescription(BaseModel):
    """Structured prescription output shared across extraction, editing, and rendering."""

    date: str | None = None
    raw_header: list[str] = Field(default_factory=list)
    patient: Patient = Field(default_factory=Patient)
    doctor: Doctor = Field(default_factory=Doctor)
    clinical_findings: list[str] = Field(default_factory=list)
    diagnosis: str | None = None
    medicines: list[Medicine] = Field(default_factory=list)
    investigations: list[str] = Field(default_factory=list)
    advice: str | None = None
    follow_up: str | None = None
    raw_transcription: str | None = None
    document_blocks: list[DocumentBlock] = Field(default_factory=list)
    legibility: Literal["high", "medium", "low"] = "medium"
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    unreadable_notes: list[str] = Field(default_factory=list)

    @field_validator("patient", mode="before")
    @classmethod
    def _coerce_patient(cls, value: Any) -> Any:
        return {} if value is None else value

    @field_validator("doctor", mode="before")
    @classmethod
    def _coerce_doctor(cls, value: Any) -> Any:
        return {} if value is None else value

    @field_validator(
        "raw_header",
        "clinical_findings",
        "medicines",
        "investigations",
        "document_blocks",
        "unreadable_notes",
        mode="before",
    )
    @classmethod
    def _coerce_list(cls, value: Any) -> Any:
        return [] if value is None else value

    @field_validator("legibility", mode="before")
    @classmethod
    def _coerce_legibility(cls, value: Any) -> Any:
        return "medium" if value is None else value


class JobCreatedResponse(BaseModel):
    """Response returned when a new job is accepted."""

    job_id: str


class JobSummary(BaseModel):
    """Lightweight job entry for history listing."""

    id: str
    status: JobStatus
    original_name: str
    template: TemplateName
    custom_template_id: str | None = None
    created_at: datetime
    updated_at: datetime
    page_count: int = 1
    error: str | None = None


class JobDetail(BaseModel):
    """Full job representation returned by GET /api/jobs/{id}."""

    id: str
    status: JobStatus
    original_name: str
    mime: str
    template: TemplateName
    custom_template_id: str | None = None
    edited_json: Prescription | None = None
    error: str | None = None
    backend: str | None = None
    model: str | None = None
    duration_ms: int | None = None
    page_count: int = 1
    hosted_backend: bool = False
    created_at: datetime
    updated_at: datetime


class JobPatchRequest(BaseModel):
    """Request body for PATCH /api/jobs/{id}."""

    edited_json: Prescription | None = None
    template: TemplateName | None = None
    custom_template_id: str | None = None


class ErrorDetail(BaseModel):
    """Consistent API error envelope."""

    code: str
    message: str
    job_id: str | None = None


class HealthResponse(BaseModel):
    """Liveness and extractor reachability report."""

    status: Literal["ok", "degraded"]
    backend: str
    model: str
    extractor_reachable: bool
    storage_backend: str
    hosted_backend: bool
    max_upload_mb: int = 10


class CustomSectionConfig(BaseModel):
    """Single reorderable/toggleable section inside a custom doctor template."""

    id: CustomSectionId
    label: str
    visible: bool = True


def default_custom_sections() -> list[CustomSectionConfig]:
    """Return default section order and labels for a custom doctor template."""
    return [
        CustomSectionConfig(id="header", label="Clinic Header", visible=True),
        CustomSectionConfig(id="patient", label="Patient Details", visible=True),
        CustomSectionConfig(id="clinical_findings", label="Clinical Notes", visible=True),
        CustomSectionConfig(id="diagnosis", label="Diagnosis", visible=True),
        CustomSectionConfig(id="medicines", label="Rx — Medications", visible=True),
        CustomSectionConfig(id="investigations", label="Investigations", visible=True),
        CustomSectionConfig(id="advice", label="Advice", visible=True),
        CustomSectionConfig(id="follow_up", label="Follow-up", visible=True),
        CustomSectionConfig(id="signature", label="Doctor Signature", visible=True),
    ]


class CustomTemplateConfig(BaseModel):
    """User-customizable doctor prescription template stored on the server."""

    name: str = "My Clinic Template"
    clinic_title: str | None = None
    subtitle: str | None = None
    doctor_line: str | None = None
    contact_line: str | None = None
    footer_note: str | None = None
    signature_text: str | None = None
    logo_data_url: str | None = None
    banner_data_url: str | None = None
    header_align: Literal["left", "center", "split"] = "split"
    logo_position: Literal["left", "center", "right"] = "left"
    logo_size_px: int = Field(default=64, ge=28, le=140)
    accent_color: str = "#0B7A75"
    font_family: Literal["sans", "serif"] = "sans"
    medicines_style: Literal["table", "list"] = "table"
    use_rx_header_fallback: bool = True
    sections: list[CustomSectionConfig] = Field(default_factory=default_custom_sections)

    @field_validator("accent_color", mode="before")
    @classmethod
    def _validate_accent(cls, value: Any) -> str:
        if isinstance(value, str) and _HEX_COLOR_RE.match(value.strip()):
            return value.strip()
        return "#0B7A75"

    @field_validator("logo_data_url", "banner_data_url", mode="before")
    @classmethod
    def _validate_data_url(cls, value: Any) -> str | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, str) and _DATA_IMAGE_RE.match(value.strip()):
            return value.strip()
        raise ValueError("Template image must be a sanitized PNG, JPEG, or WEBP data URL.")

    @field_validator("sections", mode="before")
    @classmethod
    def _coerce_sections(cls, value: Any) -> Any:
        if not value:
            return default_custom_sections()
        return value


class SavedCustomTemplate(BaseModel):
    """Named reusable custom doctor prescription template in the saved library."""

    id: str
    config: CustomTemplateConfig
    updated_at: datetime
