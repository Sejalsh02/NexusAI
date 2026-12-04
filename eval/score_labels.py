"""
Score saved evaluation outputs against hand-labeled expected_criteria_results.

Usage:
    python eval/score_labels.py --dataset eval/cases_baseline_15.json --results eval/baseline_results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
NEGATABLE_FIELDS = {"current_insulin_use", "pregnancy", "myocardial_infarction"}


def score_result_file(dataset: dict[str, Any], result_data: dict[str, Any]) -> dict[str, Any]:
    """Compute accuracy, missing->not_met count, and negation errors from saved outputs."""
    criteria = dataset["criteria"]
    case_map = {c["case_id"]: c for c in dataset["cases"]}

    labeled = 0
    correct = 0
    missing_marked_not_met = 0
    negation_errors = 0
    schema_errors = 0
    unverified_quotes = 0
    input_tokens = 0
    output_tokens = 0
    reasoning_tokens = 0
    total_tokens = 0
    total_latency_ms = 0

    for item in result_data.get("results", []):
        if item.get("error"):
            schema_errors += 1
        meta = item.get("ai_meta") or {}
        input_tokens += meta.get("input_tokens") or 0
        output_tokens += meta.get("output_tokens") or 0
        reasoning_tokens += meta.get("reasoning_tokens") or 0
        total_tokens += meta.get("total_tokens") or 0
        total_latency_ms += meta.get("latency_ms") or 0

        for md in item.get("match_details", []):
            if md.get("quote_verified") is False:
                unverified_quotes += 1

        expected_map = (case_map.get(item["case_id"], {}).get("expected_criteria_results")) or {}
        observed_map = item.get("observed_outcomes") or {}

        for crit in criteria:
            cid = crit["id"]
            exp = (expected_map.get(cid) or "").strip().lower()
            obs = (observed_map.get(cid) or "").strip().lower()
            if exp not in ("met", "not_met", "unknown"):
                continue
            labeled += 1
            if obs == exp:
                correct += 1
            if exp == "unknown" and obs == "not_met":
                missing_marked_not_met += 1
            if crit["field"] in NEGATABLE_FIELDS and exp in ("met", "not_met") and obs in ("met", "not_met") and obs != exp:
                negation_errors += 1

    cases_count = len(result_data.get("results", []))
    return {
        "cases": cases_count,
        "successful_extractions": cases_count - schema_errors,
        "schema_or_api_errors": schema_errors,
        "unverified_quotes": unverified_quotes,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "total_tokens": total_tokens,
        "total_latency_ms": total_latency_ms,
        "avg_latency_ms": round(total_latency_ms / cases_count, 1) if cases_count else None,
        "labeled_criteria": labeled,
        "correct_criteria": correct,
        "criterion_accuracy": round(correct / labeled, 4) if labeled else None,
        "missing_marked_not_met": missing_marked_not_met if labeled else None,
        "negation_errors": negation_errors if labeled else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Score saved TrialBridge evaluation JSON files.")
    parser.add_argument("--dataset", default="eval/cases_baseline_15.json")
    parser.add_argument("--results", nargs="+", required=True)
    args = parser.parse_args()

    dataset = json.loads((ROOT_DIR / args.dataset).resolve().read_text(encoding="utf-8"))
    for res_rel in args.results:
        res_data = json.loads((ROOT_DIR / res_rel).resolve().read_text(encoding="utf-8"))
        metrics = score_result_file(dataset, res_data)
        print(f"\n=== {res_rel} ===")
        print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()

