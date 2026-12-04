"""
Evaluation runner for TrialBridge (Phase 2 baseline & Phase 3/4 comparisons).

Runs cases from a JSON dataset through NexusClient + deterministic matching,
recording real token counts, reasoning tokens, call counts, latency, and
(when expected_criteria_results are hand-labeled) accuracy, missing->not_met
errors, and negation errors.

Usage:
    python eval/run_eval.py --dataset eval/cases_baseline_15.json --out eval/baseline_results.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.config import get_settings  # noqa: E402
from backend.db import init_db  # noqa: E402
from backend.matching import evaluate_patient_against_criteria  # noqa: E402
from backend.nexus_client import NexusCallError, NexusClient  # noqa: E402
from backend.prompts import (  # noqa: E402
    EXTRACTION_SYSTEM_PROMPT,
    VISION_SYSTEM_PROMPT,
    build_extraction_user_prompt,
    build_vision_user_prompt,
)
from backend.schemas import CriterionSchema, ExtractionResultSchema, VisionExtractionSchema  # noqa: E402


def _mime_for_image(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".png":
        return "image/png"
    if ext == ".webp":
        return "image/webp"
    return "image/jpeg"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TrialBridge evaluation cases against Nexus.")
    parser.add_argument("--dataset", default="eval/cases_baseline_15.json")
    parser.add_argument("--out", default="eval/baseline_results.json")
    parser.add_argument("--model", default=None, help="Override extraction/vision model ID for comparison.")
    parser.add_argument("--pace", type=float, default=6.5, help="Seconds to sleep between API calls (10 req/min limit).")
    parser.add_argument("--limit", type=int, default=0, help="Optional max cases to run (0 = all).")
    parser.add_argument("--use-cache", action="store_true", help="Enable SQLite response cache during eval.")
    args = parser.parse_args()

    init_db()
    dataset_path = (ROOT_DIR / args.dataset).resolve()
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    screening_date = date.fromisoformat(data["screening_date"])
    criteria = [CriterionSchema.model_validate(c) for c in data["criteria"]]
    cases = data["cases"][: args.limit] if args.limit > 0 else data["cases"]

    client = NexusClient()
    if args.model:
        settings = get_settings()
        client.settings = type(settings)(**{**settings.__dict__, "model_extraction": args.model, "model_vision": args.model})

    results_out: list[dict[str, Any]] = []
    totals = {
        "cases": len(cases),
        "api_calls_attempted": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "reasoning_tokens": 0,
        "total_tokens": 0,
        "total_latency_ms": 0,
        "labeled_criteria_count": 0,
        "correct_criteria_count": 0,
        "missing_marked_not_met": 0,
        "negation_errors": 0,
    }

    for idx, case in enumerate(cases):
        case_id = case["case_id"]
        print(f"[{idx + 1}/{len(cases)}] Running {case_id} ({case['category']})...", flush=True)
        extracted_fields = []
        source_text = case.get("input_text")
        ai_meta: dict[str, Any] | None = None
        err_msg: str | None = None

        img_rel = case.get("image_path")
        try:
            totals["api_calls_attempted"] += 1
            if img_rel:
                img_path = (ROOT_DIR / img_rel).resolve()
                vision_res, ai_meta = client.vision_transcribe_and_extract(
                    VISION_SYSTEM_PROMPT,
                    build_vision_user_prompt(criteria),
                    img_path.read_bytes(),
                    _mime_for_image(img_path),
                    VisionExtractionSchema,
                    use_cache=args.use_cache,
                )
                source_text = vision_res.transcription
                extracted_fields = vision_res.fields
            else:
                text_res, ai_meta = client.extract_from_text(
                    EXTRACTION_SYSTEM_PROMPT,
                    build_extraction_user_prompt(criteria, source_text or ""),
                    ExtractionResultSchema,
                    use_cache=args.use_cache,
                )
                extracted_fields = text_res.fields
        except NexusCallError as exc:
            err_msg = str(exc)
            print(f"  ERROR on {case_id}: {err_msg}", flush=True)
            if "not allowed by policy" in err_msg.lower():
                sys.exit(2)

        if ai_meta:
            totals["input_tokens"] += ai_meta.get("input_tokens") or 0
            totals["output_tokens"] += ai_meta.get("output_tokens") or 0
            totals["reasoning_tokens"] += ai_meta.get("reasoning_tokens") or 0
            totals["total_tokens"] += ai_meta.get("total_tokens") or 0
            totals["total_latency_ms"] += ai_meta.get("latency_ms") or 0

        matches = evaluate_patient_against_criteria(
            criteria=criteria,
            extracted_fields=extracted_fields,
            screening_date=screening_date,
            source_text=source_text,
        )
        observed_map = {m.criterion_id: m.outcome for m in matches}
        expected_map = case.get("expected_criteria_results") or {}

        for c in criteria:
            exp = (expected_map.get(c.id) or "").strip().lower()
            obs = observed_map[c.id]
            if exp in ("met", "not_met", "unknown"):
                totals["labeled_criteria_count"] += 1
                if obs == exp:
                    totals["correct_criteria_count"] += 1
                if exp == "unknown" and obs == "not_met":
                    totals["missing_marked_not_met"] += 1
                if c.field in ("current_insulin_use", "pregnancy", "myocardial_infarction") and exp != obs and exp != "unknown" and obs != "unknown":
                    totals["negation_errors"] += 1

        results_out.append(
            {
                "case_id": case_id,
                "category": case["category"],
                "model_used": ai_meta.get("model_used") if ai_meta else None,
                "ai_meta": ai_meta,
                "error": err_msg,
                "extracted_fields": [f.model_dump() for f in extracted_fields],
                "observed_outcomes": observed_map,
                "match_details": [m.model_dump() for m in matches],
            }
        )

        if idx < len(cases) - 1 and args.pace > 0:
            time.sleep(args.pace)

    accuracy = (
        round(totals["correct_criteria_count"] / totals["labeled_criteria_count"], 4)
        if totals["labeled_criteria_count"] > 0
        else None
    )
    summary = {
        **totals,
        "criterion_accuracy": accuracy,
        "status": "SCORED" if accuracy is not None else "UNLABELED (fill expected_criteria_results by hand to score)",
    }
    payload = {"dataset": args.dataset, "summary": summary, "results": results_out}
    out_path = (ROOT_DIR / args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("\nSummary:", json.dumps(summary, indent=2))
    print(f"Saved evaluation results to: {out_path.relative_to(ROOT_DIR)}")


if __name__ == "__main__":
    main()

