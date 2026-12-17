"""Evaluate prescription extraction accuracy and latency against a ground-truth dataset."""

import argparse
import asyncio
import re
import statistics
import sys
import time
from pathlib import Path

from rapidfuzz import fuzz

from app.config import get_settings
from app.extractors.base import ExtractionError, get_extractor
from app.schemas import Prescription
from app.services.preprocess import preprocess_image, rasterize_pdf
from app.services.validation import validate_upload

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
_WS_RE = re.compile(r"\s+")


def _norm(value: str | None) -> str:
    if not value:
        return ""
    return _WS_RE.sub(" ", value.strip().lower())


def _norm_strength(value: str | None) -> str:
    return re.sub(r"\s+", "", _norm(value))


def score_medicine_lists(
    truth: Prescription,
    pred: Prescription,
    name_threshold: float = 90.0,
) -> tuple[int, int, int, int]:
    """Return (name_correct, name_total, strength_correct, strength_total) using best match."""
    truth_meds = truth.medicines
    pred_meds = list(pred.medicines)
    name_correct = 0
    strength_correct = 0
    strength_total = 0

    used_indices: set[int] = set()
    for t_med in truth_meds:
        t_name = _norm(t_med.name)
        best_idx = -1
        best_score = -1.0
        for idx, p_med in enumerate(pred_meds):
            if idx in used_indices:
                continue
            score = fuzz.ratio(t_name, _norm(p_med.name))
            if score > best_score:
                best_score = score
                best_idx = idx

        matched_pred = (
            pred_meds[best_idx] if best_idx != -1 and best_score >= name_threshold else None
        )
        if matched_pred is not None:
            used_indices.add(best_idx)
            name_correct += 1

        if t_med.strength:
            strength_total += 1
            if matched_pred is not None and _norm_strength(t_med.strength) == _norm_strength(
                matched_pred.strength
            ):
                strength_correct += 1

    return name_correct, len(truth_meds), strength_correct, strength_total


def _fuzzy_match(a: str | None, b: str | None, threshold: float = 90.0) -> bool:
    if not a and not b:
        return True
    if not a or not b:
        return False
    return fuzz.ratio(_norm(a), _norm(b)) >= threshold


async def evaluate_dataset(eval_dir: Path, backend_override: str | None = None) -> int:
    """Run extraction across eval_dir and print a markdown summary table."""
    settings = get_settings()
    if backend_override:
        settings = settings.model_copy(update={"backend": backend_override})

    samples = sorted(
        p for p in eval_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    )
    pairs: list[tuple[Path, Path]] = []
    for sample_path in samples:
        gt_path = sample_path.with_suffix(".json")
        if gt_path.is_file():
            pairs.append((sample_path, gt_path))

    if not pairs:
        print(
            f"No evaluation pairs found in {eval_dir}. "
            "Place matching <name>.jpg and <name>.json ground-truth files there.",
            file=sys.stderr,
        )
        return 1

    extractor = get_extractor(settings)

    latencies_s: list[float] = []
    failures = 0
    med_name_ok = 0
    med_name_tot = 0
    med_str_ok = 0
    med_str_tot = 0
    patient_ok = 0
    doctor_ok = 0

    for image_path, gt_path in pairs:
        truth = Prescription.model_validate_json(gt_path.read_text(encoding="utf-8"))
        raw_bytes = image_path.read_bytes()
        validated = validate_upload(raw_bytes, max_bytes=settings.max_upload_bytes)
        pages = (
            rasterize_pdf(validated.sanitized_bytes)
            if validated.mime == "application/pdf"
            else [validated.sanitized_bytes]
        )

        started = time.perf_counter()
        try:
            page_preds: list[Prescription] = []
            for page_bytes in pages:
                cleaned = preprocess_image(page_bytes, max_edge=settings.max_image_edge)
                page_preds.append(await extractor.extract(cleaned))
            pred = page_preds[0]
            for extra in page_preds[1:]:
                pred.medicines.extend(extra.medicines)
        except ExtractionError:
            failures += 1
            continue
        elapsed = time.perf_counter() - started
        latencies_s.append(elapsed)

        n_ok, n_tot, s_ok, s_tot = score_medicine_lists(truth, pred)
        med_name_ok += n_ok
        med_name_tot += n_tot
        med_str_ok += s_ok
        med_str_tot += s_tot
        if _fuzzy_match(truth.patient.name, pred.patient.name):
            patient_ok += 1
        if _fuzzy_match(truth.doctor.name, pred.doctor.name):
            doctor_ok += 1

    evaluated = len(pairs) - failures
    med_name_acc = (med_name_ok / med_name_tot * 100.0) if med_name_tot else 0.0
    med_str_acc = (med_str_ok / med_str_tot * 100.0) if med_str_tot else 0.0
    pat_acc = (patient_ok / evaluated * 100.0) if evaluated else 0.0
    doc_acc = (doctor_ok / evaluated * 100.0) if evaluated else 0.0
    mean_lat = statistics.mean(latencies_s) if latencies_s else 0.0
    p95_lat = (
        sorted(latencies_s)[max(0, int(0.95 * len(latencies_s)) - 1)]
        if latencies_s
        else 0.0
    )

    print(
        "| Backend | Model | Samples | Failed | Med Name Acc (>=90) | Strength Exact | "
        "Patient Name | Doctor Name | Mean Latency | P95 Latency |"
    )
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    print(
        f"| {extractor.backend_name} | {extractor.model_name} | {len(pairs)} | {failures} | "
        f"{med_name_acc:.1f}% ({med_name_ok}/{med_name_tot}) | "
        f"{med_str_acc:.1f}% ({med_str_ok}/{med_str_tot}) | "
        f"{pat_acc:.1f}% | {doc_acc:.1f}% | {mean_lat:.2f}s | {p95_lat:.2f}s |"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Rx Digitizer extraction accuracy.")
    parser.add_argument(
        "--eval-dir",
        type=Path,
        default=Path("data/eval"),
        help="Directory containing <sample>.jpg and <sample>.json ground truth files.",
    )
    parser.add_argument(
        "--backend",
        choices=["ollama", "openai_compat", "gemini"],
        default=None,
        help="Override extraction backend.",
    )
    args = parser.parse_args()
    if not args.eval_dir.is_dir():
        print(f"Evaluation directory not found: {args.eval_dir}", file=sys.stderr)
        return 1
    return asyncio.run(evaluate_dataset(args.eval_dir, args.backend))


if __name__ == "__main__":
    raise SystemExit(main())
