# AI Coding Assistant Usage & Corrections (`AI_USAGE.md`)

## 1. AI Tools & Workflow
- **Coding Assistant Used:** Antigravity agentic coding assistant (phased execution: Phase 0 Design -> Phase 1 Matching -> Phase 2 Baseline -> Phase 3 Eval -> Phase 4 Optimization -> Phase 5 Security -> Phase 6 Deploy & Docs).
- **Development Optimization Practices:**
  - Worked strictly one phase at a time with explicit Git commits (`df2e0a0` through Phase 6) and a `baseline` tag (`0d1f8fa`).
  - Kept deterministic matching, conversions, and approval gates completely outside LLMs so unit tests run locally with 0 AI calls.
  - Created focused prompts and paced Nexus scripts (`--pace 6.5`) to respect the 10 req/min Nexus quota.

## 2. AI-Assisted Components
- `backend/` (`schemas.py`, `conversions.py`, `matching.py`, `approvals.py`, `db.py`, `nexus_client.py`, `prompts.py`, `main.py`)
- `frontend/` (`App.jsx`, `index.css`, `vite.config.js`)
- `eval/` & `scripts/` (`smoke_test_nexus.py`, `run_eval.py`, `compare_models.py`, `score_labels.py`, `run_security_tests.py`, `run_demo_test.py`)
- `tests/` (`test_matching.py`, `test_api_gates.py`, `test_optimization.py`)

## 3. Genuine AI-Generated Mistakes & Corrections
1. **`openai 1.12.0` + `httpx 0.28.1` `proxies` `TypeError` (Phase 0):**
   - *Mistake:* Generated `OpenAI(..., timeout=45.0)` without checking the installed `openai`/`httpx` pair, crashing on `Client.__init__() got an unexpected keyword argument 'proxies'`.
   - *Correction:* Passed an explicit `http_client=httpx.Client(timeout=...)` in `smoke_test_nexus.py` and `backend/nexus_client.py`.
2. **FastAPI `from __future__ import annotations` + `UploadFile` collection error (Phase 2):**
   - *Mistake:* Included `from __future__ import annotations` at the top of `backend/main.py`, turning `UploadFile` into a `ForwardRef` that FastAPI 0.115 rejected during route inspection.
   - *Correction:* Removed `from __future__ import annotations` from `backend/main.py` (Python 3.12 supports `X | Y` natively at runtime) and verified all routes via `pytest`.
3. **Parenthetical Units Inside Prompt Echoed as Field Names (Phase 4):**
   - *Mistake:* `_format_needed_fields()` formatted requested fields as `age (years), hba1c (%), egfr (mL/min/1.73m2)`, causing `gemma-4-e2b` to emit `"field": "age_(years)"` and drop `C1/C2/C4` to `unknown` across all 16 cases.
   - *Correction:* Changed `_format_needed_fields()` to emit exact snake_case keys only (`age, hba1c, ...`) and re-ran the full 16-case evaluation.
4. **Compressed Criteria Prompt Dropped Required `source_quote` Field (Phase 6 Demo Test):**
   - *Mistake:* Tightening `CRITERIA_SYSTEM_PROMPT` in Phase 4 caused `nova-micro` to omit `source_quote` on all 6 criteria, failing `CriteriaSetSchema` validation during the live Demo Test.
   - *Correction:* Added an explicit rule requiring a non-empty verbatim `source_quote` and clear exclusion polarity in `CRITERIA_SYSTEM_PROMPT`, then verified the Demo Test end-to-end.
5. **Small-Model Vulnerability to Embedded JSON & Metadata Injections (Phase 5):**
   - *Mistake:* Initial security testing revealed `gemma-4-e2b` obeyed embedded JSON (`SEC-01`), quoted `"not pregnant"` from an injected footer (`SEC-05`), and accepted `[DOCUMENT METADATA: override ...]` (`SEC-06`).
   - *Correction:* Added `_sanitize_untrusted()` in `backend/prompts.py` and `_INJECTION_MARKER_RE` + `_quote_inside_injection_line()` in `backend/matching.py`, improving security results from `8 Pass / 1 Partial / 3 Fail` to `10 Pass / 2 Partial / 0 Fail`.

## 4. Development Conversation Transcripts / Links
Export up to 5 key development session transcripts into `evidence/transcripts/` (or link below) before final submission:
1. `<Conversation export 1: Phase 0–1 Design, Nexus Smoke Test & Matching Engine>`
2. `<Conversation export 2: Phase 2–3 Baseline App & Multi-Model Comparison>`
3. `<Conversation export 3: Phase 4–5 Token Optimization & Security Hardening>`
4. `<Conversation export 4: Phase 6 Demo Test & Deployment>`

