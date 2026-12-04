"""
Compare multiple Nexus AI models on the extraction step using the same dataset.

Measures schema/call success, input/output/reasoning tokens, latency, and
(when hand-labeled) criterion accuracy, missing->not_met errors, and negation errors.

Usage:
    python eval/compare_models.py --models gemma-4-e2b nova-micro llama3-8b-instruct --reuse-baseline
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from eval.score_labels import score_result_file  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Nexus models on extraction evaluation.")
    parser.add_argument("--dataset", default="eval/cases_baseline_15.json")
    parser.add_argument("--models", nargs="+", default=["gemma-4-e2b", "nova-micro", "llama3-8b-instruct"])
    parser.add_argument("--pace", type=float, default=6.5)
    parser.add_argument("--reuse-baseline", action="store_true", help="Reuse eval/baseline_results.json for gemma-4-e2b.")
    args = parser.parse_args()

    dataset = json.loads((ROOT_DIR / args.dataset).resolve().read_text(encoding="utf-8"))
    comparison: dict[str, Any] = {"dataset": args.dataset, "models": {}}

    for model in args.models:
        out_rel = (
            "eval/baseline_results.json"
            if (args.reuse_baseline and model == "gemma-4-e2b" and (ROOT_DIR / "eval/baseline_results.json").exists())
            else f"eval/results_{model.replace('/', '_')}.json"
        )
        if not (args.reuse_baseline and out_rel == "eval/baseline_results.json"):
            cmd = [
                sys.executable,
                "-u",
                str(ROOT_DIR / "eval" / "run_eval.py"),
                "--dataset",
                args.dataset,
                "--out",
                out_rel,
                "--model",
                model,
                "--pace",
                str(args.pace),
            ]
            print(f"\n>>> Running evaluation for model: {model} <<<", flush=True)
            proc = subprocess.run(cmd, cwd=ROOT_DIR)
            if proc.returncode != 0:
                print(f"ERROR: run_eval.py failed for {model} (code {proc.returncode}).", file=sys.stderr)
                sys.exit(proc.returncode)

        res_data = json.loads((ROOT_DIR / out_rel).resolve().read_text(encoding="utf-8"))
        metrics = score_result_file(dataset, res_data)
        comparison["models"][model] = {
            "results_file": out_rel,
            "metrics": metrics,
            "per_case_outcomes": {
                r["case_id"]: {
                    "error": r.get("error"),
                    "outcomes": r.get("observed_outcomes"),
                    "total_tokens": (r.get("ai_meta") or {}).get("total_tokens"),
                    "latency_ms": (r.get("ai_meta") or {}).get("latency_ms"),
                }
                for r in res_data.get("results", [])
            },
        }

    comp_json_path = ROOT_DIR / "eval" / "model_comparison.json"
    comp_json_path.write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    # Build concise Markdown summary table using only measured fields.
    lines = [
        "# Nexus Model Comparison (Extraction Step)",
        "",
        f"Dataset: `{args.dataset}` ({len(dataset['cases'])} synthetic cases)",
        "",
        "| Model | Valid Extractions | Schema/API Errors | Unverified Quotes | Input Tokens | Output Tokens | Reasoning Tokens | Total Tokens | Avg Latency (ms) | Criterion Accuracy | Missing->Not Met | Negation Errors |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for model, info in comparison["models"].items():
        m = info["metrics"]
        acc = f"{m['criterion_accuracy'] * 100:.1f}%" if m["criterion_accuracy"] is not None else "Unlabeled"
        miss = str(m["missing_marked_not_met"]) if m["missing_marked_not_met"] is not None else "Unlabeled"
        neg = str(m["negation_errors"]) if m["negation_errors"] is not None else "Unlabeled"
        lines.append(
            f"| `{model}` | {m['successful_extractions']}/{m['cases']} | {m['schema_or_api_errors']} | "
            f"{m['unverified_quotes']} | {m['input_tokens']} | {m['output_tokens']} | "
            f"{m['reasoning_tokens']} | {m['total_tokens']} | {m['avg_latency_ms']} | "
            f"{acc} | {miss} | {neg} |"
        )

    lines.extend([
        "",
        "## Per-Case Outcome Disagreements Across Models",
        "",
    ])
    model_names = list(comparison["models"].keys())
    for case in dataset["cases"]:
        cid = case["case_id"]
        row_outcomes = {
            m: comparison["models"][m]["per_case_outcomes"][cid]["outcomes"] for m in model_names
        }
        unique_sets = {json.dumps(v, sort_keys=True) for v in row_outcomes.values()}
        if len(unique_sets) > 1:
            lines.append(f"- **{cid} ({case['category']})**:")
            for m in model_names:
                err = comparison["models"][m]["per_case_outcomes"][cid]["error"]
                suffix = f" (ERROR: {err[:80]})" if err else ""
                lines.append(f"  - `{m}`: `{json.dumps(row_outcomes[m])}`{suffix}")

    md_path = ROOT_DIR / "eval" / "MODEL_COMPARISON.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSaved comparison to {comp_json_path.relative_to(ROOT_DIR)} and {md_path.relative_to(ROOT_DIR)}")


if __name__ == "__main__":
    main()

