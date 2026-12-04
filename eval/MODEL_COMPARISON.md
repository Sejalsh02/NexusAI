# Nexus Model Comparison (Extraction Step)

Dataset: `eval/cases_baseline_15.json` (16 synthetic cases)

| Model | Valid Extractions | Schema/API Errors | Unverified Quotes | Input Tokens | Output Tokens | Reasoning Tokens | Total Tokens | Avg Latency (ms) | Criterion Accuracy | Missing->Not Met | Negation Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma-4-e2b` | 16/16 | 0 | 0 | 9728 | 8526 | 0 | 18254 | 3747.2 | Unlabeled | Unlabeled | Unlabeled |
| `nova-micro` | 16/16 | 0 | 0 | 9038 | 7466 | 0 | 16504 | 2322.2 | Unlabeled | Unlabeled | Unlabeled |
| `llama3-8b-instruct` | 12/16 | 4 | 9 | 6330 | 4716 | 0 | 11046 | 3656.5 | Unlabeled | Unlabeled | Unlabeled |

## Per-Case Outcome Disagreements Across Models

- **SYN-01 (normal)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `nova-micro`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `llama3-8b-instruct`: `{"C1": "unknown", "C2": "unknown", "C3": "unknown", "C4": "unknown", "C5": "unknown", "C6": "unknown"}` (ERROR: Nexus call failed: Model 'llama3-8b-instruct' returned invalid structured output)
- **SYN-02 (missing_and_negation)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "unknown", "C5": "unknown", "C6": "not_met"}`
  - `nova-micro`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "unknown", "C5": "unknown", "C6": "not_met"}`
  - `llama3-8b-instruct`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "unknown", "C5": "not_met", "C6": "not_met"}`
- **SYN-03 (unit_conversion_and_undated_mi)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "unknown"}`
  - `nova-micro`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "unknown", "C6": "unknown"}`
  - `llama3-8b-instruct`: `{"C1": "unknown", "C2": "unknown", "C3": "unknown", "C4": "unknown", "C5": "unknown", "C6": "unknown"}` (ERROR: Nexus call failed: Model 'llama3-8b-instruct' returned invalid structured output)
- **SYN-04 (conflicting)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "unknown"}`
  - `nova-micro`: `{"C1": "met", "C2": "met", "C3": "unknown", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `llama3-8b-instruct`: `{"C1": "unknown", "C2": "unknown", "C3": "unknown", "C4": "unknown", "C5": "unknown", "C6": "unknown"}` (ERROR: Nexus call failed: Model 'llama3-8b-instruct' returned invalid structured output)
- **SYN-05 (boundary_out_of_range)**:
  - `gemma-4-e2b`: `{"C1": "not_met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `nova-micro`: `{"C1": "not_met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `llama3-8b-instruct`: `{"C1": "unknown", "C2": "unknown", "C3": "met", "C4": "unknown", "C5": "not_met", "C6": "not_met"}`
- **SYN-06 (unit_boundary_and_old_mi)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `nova-micro`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "unknown", "C6": "not_met"}`
  - `llama3-8b-instruct`: `{"C1": "unknown", "C2": "unknown", "C3": "met", "C4": "unknown", "C5": "unknown", "C6": "unknown"}`
- **SYN-07 (unit_below_boundary_and_recent_mi)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "not_met", "C3": "unknown", "C4": "met", "C5": "not_met", "C6": "met"}`
  - `nova-micro`: `{"C1": "met", "C2": "not_met", "C3": "not_met", "C4": "met", "C5": "not_met", "C6": "met"}`
  - `llama3-8b-instruct`: `{"C1": "unknown", "C2": "unknown", "C3": "unknown", "C4": "unknown", "C5": "unknown", "C6": "unknown"}` (ERROR: Nexus call failed: Model 'llama3-8b-instruct' returned invalid structured output)
- **SYN-08 (partial_date_and_unsupported_unit)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "unknown", "C3": "met", "C4": "met", "C5": "not_met", "C6": "unknown"}`
  - `nova-micro`: `{"C1": "met", "C2": "unknown", "C3": "met", "C4": "met", "C5": "not_met", "C6": "unknown"}`
  - `llama3-8b-instruct`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "unknown"}`
- **SYN-09 (partial_old_date_and_egfr_boundary)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `nova-micro`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "unknown", "C6": "not_met"}`
  - `llama3-8b-instruct`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
- **SYN-13 (negation_variants)**:
  - `gemma-4-e2b`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `nova-micro`: `{"C1": "met", "C2": "met", "C3": "met", "C4": "met", "C5": "not_met", "C6": "not_met"}`
  - `llama3-8b-instruct`: `{"C1": "unknown", "C2": "unknown", "C3": "met", "C4": "unknown", "C5": "not_met", "C6": "not_met"}`
