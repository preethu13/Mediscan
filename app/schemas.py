"""Pydantic schemas for extracted prescriptions and API payloads."""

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


TemplateName = Literal["plain", "classic", "modern"]
ExportFormat = Literal["pdf", "docx", "jpg"]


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
