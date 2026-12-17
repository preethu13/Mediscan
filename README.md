# Rx Digitizer

**Rx Digitizer** is a single-user, CPU-friendly web application that turns photos, scans, or PDFs of doctor's prescriptions into clean, structured, editable digital prescriptions exportable as **PDF**, **DOCX**, or **JPEG**.

> **Medical Safety Disclaimer:** Output is an AI-generated draft for transcription assistance only. Rx Digitizer is not a certified medical device. Always verify every field, drug name, strength, and dose against the original prescription before clinical, pharmacy, or personal use.

---

## Screenshots

*Placeholder — add screenshots of the Upload drop zone, Processing stepper, and Side-by-Side Edit/Preview split view here after running locally.*

| View | Preview |
| --- | --- |
| Upload & Recent History | `docs/screenshots/upload.png` *(placeholder)* |
| Split View (Original + Edit/Preview) | `docs/screenshots/split-view.png` *(placeholder)* |

---

## Features

- **Local & Private by Default:** Runs open-source vision-language models via **Ollama on CPU** (`qwen3-vl:4b` default) and stores files on local disk (`./data`).
- **Flexible Backends:** Swap between `ollama`, `openai_compat` (e.g., vLLM on Colab/Kaggle GPU tunnel), or optional hosted `gemini` via `.env`.
- **Flexible Storage:** Local disk by default, or S3-compatible object storage (MinIO, SeaweedFS, Garage, RustFS) via `STORAGE_BACKEND=s3`.
- **Smart Preprocessing:** Magic-byte validation, Pillow EXIF-fix & metadata stripping, PDF rasterization (up to 3 pages), OpenCV bilateral denoise, CLAHE luminance enhancement, and optional deskew (never binarizes).
- **Interactive Verification UI:** Zoom/pan/rotate original viewer on the left; live-autosaving editor (`Ctrl+S` + 600 ms debounce), uncertain-field highlights, and Classic/Modern template preview on the right.
- **On-Demand Exports:** Download PDF, DOCX, and JPEG rendered from the latest edited data.

---

## Quick Start

### Option 1: Docker Compose (Recommended)

Docker includes all native Pango/Cairo libraries required by WeasyPrint for pixel-perfect PDF and JPEG exports.

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Start the app and Ollama containers:
   ```bash
   docker compose up -d --build
   ```
3. Pull the default vision model into Ollama:
   ```bash
   bash scripts/pull_model.sh
   ```
   *(On Windows PowerShell: `docker compose exec ollama ollama pull qwen3-vl:4b`)*
4. Open [http://localhost:8000](http://localhost:8000) in your browser.

To also run the optional local S3-compatible MinIO store:
```bash
docker compose --profile s3 up -d --build
```

---

### Option 2: Local Python (`uvicorn`)

Requires **Python 3.11+**, **Node.js 20+** (to build the Next.js frontend once), and a running **Ollama** instance (or configured `openai_compat` / `gemini` backend).

1. Build the Next.js frontend static bundle (served automatically by FastAPI from `frontend/out`):
   ```bash
   cd frontend
   npm install
   npm run build:export
   cd ..
   ```
2. Create and activate a Python virtual environment:
   ```bash
   python -m venv .venv
   # Linux / macOS:
   source .venv/bin/activate
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   ```
3. Install the package and dev tools:
   ```bash
   pip install -e ".[dev]"
   ```
4. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
5. Ensure Ollama is running and pull the model (or configure `BACKEND=gemini` / `openai_compat` in `.env`):
   ```bash
   ollama pull qwen3-vl:4b
   ```
6. Start the server:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
7. Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

*(For frontend hot-reload during UI development, you can also run `cd frontend && npm run dev` on port `3000`, which proxies `/api/*` and `/healthz` to `http://127.0.0.1:8000`.)*

> **Note for Windows local runs:** WeasyPrint requires GTK/Pango DLLs if run outside Docker. When those native libraries are absent on a Windows host, Rx Digitizer automatically falls back to PyMuPDF (`pymupdf.Story`) for PDF/JPEG generation. Use Docker Compose for full WeasyPrint CSS fidelity.

---

## Configuration (`.env`)

| Variable | Default | Description |
| --- | --- | --- |
| `BACKEND` | `ollama` | `ollama`, `openai_compat`, or `gemini` *(non-open-source hosted fallback)* |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `qwen3-vl:4b` | Any Ollama vision-capable model |
| `OPENAI_COMPAT_URL` | *(empty)* | Base URL for vLLM / OpenAI-compatible vision API |
| `OPENAI_COMPAT_MODEL` | *(empty)* | Model name for `openai_compat` |
| `OPENAI_COMPAT_KEY` | *(empty)* | Optional bearer token |
| `GEMINI_API_KEY` | *(empty)* | Enables optional hosted Gemini fallback (**images leave your machine**) |
| `STORAGE_BACKEND` | `local` | `local` or `s3` |
| `DATA_DIR` | `./data` | SQLite DB and local uploads directory |
| `S3_ENDPOINT` / `S3_BUCKET` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` | *(empty / `rx-digitizer`)* | S3-compatible endpoint credentials |
| `MAX_UPLOAD_MB` | `10` | Max upload size in megabytes |
| `MAX_IMAGE_EDGE` | `1280` | Max image edge sent to extractor (lower = faster on CPU) |
| `INFERENCE_TIMEOUT_S` | `240` | Per-request model timeout in seconds |
| `RETENTION_DAYS` | `7` | Auto-delete jobs and files older than N days |

---

## Model Choice & CLI Tools

- **Default (`qwen3-vl:4b`):** Compact open-weight vision-language model feasible on 8 GB RAM CPUs.
- **CPU speed tuning:** Lower `MAX_IMAGE_EDGE` (e.g. `1024`) in `.env` if CPU inference exceeds 90 s.
- **CLI extraction test:**
  ```bash
  python scripts/extract_cli.py path/to/prescription.jpg
  ```
- **Model benchmark / eval:**
  Place matching `<name>.jpg` and `<name>.json` ground-truth files in `data/eval/` and run:
  ```bash
  python scripts/evaluate.py --eval-dir data/eval
  ```

---

## Troubleshooting

- **`/healthz` shows `"extractor_reachable": false`:** Verify `ollama serve` is running and `OLLAMA_URL` matches (`http://ollama:11434` in Docker, `http://localhost:11434` locally).
- **Model not found / HTTP 404 from Ollama:** Run `ollama pull qwen3-vl:4b` (or `bash scripts/pull_model.sh`).
- **Timeouts on slow CPUs:** Increase `INFERENCE_TIMEOUT_S=360` or reduce `MAX_IMAGE_EDGE=1024`.
- **WeasyPrint error outside Docker on Windows:** Either run via `docker compose up` or let the built-in PyMuPDF fallback handle local dev PDFs.

## Known Limitations

- Single-user MVP with no authentication; do not expose directly to the public internet without TLS and access controls.
- Handwritten prescriptions vary widely; fields that cannot be read reliably are returned as `null` and flagged `uncertain: true`.
- PDFs are capped to the first 3 pages (`MAX_PDF_PAGES = 3`).

## Documentation

Full specifications and logs live in [`docs/`](docs/):
- [PRD](docs/PRD.md) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Data Model](docs/DATA_MODEL.md)
- [Prompts](docs/PROMPTS.md) · [UI Spec](docs/UI_SPEC.md) · [Testing](docs/TESTING.md)
- [Security & Privacy](docs/SECURITY_PRIVACY.md) · [Decisions](docs/DECISIONS.md) · [Roadmap](docs/ROADMAP.md)
