# Phase 4 Token Optimization Report

Comparison of **Phase 2 Baseline** (`git tag baseline`, `eval/baseline_results.json`) vs **Phase 4 Optimized** (`eval/optimized_results.json`) on the exact same 16 synthetic cases (`eval/cases_baseline_15.json`) using `gemma-4-e2b` (cache disabled during eval so prompt/output savings are measured directly).

## Optimizations Applied
1. **Shorter system & user prompts** (`backend/prompts.py`): Tightened instruction phrasing, replaced verbose JSON schema examples with compact signatures, and listed exact field keys (`age, hba1c, ...`) without parenthetical units.
2. **Compact output & schema defaults** (`backend/schemas.py`, `backend/prompts.py`): Instructed models to omit unmentioned fields, omit null keys, and output minified JSON; `ExtractedFieldSchema.status` defaults to `"found"`.
3. **Output limits & JSON mode** (`backend/nexus_client.py`): Enforced `max_tokens` (`650` criteria, `480` extraction, `800` vision, `200` patient message) and `response_format={"type": "json_object"}`.
4. **SQLite response caching & fewer calls** (`backend/db.py`, `backend/nexus_client.py`): SHA-256 response cache (`ai_response_cache`) returns `0` tokens / `0` API calls on repeated identical requests; `_BROKEN_UPSTREAM_MODELS` prevents repeating known `401`/`402` upstream failures; single-call vision combines OCR + extraction.

## Measured Savings (Uncached 16-Case Run, `gemma-4-e2b`)

| Metric | Baseline (`baseline`) | Optimized (Phase 4) | Change |
|---|---:|---:|---:|
| Valid Extractions | 16/16 | 16/16 | 0 |
| Schema / API Errors | 0 | 0 | 0 |
| Unverified Quotes | 0 | 0 | 0 |
| Input Tokens | 9,728 | 5,904 | **-39.3%** (-3,824) |
| Output Tokens | 8,526 | 4,405 | **-48.3%** (-4,121) |
| Reasoning Tokens | 0 | 0 | 0 |
| **Total Tokens** | **18,254** | **10,309** | **-43.5%** (-7,945) |
| Total Latency (ms) | 59,956 | 47,056 | **-21.5%** (-12,900 ms) |
| Criterion Accuracy | 96.9% (93/96) | 93.8% (90/96) | -3.1% (-3 cells) |
| Missing -> Not Met | 0 | 0 | 0 (Target: 0) |
| Negation Errors | 0 | 0 | 0 |

*(With SQLite caching enabled for repeated inputs in production, repeated identical requests consume **0 tokens** and **0 Nexus calls**, verified in `tests/test_optimization.py`.)*

## Observed Quality Impact (Honest Diff vs Baseline)
- **91 / 96** criterion cells (`94.8%`) produced identical outcomes; **0** schema errors and **0** unverified quotes.
- **Improvement (1 cell):** `SYN-04` `C6` (`MI occurred on 2025-10-12`) was extracted and matched as `not_met` (previously `unknown` in baseline).
- **Quality regressions observed (4 cells):**
  - `SYN-04` `C2`, `SYN-05` `C2`, `SYN-13` `C2` (`hba1c`): Under the shorter prompt instructing to omit null keys, `gemma-4-e2b` occasionally omitted `"unit": "%"` alongside the numeric HbA1c value; our deterministic matcher safely marked those `unknown` rather than guessing `%`.
  - `SYN-12` `C6` (`myocardial_infarction`): Conflicting MI notes (`no history of MI` vs `prior anterior myocardial infarction on 2026-08-15`) were flagged `conflicting` -> `unknown` in baseline, whereas optimized extracted `2026-08-15` -> `met`.

