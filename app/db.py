"""SQLite persistence layer using SQLModel."""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import JSON, Column, Engine
from sqlmodel import Field, Session, SQLModel, create_engine, select

from app.schemas import CustomTemplateConfig, JobStatus, SavedCustomTemplate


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
    custom_template_id: str | None = None
    error: str | None = None
    backend: str | None = None
    model: str | None = None
    duration_ms: int | None = None
    created_at: datetime = Field(default_factory=utcnow, index=True)
    updated_at: datetime = Field(default_factory=utcnow)


class TemplateConfig(SQLModel, table=True):
    """Persisted user-customized doctor prescription template configuration."""

    __tablename__ = "template_configs"

    id: str = Field(primary_key=True, default="default")
    config_json: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=utcnow)


def load_custom_template_config(
    engine: Engine,
    template_id: str | None = None,
) -> CustomTemplateConfig:
    """Load saved custom template config by ID (or 'default'), returning defaults if absent."""
    with Session(engine) as session:
        record = None
        if template_id and template_id != "default":
            record = session.get(TemplateConfig, template_id)
        if record is None:
            record = session.get(TemplateConfig, "default")
        if record is None:
            return CustomTemplateConfig()
        return CustomTemplateConfig.model_validate(record.config_json)


def save_custom_template_config(
    engine: Engine,
    config: CustomTemplateConfig,
) -> CustomTemplateConfig:
    """Persist custom template config into SQLite."""
    payload = config.model_dump()
    now = utcnow()
    with Session(engine) as session:
        record = session.get(TemplateConfig, "default")
        if record is None:
            record = TemplateConfig(id="default", config_json=payload, updated_at=now)
        else:
            record.config_json = payload
            record.updated_at = now
        session.add(record)
        session.commit()
    return config


def reset_custom_template_config(engine: Engine) -> CustomTemplateConfig:
    """Delete saved custom template config and return defaults."""
    with Session(engine) as session:
        record = session.get(TemplateConfig, "default")
        if record is not None:
            session.delete(record)
            session.commit()
    return CustomTemplateConfig()


def _record_to_saved_template(record: TemplateConfig) -> SavedCustomTemplate:
    return SavedCustomTemplate(
        id=record.id,
        config=CustomTemplateConfig.model_validate(record.config_json),
        updated_at=record.updated_at,
    )


def list_saved_custom_templates(engine: Engine) -> list[SavedCustomTemplate]:
    """List all saved reusable custom templates newest-first."""
    with Session(engine) as session:
        stmt = (
            select(TemplateConfig)
            .where(TemplateConfig.id != "default")
            .order_by(TemplateConfig.updated_at.desc())  # type: ignore[attr-defined]
        )
        records = session.exec(stmt).all()
        return [_record_to_saved_template(rec) for rec in records]


def get_saved_custom_template(
    engine: Engine,
    template_id: str,
) -> SavedCustomTemplate | None:
    """Fetch one saved reusable custom template by ID."""
    if not template_id or template_id == "default":
        return None
    with Session(engine) as session:
        record = session.get(TemplateConfig, template_id)
        return _record_to_saved_template(record) if record is not None else None


def create_saved_custom_template(
    engine: Engine,
    config: CustomTemplateConfig,
) -> SavedCustomTemplate:
    """Save a new reusable custom template into the library."""
    tpl_id = f"tpl-{uuid.uuid4().hex[:12]}"
    now = utcnow()
    payload = config.model_dump()
    with Session(engine) as session:
        record = TemplateConfig(id=tpl_id, config_json=payload, updated_at=now)
        session.add(record)
        session.commit()
        session.refresh(record)
        return _record_to_saved_template(record)


def update_saved_custom_template(
    engine: Engine,
    template_id: str,
    config: CustomTemplateConfig,
) -> SavedCustomTemplate | None:
    """Update an existing saved reusable custom template."""
    if not template_id or template_id == "default":
        return None
    payload = config.model_dump()
    now = utcnow()
    with Session(engine) as session:
        record = session.get(TemplateConfig, template_id)
        if record is None:
            return None
        record.config_json = payload
        record.updated_at = now
        session.add(record)
        session.commit()
        session.refresh(record)
        return _record_to_saved_template(record)


def delete_saved_custom_template(engine: Engine, template_id: str) -> bool:
    """Delete a saved reusable custom template and unlink jobs referencing it."""
    if not template_id or template_id == "default":
        return False
    with Session(engine) as session:
        record = session.get(TemplateConfig, template_id)
        if record is None:
            return False
        jobs = session.exec(select(Job).where(Job.custom_template_id == template_id)).all()
        for job in jobs:
            job.custom_template_id = None
            session.add(job)
        session.delete(record)
        session.commit()
        return True


def create_db_engine(db_path: Path) -> Engine:
    """Create SQLAlchemy engine for the SQLite database file."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )


def init_db(engine: Engine) -> None:
    """Create database tables if they do not exist and apply column migrations."""
    SQLModel.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(jobs)")}
            if "custom_template_id" not in cols:
                conn.exec_driver_sql("ALTER TABLE jobs ADD COLUMN custom_template_id TEXT")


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
