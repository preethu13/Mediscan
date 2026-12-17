# Architecture & Design Decisions — Rx Digitizer

## ADR-001: Decouple Extraction and Rendering via One JSON Schema
- **Decision:** All vision backends emit `Prescription` (Pydantic v2); all HTML previews, PDFs, DOCX files, and JPEGs render solely from `edited_json`.
- **Why:** Allows swapping Ollama/vLLM/Gemini models or adding new document templates without coupling prompt logic to layout code.
- **Alternatives:** Generating HTML/Markdown directly from the VLM (rejected: brittle layout, hard to edit line-by-line, impossible to render clean DOCX/JPEG).

## ADR-002: Serialize CPU Inference with `asyncio.Semaphore(1)`
- **Decision:** Limit concurrent `Extractor.extract()` pipeline executions to 1 using a process-wide `asyncio.Semaphore(1)` and FastAPI `BackgroundTasks`.
- **Why:** On an 8 GB RAM CPU machine, running multiple vision-language inferences concurrently causes severe memory thrashing and timeouts.
- **Alternatives:** Celery + Redis workers (rejected for MVP complexity; documented in `ROADMAP.md`).

## ADR-003: Keep `extracted_json` Separate from `edited_json`
- **Decision:** Store immutable `extracted_json` alongside mutable `edited_json` on the `jobs` table.
- **Why:** Provides an audit trail of AI output vs. human edits and enables future accuracy evaluation from real user corrections.
- **Alternatives:** Single mutable JSON column (rejected: loses baseline comparison).

## ADR-004: Multi-Page PDF Handling via Per-Page Extraction + Merge
- **Decision:** Rasterize PDFs up to 3 pages (`MAX_PDF_PAGES = 3`), preprocess each page (`page_0.jpg`..`page_2.jpg`), run extraction per page, and merge into one `Prescription` while exposing `?page=N` on `/api/jobs/{id}/original` for the left-pane viewer.
- **Why:** Fits the single `Prescription` schema cleanly while preserving every page in the side-by-side image viewer.
- **Alternatives:** Separate child `job_pages` table with per-page schemas (rejected as overkill for 1–3 page prescriptions in the MVP).

## ADR-005: WeasyPrint for PDF with PyMuPDF `Story` Fallback
- **Decision:** Use WeasyPrint for HTML-to-PDF rendering in Docker/Linux/macOS, and automatically fall back to `pymupdf.Story` if WeasyPrint's native GTK/Pango libraries (`libgobject-2.0-0`) are absent during local `uvicorn` execution on Windows.
- **Why:** Ensures `docker compose up` uses full WeasyPrint CSS fidelity while `uvicorn` and `pytest` also run cleanly out-of-the-box on Windows without manual GTK installers.
- **Alternatives:** Hard-fail on Windows without GTK (rejected: breaks local `uvicorn` rule); ReportLab-only PDF (rejected: duplicates HTML/CSS templates).

## ADR-006: Tailwind CDN + Alpine.js Without a Frontend Build Step
- **Decision:** Serve Jinja2 templates enhanced with Alpine.js and Tailwind CSS.
- **Why:** Zero Node/Vite toolchain required, instant edits, tiny codebase, easy Docker build.
- **Alternatives:** React/Next.js SPA (rejected for MVP scope).

## ADR-007: Default `plain` ("Exact / As Written") Template Alongside `classic` and `modern`
- **Decision:** Add optional verbatim fields (`raw_header`, `patient.id_no`, `clinical_findings`, `raw_transcription`) to `Prescription` and default new jobs to the unstyled `plain` template, while keeping `classic` and `modern` templates available.
- **Why:** Many clinical prescriptions contain free-form history/vitals lines (`C/o`, `O/E`, `BP`, `PR`) and exact shorthand that users want preserved verbatim in preview and exports without synthetic tables or rewording.
- **Alternatives:** Forcing all prescriptions solely into a 6-column medication grid (rejected: loses verbatim formatting and drops non-medicine clinical lines).
