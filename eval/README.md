# TrialBridge Evaluation Cases

This folder holds the evaluation test cases, expected labels (filled manually by the team before running tests), evaluation scripts, and recorded outputs.

## Rules
1. **Synthetic data only:** Zero real patient records or PII.
2. **Manual ground truth:** The team must fill in `expected_fields` and `expected_criteria_results` (`met` | `not_met` | `unknown`) **by hand** before running evaluation scripts.
3. **Realistic media:** At least half of image and audio test cases must be genuinely printed/photographed or spoken/recorded by team members, not AI-generated and immediately fed back into AI.

## Files
- `cases_initial_5.json` — First 5 Phase 0 test case templates (expected fields and criterion results left blank for manual team labeling).

