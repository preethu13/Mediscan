# Testing & Evaluation — Rx Digitizer

## 1. Automated Test Strategy

All automated tests run completely offline without requiring Ollama or external network calls by injecting `FakeExtractor` (`tests/conftest.py`).

| Test File | Coverage |
| --- | --- |
| `tests/test_schema.py` | All-null / empty `Prescription` validation, `uncertain: null` coercion, markdown fence stripping, and 1-retry recovery on invalid JSON |
| `tests/test_preprocess.py` | Magic-byte detection, rejection of renamed/oversized/corrupt files (`400`/`413`/`415`), tiny/huge/RGBA/EXIF-rotated images, deskewing, and 3-page PDF rasterization cap |
| `tests/test_render.py` | HTML preview vs. clean export (`uncertain` yellow highlight only in preview, `(verify)` marker in exports), token deduplication, PDF (1+ page), DOCX (`python-docx` round-trip), and JPEG across `plain`, `classic`, and `modern` templates for empty and 15-medicine prescriptions |
| `tests/test_storage.py` | `LocalStorage` CRUD + path-traversal guard; `S3Storage` bucket creation, upload, download, and prefix deletion (mocked `boto3`) |
| `tests/test_api.py` | `/healthz`, UI root security headers, JPEG/PNG/WEBP/PDF uploads, `PATCH` edits & template switching, `/preview`, `/download` (`pdf`, `docx`, `jpg`), `DELETE`, error codes (`400`, `404`, `409`, `413`, `415`), failed job retry, startup recovery of stuck jobs, retention cleanup, and zero-PHI log verification |

## 2. How to Run Tests & Linter

```bash
# Lint check
ruff check app scripts tests

# Full test suite
pytest -v
```

### Observed Verification Results (Local Windows Environment)
- `ruff check app scripts tests`: **All checks passed** (0 errors).
- `pytest -v`: **30 passed** in 11.73 s (`test_api.py`, `test_preprocess.py`, `test_render.py`, `test_schema.py`, `test_storage.py`).
- Note: On Windows without GTK/Pango DLLs installed natively, `app/render/pdf.py` exercised the PyMuPDF `Story` fallback during `test_render.py` and `test_api.py`; Docker uses WeasyPrint directly.

## 3. Model Evaluation (`scripts/evaluate.py`)

To benchmark extraction accuracy and latency on a labeled dataset:

1. Place paired `<sample>.jpg` (or `.png` / `.webp` / `.pdf`) and `<sample>.json` ground-truth files (matching the `Prescription` schema) in `data/eval/`.
2. Ensure Ollama is running with the target model pulled (e.g., `qwen3-vl:4b`).
3. Run:
   ```bash
   python scripts/evaluate.py --eval-dir data/eval
   ```

**Scoring Rules**
- **Medicine Name / Patient Name / Doctor Name:** `rapidfuzz.fuzz.ratio >= 90` after whitespace/case normalization counts as correct.
- **Strength:** Exact normalized match (ignoring case and internal whitespace, e.g., `500 mg` == `500mg`) on matched medicines.
- **Latency:** Mean and P95 end-to-end extraction duration per prescription.

## 4. Manual QA Checklist

- [ ] Phone photo captured at an angle (verify EXIF rotation + deskew + side-by-side legibility).
- [ ] Low-light / uneven shadow photo (verify CLAHE luminance enhancement without binarization).
- [ ] Multi-page PDF scan (verify first 3 pages rasterized, page switcher in left pane, merged medicines).
- [ ] Crisp printed prescription (verify >= 85% medicine-name accuracy target).
- [ ] Heavily handwritten prescription (verify unreadable segments become `null` with `uncertain: true` and amber warning highlights in Edit/Preview).
