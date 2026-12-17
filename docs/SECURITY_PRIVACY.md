# Security & Privacy — Rx Digitizer

> **Medical Device Disclaimer:** Rx Digitizer is an assistive transcription tool and **is not a certified medical device** (not CDSCO/FDA/CE cleared). All extracted fields are AI-generated drafts that a qualified human must verify against the original prescription before clinical, dispensing, or personal medical use.

## 1. Threat Model & Input Hardening

- **Magic-byte validation:** Uploads are inspected by binary magic bytes (`JPEG`, `PNG`, `WEBP`, `PDF`), never by filename extension or client `Content-Type` header.
- **Size and page caps:** Payloads larger than `MAX_UPLOAD_MB` (default `10 MB`) are rejected with `413`. PDFs are capped to `3` pages (`MAX_PDF_PAGES = 3`) and encrypted PDFs are rejected (`400`).
- **Metadata stripping & re-encoding:** Uploaded images are decoded and re-encoded via Pillow (`EXIF` orientation applied and metadata stripped), neutralizing polyglot payloads and stripping camera GPS/device metadata. PDFs are rasterized to JPEG images via PyMuPDF before extraction.
- **Path-traversal safety:** Server-generated UUIDs (`jobs/{job_id}/original.<ext>`) are used for all storage keys and `LocalStorage` verifies every resolved path remains inside the configured root directory.

## 2. Privacy & Logging Controls

- **Zero PHI in logs:** Application loggers record only `job_id`, `status`, `duration_ms`, `mime`, `page_count`, and exception class names. Patient names, doctor names, diagnoses, medications, and raw LLM text are never logged.
- **Local-first default:** With `BACKEND=ollama` and `STORAGE_BACKEND=local`, zero prescription images or text leave the host machine.
- **Hosted-backend disclosure:** If `BACKEND=gemini` or a remote `OPENAI_COMPAT_URL` is configured, `/healthz` and the web UI banner explicitly notify the user that uploaded prescription images leave the machine.

## 3. HTTP Security Headers & CORS

- `X-Content-Type-Options: nosniff` on all responses and served uploads.
- `Referrer-Policy: no-referrer`
- `X-Frame-Options: SAMEORIGIN` (allows same-origin preview iframe while blocking external clickjacking).
- `Content-Security-Policy` restricting `default-src`, `frame-src`, and `connect-src` to `'self'`.
- Same-origin CORS policy (`allow_origins=[]`).

## 4. Data Flow & Retention

1. Original upload and preprocessed page JPEGs are written to the configured `Storage` (`./data/uploads` or S3 bucket).
2. Extracted and edited JSON payloads live in SQLite (`./data/rx_digitizer.db`).
3. **Manual delete (`DELETE /api/jobs/{id}`):** Immediately removes the SQLite row and deletes all storage objects under `jobs/{job_id}/`.
4. **Automatic retention (`RETENTION_DAYS`, default `7`):** Runs on startup and hourly in the background (`app/services/retention.py`) to delete expired jobs and their storage artifacts.

## 5. DPDP Act (India) Considerations

For deployments processing prescriptions of individuals in India under the **Digital Personal Data Protection Act (DPDP Act, 2023)**:

- **Data Minimization & Purpose Limitation:** Rx Digitizer stores only the prescription image and structured transcription fields needed to generate the user's export, with no analytics, advertising trackers, or third-party telemetry.
- **Storage Limitation:** `RETENTION_DAYS` automatically purges jobs and uploaded files after 7 days by default; manual deletion removes records immediately.
- **Consent & Notice:** When operated by a clinic or pharmacy on behalf of patients, the Data Fiduciary should obtain clear patient notice/consent before digitizing records and keep `BACKEND=ollama` (local processing) or obtain explicit consent if enabling a hosted LLM backend (`gemini` / remote `openai_compat`).
- **Security Safeguards:** Enable disk encryption at rest, restrict host/network access (since the MVP has no built-in login), and run behind TLS (reverse proxy) if exposed beyond `localhost`.
