"""Background digitization pipeline orchestrating preprocessing and AI extraction."""

import asyncio
import logging
import time

from sqlalchemy import Engine
from sqlmodel import Session

from app.config import Settings
from app.db import Job, utcnow
from app.extractors.base import ExtractionError, Extractor, get_extractor
from app.schemas import JobStatus, Prescription
from app.services.ocr_parser import rescue_unclassified_prescription
from app.services.preprocess import PreprocessingError, preprocess_image, rasterize_pdf
from app.storage.base import Storage

logger = logging.getLogger("rx_digitizer.pipeline")

# Serialize CPU inference across background jobs
_INFERENCE_SEMAPHORE = asyncio.Semaphore(1)


def merge_prescriptions(pages: list[Prescription]) -> Prescription:
    """Combine multi-page Prescription extractions into one Prescription."""
    if not pages:
        return Prescription()
    if len(pages) == 1:
        return pages[0]

    merged = pages[0].model_copy(deep=True)
    for page in pages[1:]:
        if not merged.date and page.date:
            merged.date = page.date
        if not merged.raw_header and page.raw_header:
            merged.raw_header = list(page.raw_header)
        for field in ("name", "age", "sex", "weight", "id_label", "id_no"):
            if not getattr(merged.patient, field) and getattr(page.patient, field):
                setattr(merged.patient, field, getattr(page.patient, field))
        for field in ("name", "qualification", "registration_no", "clinic", "address", "phone"):
            if not getattr(merged.doctor, field) and getattr(page.doctor, field):
                setattr(merged.doctor, field, getattr(page.doctor, field))
        merged.clinical_findings.extend(page.clinical_findings)
        if not merged.diagnosis and page.diagnosis:
            merged.diagnosis = page.diagnosis
        merged.medicines.extend(page.medicines)
        merged.investigations.extend(page.investigations)
        if not merged.advice and page.advice:
            merged.advice = page.advice
        elif merged.advice and page.advice:
            merged.advice = f"{merged.advice}\n{page.advice}"
        if not merged.follow_up and page.follow_up:
            merged.follow_up = page.follow_up
        if page.raw_transcription:
            if merged.raw_transcription:
                merged.raw_transcription = f"{merged.raw_transcription}\n\n{page.raw_transcription}"
            else:
                merged.raw_transcription = page.raw_transcription
        if page.document_blocks:
            if merged.document_blocks:
                from app.schemas import DocumentBlock

                merged.document_blocks.append(DocumentBlock(text=""))
            merged.document_blocks.extend(page.document_blocks)
        merged.unreadable_notes.extend(page.unreadable_notes)
        if page.legibility == "low" or (
            page.legibility == "medium" and merged.legibility == "high"
        ):
            merged.legibility = page.legibility
    return merged


def _update_job(
    engine: Engine,
    job_id: str,
    **fields: object,
) -> None:
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            return
        for key, value in fields.items():
            setattr(job, key, value)
        job.updated_at = utcnow()
        session.add(job)
        session.commit()


async def run_job_pipeline(
    job_id: str,
    settings: Settings,
    engine: Engine,
    storage: Storage,
    extractor: Extractor | None = None,
) -> None:
    """Run validation-to-extraction pipeline for a single job without logging PHI."""
    started = time.perf_counter()
    logger.info("job_id=%s status=started", job_id)

    try:
        with Session(engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                logger.warning("job_id=%s status=missing", job_id)
                return
            original_key = job.original_key
            mime = job.mime

        _update_job(engine, job_id, status=JobStatus.PREPROCESSING.value, error=None)
        logger.info("job_id=%s status=preprocessing", job_id)

        original_bytes = await storage.get(original_key)
        if mime == "application/pdf":
            raw_pages = await asyncio.to_thread(rasterize_pdf, original_bytes)
        else:
            raw_pages = [original_bytes]

        processed_pages: list[bytes] = []
        for idx, raw_page in enumerate(raw_pages):
            cleaned = await asyncio.to_thread(
                preprocess_image,
                raw_page,
                settings.max_image_edge,
            )
            page_key = f"jobs/{job_id}/page_{idx}.jpg"
            await storage.put(page_key, cleaned, content_type="image/jpeg")
            processed_pages.append(cleaned)

        processed_key = f"jobs/{job_id}/page_0.jpg"
        _update_job(
            engine,
            job_id,
            processed_key=processed_key,
            page_count=len(processed_pages),
        )

        active_extractor = extractor or get_extractor(settings)

        if _INFERENCE_SEMAPHORE.locked():
            _update_job(engine, job_id, status=JobStatus.QUEUED.value)
            logger.info("job_id=%s status=waiting_for_extractor", job_id)

        async with _INFERENCE_SEMAPHORE:
            with Session(engine) as session:
                if session.get(Job, job_id) is None:
                    logger.info("job_id=%s status=skipped_deleted", job_id)
                    return
            _update_job(engine, job_id, status=JobStatus.EXTRACTING.value)
            logger.info(
                "job_id=%s status=extracting backend=%s pages=%d",
                job_id,
                active_extractor.backend_name,
                len(processed_pages),
            )
            page_results: list[Prescription] = []
            for cleaned in processed_pages:
                with Session(engine) as session:
                    if session.get(Job, job_id) is None:
                        logger.info("job_id=%s status=skipped_deleted", job_id)
                        return
                page_results.append(await active_extractor.extract(cleaned))

        merged = rescue_unclassified_prescription(merge_prescriptions(page_results))
        payload = merged.model_dump()
        duration_ms = int((time.perf_counter() - started) * 1000)

        _update_job(
            engine,
            job_id,
            status=JobStatus.READY.value,
            extracted_json=payload,
            edited_json=payload,
            backend=active_extractor.backend_name,
            model=active_extractor.model_name,
            duration_ms=duration_ms,
            error=None,
        )
        logger.info("job_id=%s status=ready duration_ms=%d", job_id, duration_ms)

    except (PreprocessingError, ExtractionError, FileNotFoundError) as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        safe_msg = str(exc)
        _update_job(
            engine,
            job_id,
            status=JobStatus.FAILED.value,
            error=safe_msg,
            duration_ms=duration_ms,
        )
        logger.warning(
            "job_id=%s status=failed duration_ms=%d error_type=%s",
            job_id,
            duration_ms,
            type(exc).__name__,
        )
    except Exception as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        _update_job(
            engine,
            job_id,
            status=JobStatus.FAILED.value,
            error=f"Unexpected processing error ({type(exc).__name__}).",
            duration_ms=duration_ms,
        )
        logger.exception(
            "job_id=%s status=failed duration_ms=%d error_type=%s",
            job_id,
            duration_ms,
            type(exc).__name__,
        )
