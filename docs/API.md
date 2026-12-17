# API Specification — Rx Digitizer

All error responses use the consistent `ErrorDetail` JSON structure:

```json
{
  "code": "error_code",
  "message": "Human-readable explanation without any patient data.",
  "job_id": "optional-job-uuid"
}
```

## Endpoints

### `GET /healthz`
Returns service liveness and reachability of the configured extraction backend.

**Response `200 OK`**
```json
{
  "status": "ok",
  "backend": "ollama",
  "model": "qwen3-vl:4b",
  "extractor_reachable": true,
  "storage_backend": "local",
  "hosted_backend": false
}
```

---

### `POST /api/jobs`
Upload a prescription image (`JPEG`, `PNG`, `WEBP`) or `PDF` via `multipart/form-data` (`file` field).

**Response `202 Accepted`**
```json
{
  "job_id": "7b9a43d2-4d30-4f1e-9d8c-3d44f0a11234"
}
```

**Errors**
- `400 empty_file` / `corrupt_image` / `corrupt_pdf` / `encrypted_pdf` / `empty_pdf`
- `413 file_too_large` (exceeds `MAX_UPLOAD_MB`)
- `415 unsupported_media_type` (magic bytes are not JPEG, PNG, WEBP, or PDF)

---

### `GET /api/jobs`
List recent digitization jobs ordered newest-first (`limit` query param, default `50`, max `200`).

**Response `200 OK`**
```json
[
  {
    "id": "7b9a43d2-4d30-4f1e-9d8c-3d44f0a11234",
    "status": "ready",
    "original_name": "rx_photo.jpg",
    "template": "plain",
    "created_at": "2026-12-17T06:30:00",
    "updated_at": "2026-12-17T06:30:18",
    "page_count": 1,
    "error": null
  }
]
```

---

### `GET /api/jobs/{id}`
Retrieve full job metadata, status, and `edited_json` when `status == "ready"`.

**Response `200 OK`**
```json
{
  "id": "7b9a43d2-4d30-4f1e-9d8c-3d44f0a11234",
  "status": "ready",
  "original_name": "rx_photo.jpg",
  "mime": "image/jpeg",
  "template": "plain",
  "edited_json": {
    "date": "2026-12-17",
    "raw_header": ["City Care Clinic"],
    "patient": { "name": "Aarav Sharma", "age": "34 yrs", "sex": "M", "weight": "72 kg", "id_no": "UHID-10193" },
    "doctor": { "name": "Dr. Meera Nair", "qualification": "MBBS, MD", "registration_no": "KMC-44219", "clinic": "City Care Clinic", "address": null, "phone": null },
    "clinical_findings": ["C/o: cough, fever", "O/E - BP - 120/80"],
    "diagnosis": "Acute bronchitis",
    "medicines": [
      {
        "name": "Amoxicillin",
        "strength": "500 mg",
        "form": "Tablet",
        "dose": "1 tablet",
        "frequency": "twice daily (BD)",
        "duration": "5 days",
        "route": "Oral",
        "instructions": "After food",
        "uncertain": false
      }
    ],
    "investigations": ["CBC"],
    "advice": "Warm fluids",
    "follow_up": "Review after 5 days",
    "raw_transcription": "C/o: cough, fever\nO/E - BP - 120/80\nImp: Acute bronchitis\n\n1. Amoxicillin 500 mg BD x 5 days",
    "legibility": "medium",
    "unreadable_notes": []
  },
  "error": null,
  "backend": "ollama",
  "model": "qwen3-vl:4b",
  "duration_ms": 18420,
  "page_count": 1,
  "hosted_backend": false,
  "created_at": "2026-12-17T06:30:00",
  "updated_at": "2026-12-17T06:30:18"
}
```

**Errors**: `404 job_not_found`

---

### `PATCH /api/jobs/{id}`
Save edited prescription fields and/or template choice (`plain`, `classic`, or `modern`).

**Request**
```json
{
  "template": "modern",
  "edited_json": { "...": "full Prescription payload" }
}
```

**Response `200 OK`**: Returns updated `JobDetail`.  
**Errors**: `404 job_not_found`, `409 job_not_ready` (if patching `edited_json` before job is `ready`), `422 validation_error`.

---

### `POST /api/jobs/{id}/retry`
Re-queue a `failed` or `ready` job for re-extraction.

**Response `202 Accepted`**: `{ "job_id": "..." }`  
**Errors**: `404 job_not_found`, `409 job_in_progress`

---

### `DELETE /api/jobs/{id}`
Delete the job record from SQLite and remove all stored artifacts (`original` and rasterized pages) from storage.

**Response `200 OK`**
```json
{
  "deleted": true,
  "job_id": "7b9a43d2-4d30-4f1e-9d8c-3d44f0a11234"
}
```

**Errors**: `404 job_not_found`

---

### `GET /api/jobs/{id}/original`
Serve the stored original upload (`image/jpeg`, `image/png`, `image/webp`, or `application/pdf`).
Optional query parameter `page=0..2` returns the preprocessed rasterized JPEG for that page (used by the split-pane viewer for multi-page PDFs and thumbnails).

**Errors**: `404 job_not_found`, `404 page_not_found`, `404 original_not_found`

---

### `GET /api/jobs/{id}/preview?template=plain|classic|modern`
Return rendered HTML (`text/html`) for the right-pane preview iframe, highlighting `uncertain` medicines in yellow.

**Errors**: `404 job_not_found`, `409 job_not_ready`

---

### `GET /api/jobs/{id}/download?format=pdf|docx|jpg&template=plain|classic|modern`
Render on demand from `edited_json` and download with `Content-Disposition: attachment`.

**Errors**: `404 job_not_found`, `409 job_not_ready`, `422 validation_error`
