"""Retention policy cleanup service."""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import Engine
from sqlmodel import Session, select

from app.db import Job, utcnow
from app.storage.base import Storage

logger = logging.getLogger("rx_digitizer.retention")


async def cleanup_expired_jobs(
    engine: Engine,
    storage: Storage,
    retention_days: int,
) -> int:
    """Delete jobs older than retention_days along with their stored artifacts."""
    if retention_days <= 0:
        return 0

    cutoff = utcnow() - timedelta(days=retention_days)
    with Session(engine) as session:
        stmt = select(Job).where(Job.created_at < cutoff)
        expired_jobs = session.exec(stmt).all()
        expired_ids = [job.id for job in expired_jobs]

    deleted_count = 0
    for job_id in expired_ids:
        await storage.delete_prefix(f"jobs/{job_id}/")
        with Session(engine) as session:
            job = session.get(Job, job_id)
            if job is not None:
                session.delete(job)
                session.commit()
                deleted_count += 1
        logger.info("job_id=%s action=retention_deleted", job_id)

    return deleted_count


async def retention_loop(
    engine: Engine,
    storage: Storage,
    retention_days: int,
    interval_seconds: int = 3600,
) -> None:
    """Periodically enforce retention cleanup in the background."""
    while True:
        try:
            await cleanup_expired_jobs(engine, storage, retention_days)
        except Exception as exc:
            logger.warning("retention_cleanup_error error_type=%s", type(exc).__name__)
        await asyncio.sleep(interval_seconds)
