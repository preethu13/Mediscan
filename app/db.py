"""SQLite persistence layer using SQLModel."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import JSON, Column, Engine
from sqlmodel import Field, Session, SQLModel, create_engine, select

from app.schemas import JobStatus


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp for SQLModel UTCDateTime storage."""
    return datetime.now(UTC)


class Job(SQLModel, table=True):
    """Database record for a prescription digitization job."""

    __tablename__ = "jobs"

    id: str = Field(primary_key=True)
    status: str = Field(default=JobStatus.QUEUED.value, index=True)
    original_key: str
    processed_key: str | None = None
    page_count: int = Field(default=1)
    original_name: str
    mime: str
    extracted_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    edited_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    template: str = Field(default="plain")
    error: str | None = None
    backend: str | None = None
    model: str | None = None
    duration_ms: int | None = None
    created_at: datetime = Field(default_factory=utcnow, index=True)
    updated_at: datetime = Field(default_factory=utcnow)


def create_db_engine(db_path: Path) -> Engine:
    """Create SQLAlchemy engine for the SQLite database file."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )


def init_db(engine: Engine) -> None:
    """Create database tables if they do not exist."""
    SQLModel.metadata.create_all(engine)


def recover_stuck_jobs(engine: Engine) -> int:
    """Mark any jobs left in an active processing state after a crash as failed."""
    stuck_states = {
        JobStatus.QUEUED.value,
        JobStatus.PREPROCESSING.value,
        JobStatus.EXTRACTING.value,
    }
    now = utcnow()
    recovered = 0
    with Session(engine) as session:
        stmt = select(Job).where(Job.status.in_(stuck_states))  # type: ignore[attr-defined]
        jobs = session.exec(stmt).all()
        for job in jobs:
            job.status = JobStatus.FAILED.value
            job.error = "Processing was interrupted by a server restart. Please retry."
            job.updated_at = now
            session.add(job)
            recovered += 1
        if recovered:
            session.commit()
    return recovered
