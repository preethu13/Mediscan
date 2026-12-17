# Product Requirements Document (PRD) — Rx Digitizer

*Single-user MVP · CPU-only · Open-source models*

## 1. Problem Statement

Handwritten and printed medical prescriptions are difficult to decipher, share, store, and reuse. Clinic staff, pharmacy staff, and patients frequently retype paper prescriptions manually, which is slow and error-prone.

## 2. Target Users (MVP)

- **Clinic staff** digitizing paper visit records for archival or patient handoff.
- **Pharmacy staff** reading incoming prescriptions before dispensing.
- **Patients** organizing personal medical records into clean, searchable digital copies.

The MVP serves **one user at a time** with no authentication or multi-tenancy.

## 3. Goals & Non-Goals

### Goals
- Accept an uploaded photo, scan, or PDF and return a structured digital prescription within ~90 seconds on an 8 GB RAM CPU-only machine.
- Display the original image side by side with the generated prescription for line-by-line verification.
- Allow editing every field, adding/removing/reordering medicines, highlighting uncertain entries, switching templates, and exporting to PDF, DOCX, or JPEG.
- Rely exclusively on free, open-source components by default with zero outbound network calls.

### Non-Goals (MVP)
- User authentication, role-based access control, or multi-tenancy.
- Billing or subscription management.
- Drug-interaction checking or clinical decision support.
- Legal e-prescription signing or regulatory compliance certification.
- Native iOS/Android apps (responsive mobile web with camera capture is provided instead).

## 4. User Stories

1. As a user, I can drag and drop a photo or PDF, choose a file, or capture via mobile camera, and watch real-time processing progress.
2. As a user, I can view the original prescription alongside the generated digital draft so I can verify every line.
3. As a user, I can edit any field, add/remove/reorder medication rows, and clearly see uncertain fields flagged by the model.
4. As a user, I can switch between two templates (**Classic** and **Modern**) with live preview and download PDF, DOCX, or JPEG.
5. As a user, I can reopen recent jobs from history and permanently delete jobs when no longer needed.

## 5. Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-1 | Upload JPEG, PNG, WEBP, or PDF up to 10 MB (`MAX_UPLOAD_MB`) via drag-and-drop, file picker, or camera capture (`capture="environment"`). |
| FR-2 | Validate file type using magic bytes (not file extension) and enforce size and structural integrity limits. |
| FR-3 | Rasterize PDFs up to the first 3 pages (`MAX_PDF_PAGES = 3`), creating page images for extraction and viewing. |
| FR-4 | Preprocess images with EXIF orientation fix, downscaling (`MAX_IMAGE_EDGE = 1280`), bilateral denoise, CLAHE luminance contrast, and optional deskew (1–15°) without binarizing. |
| FR-5 | Extract data into the fixed `Prescription` Pydantic schema with per-medicine `uncertain` flags and page `legibility` / `unreadable_notes`. |
| FR-6 | Track and expose job status (`queued`, `preprocessing`, `extracting`, `ready`, `failed`) for UI progress display. |
| FR-7 | Provide a side-by-side viewer with wheel zoom, drag pan, 90° rotation, reset, fit-to-width, and multi-page navigation. |
| FR-8 | Support full field editing, medicine row add/remove/reorder, and debounced autosave (`600 ms`) plus `Ctrl+S`. |
| FR-9 | Provide **Classic** and **Modern** HTML/print templates with live iframe preview. |
| FR-10 | Export edited prescriptions on demand as PDF, DOCX, or JPEG. |
| FR-11 | Maintain a job history drawer with thumbnail, name, timestamp, status, reopen, and in-page delete confirmation. |
| FR-12 | Automatically delete expired jobs and stored artifacts after `RETENTION_DAYS` (default `7`) and immediately on manual delete. |
| FR-13 | Display a persistent AI-draft verification disclaimer in the web UI, preview, and every exported document. |

## 6. Non-Functional Requirements

- **Performance:** Non-blocking FastAPI async endpoints; exports under 3 s; UI status polling at 1.5 s intervals; typical CPU inference under 90 s.
- **Reliability:** Jobs left in `queued`, `preprocessing`, or `extracting` at server startup are marked `failed` with a retryable message. Extraction enforces a 240 s timeout with one automatic retry on invalid JSON.
- **Privacy:** Local model + local storage by default (zero external network calls); zero PHI or prescription contents in logs.
- **Accessibility:** Keyboard navigable, WCAG AA contrast, responsive layout from 360 px width upward.
- **Portability:** Runs on Linux, macOS, and Windows via Docker Compose or local `uvicorn`.

## 7. Success Metrics

Measured using `scripts/evaluate.py` against at least 50 labeled sample prescriptions:
- Medicine-name accuracy >= 85% on printed prescriptions.
- Medicine-name accuracy >= 60% on handwritten prescriptions.
- Zero server crashes on malformed, renamed, or corrupt uploads.
- End-to-end latency under 90 s typical on CPU.
