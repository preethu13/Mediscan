# Architecture — Rx Digitizer

## 1. System Overview

Rx Digitizer decouples **AI vision extraction** from **document rendering** via a single validated JSON schema (`Prescription`). All HTML previews, PDFs, DOCX files, and JPEGs are generated on demand from the user's latest saved `edited_json`.

```
Browser (Next.js / React + Tailwind v4 + SWR UI served from frontend/out)
   │  upload / poll (1.5s) / PATCH (600ms debounce) / download
   ▼
FastAPI Application (app/main.py)
   ├── Routers: jobs.py, exports.py, health.py
   ├── Middleware: Security Headers (CSP, nosniff, X-Frame-Options), same-origin CORS
   ├── Background Pipeline (app/services/pipeline.py)
   │     1. Validate magic bytes + size + integrity (app/services/validation.py)
   │     2. Rasterize PDF up to 3 pages (PyMuPDF)
   │     3. Preprocess image (OpenCV: EXIF, downscale, denoise, CLAHE, deskew)
   │     4. Serialize inference via asyncio.Semaphore(1)
   │     5. Extractor.extract() -> Ollama (CPU) | OpenAI-compatible | Gemini
   │     6. Validate & coerce JSON (Pydantic v2, 1 retry on invalid JSON)
   │     7. Persist extracted_json & edited_json
   ├── Retention Loop (app/services/retention.py) -> hourly cleanup > RETENTION_DAYS
   ├── Storage Interface (app/storage/) -> LocalStorage (disk) | S3Storage (boto3)
   ├── Database (app/db.py) -> SQLite via SQLModel (jobs table)
   └── Renderers (app/render/)
         ├── HTML Preview: Jinja2 (classic.html / modern.html)
         ├── PDF: WeasyPrint (with PyMuPDF Story fallback if GTK/Pango absent locally)
         ├── JPEG: PyMuPDF renders PDF page 1 at 150 DPI
         └── DOCX: python-docx
```

## 2. Request & Processing Flow

1. **Upload (`POST /api/jobs`)**:
   - Reads up to `MAX_UPLOAD_MB + 1` bytes.
   - Validates magic bytes (JPEG, PNG, WEBP, PDF) and structural integrity.
   - Images are re-encoded with Pillow to strip EXIF/metadata; PDFs are validated for page count and absence of encryption.
   - Generates a UUID `job_id`, saves the sanitized original under `jobs/{job_id}/original.<ext>`, inserts a `queued` row in SQLite, schedules `run_job_pipeline` as a `BackgroundTask`, and returns `202 Accepted`.

2. **Background Pipeline (`run_job_pipeline`)**:
   - Transitions job to `preprocessing`.
   - Rasterizes PDFs (first 3 pages) and runs OpenCV preprocessing on each page (`page_0.jpg`, `page_1.jpg`, ...).
   - Acquires `_INFERENCE_SEMAPHORE = asyncio.Semaphore(1)` so CPU inference never thrashes RAM by running multiple VLM inferences concurrently.
   - Transitions job to `extracting` and calls `Extractor.extract(page_bytes)` per page, merging multi-page prescriptions.
   - Saves both `extracted_json` (immutable audit baseline) and `edited_json` (editable copy), records `backend`, `model`, and `duration_ms`, and marks `ready`.

3. **Review & Editing (`GET` / `PATCH /api/jobs/{id}`)**:
   - The browser polls every 1.5 s until `status` is `ready` or `failed`.
   - User edits in the right pane are debounced by 600 ms and persisted via `PATCH /api/jobs/{id}`.
   - Switching to the **Preview** tab or changing template reloads `/api/jobs/{id}/preview?template=...` from the latest saved `edited_json`.

4. **On-Demand Export (`GET /api/jobs/{id}/download`)**:
   - Renders PDF, DOCX, or JPEG dynamically from `edited_json` so exports never serve stale cached artifacts.

## 3. Concurrency & Reliability Notes

- **Single-process inference serialization:** `_INFERENCE_SEMAPHORE` limits concurrent model invocations to 1. FastAPI remains responsive for uploads, polling, editing, and downloads because blocking OpenCV/PDF/DOCX/WeasyPrint work runs in `asyncio.to_thread`.
- **Startup crash recovery:** During FastAPI lifespan startup, `recover_stuck_jobs()` resets any job left in `queued`, `preprocessing`, or `extracting` to `failed` with a clear retry message so no job stays stuck indefinitely after a server restart.
- **Database concurrency:** SQLite uses `check_same_thread=False` with short-lived `Session(engine)` scopes per operation.
