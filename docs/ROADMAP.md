# Roadmap — Rx Digitizer

Planned post-MVP enhancements once the single-user local workflow is validated in production:

1. **Authentication & Multi-Tenancy**
   - Add user accounts (clinic staff, pharmacists, patients), role-based access control, and tenant-scoped job storage.
   - Support TLS termination and session/OIDC authentication.

2. **Drug-Name Validation Against a Formulary**
   - Cross-check extracted `medicines[].name` and `strength` against a local open-source drug formulary (e.g., RxNorm / Indian CDSCO/NLEM drug list) using fuzzy matching.
   - Surface non-binding spelling suggestions for human review without auto-rewriting doses.

3. **Dedicated Queue Workers**
   - Replace in-process `FastAPI BackgroundTasks` + `asyncio.Semaphore(1)` with a persistent job queue (Redis + ARQ/Celery or Postgres-backed worker) so jobs survive restarts cleanly and can scale across multiple workers.

4. **Fine-Tuning on a Prescription Dataset**
   - Curate de-identified prescription pairs from `extracted_json` vs. `edited_json` corrections (with explicit opt-in consent).
   - LoRA/QLoRA fine-tune compact open-weight VLMs (`qwen3-vl:4b` or `qwen2.5-vl`) on handwritten prescription datasets to improve handwriting recall.

5. **GPU Deployment Profile**
   - Add an optional CUDA Compose profile running Ollama or vLLM with GPU passthrough for sub-5-second batch extraction in busy clinics.

6. **Audit Log UI**
   - Visual diff view showing original `extracted_json` vs. human-verified `edited_json`, reviewer timestamps, and export history.
