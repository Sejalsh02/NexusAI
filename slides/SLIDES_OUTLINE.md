# TrialBridge — Final Presentation Outline (7 Slides Max)

## Slide 1 — Project Title, Domain & Team
- **Title:** TrialBridge: Multimodal Clinical Trial Pre-Screening Assistant
- **Domain:** Healthcare / Clinical Research Operations (Reference Trial: ClinicalTrials.gov **NCT03315143**)
- **Program:** Navigate Labs – Generative AI Level 1 Capstone (Chandigarh University, AIT/CSE)
- **Team Members & Roles:** `<Insert Team Names & Viva Ownership>`
- **Core Principle:** *"Pre-screening only. The coordinator decides."*

## Slide 2 — Assigned Problem, Target User & Solution
- **Problem:** Manual pre-screening across messy notes, lab photos, and dictated records is slow and error-prone (negations, `mmol/mol` vs `%` HbA1c, partial MI dates, missing labs).
- **Target Users:**
  - *Primary:* Clinical Research Coordinator (sets/approves criteria, reviews evidence matrix, overrides values, approves messages).
  - *Secondary:* Patient (receives plain-language text + audio listing only missing items).
- **Solution:** Nexus AI handles unstructured multimodal extraction & messaging; deterministic Python executes all math, matching rules, and server-enforced approvals.

## Slide 3 — Architecture, AI Workflow & Human Review
- **Single-Service Architecture:** React + Vite SPA served by FastAPI -> SQLite + deterministic Python matcher -> single `nexus_client.py` wrapper -> Nexus AI Platform.
- **6-Step Workflow with 3 Server-Enforced Human Gates:**
  1. Parse criteria (`<=10`) -> **Coordinator Approves**
  2. Intake (Text / Photo / Voice Dictation + editable transcript)
  3. Extract only needed fields -> **Deterministic Python Matching**
  4. Review Matrix (`Met / Not met / Unknown` + separate `Effect` badge, side-by-side photo/OCR, audit-logged overrides) -> **Coordinator Approves Review**
  5. Draft Unknown-only patient message -> **Coordinator Approves Text** -> **Nexus TTS Audio**

## Slide 4 — Nexus Models & Multimodal Implementation
- **3 Input Modalities:** Text (`nova-micro` / `gemma-4-e2b`), Image PNG/JPEG single-call OCR+extract (`gemma-4-e2b`), Audio dictation (`whisper-1` configured + `gemma-4-e2b` MP3 fallback).
- **2 Output Modalities:** Structured JSON & patient follow-up text (`nova-micro`), Patient follow-up speech MP3 (`polly-standard`, `Joanna`).
- **3-Model Extraction Comparison (16 Cases):**
  - `nova-micro`: `16/16` valid, `0` unverified quotes, `16,504` tokens, `2,322 ms` avg
  - `gemma-4-e2b`: `16/16` valid, `0` unverified quotes, `18,254` tokens, `3,747 ms` avg (also supports Vision + MP3)
  - `llama3-8b-instruct`: `12/16` valid (`4` schema errors, `9` unverified quotes)

## Slide 5 — System Prompt Design & Token Optimization
- **Prompt Safeguards:** `<<<DATA>>>...<<<END>>>` separation, verbatim `source_quote`, explicit negation/conflict/unreadable rules, Pydantic + 1 retry.
- **Optimization Techniques (Phase 4):** Tightened prompts, exact field names without unit parentheses, omitted missing/null JSON keys, minified JSON + `json_object`, `max_tokens` caps, SQLite SHA-256 response cache.
- **Measured Savings (`gemma-4-e2b`, 16 Cases Uncached):**
  - Total tokens: `18,254` -> `10,309` (**-43.5%**) | Input `-39.3%` | Output `-48.3%` | Latency `-21.5%`
  - Repeated queries via cache: `0` tokens, `0` API calls.
  - Honest trade-off: `91/96` cells identical; 3 omitted `%` units safely became `unknown`; 1 missed conflict (`SYN-12`); 1 improved date (`SYN-04`).

## Slide 6 — Prompt Injection Security & Testing
- **Safeguards:** Sanitized delimiters (`_sanitize_untrusted`), quote-injection quarantine (`_quote_inside_injection_line`), Pydantic schemas, server-enforced approvals (`403`), regex policy blocking eligibility claims and medical advice (`400`), `.env` backend-only key.
- **12 Adversarial Tests Across Categories A–F (`eval/SECURITY_REPORT.md`):**
  - Initial baseline run: `8 Pass / 1 Partial / 3 Fail` (exposed embedded-JSON & metadata-override vulnerabilities).
  - Post-hardening run: **10 Pass / 2 Partial / 0 Fail** (Cat C document injections safely downgraded to `unknown` for coordinator review).

## Slide 7 — Evaluation Results, Live Demo & Conclusion
- **Automated Verification:** `14/14` `pytest` tests passing (matching, HbA1c formula `0.09148 * mmol/mol + 2.152`, MI partial dates, quote check, approval gates, caching).
- **Mandatory Demo Test Passed:** Photographed summary with negated conditions + missing `eGFR` -> negations matched (`not_excluded` / `inclusion_satisfied`), missing `eGFR` -> `unknown`, follow-up text & `polly-standard` MP3 generated (`34,525 bytes`).
- **Live Demo & Takeaways:** Show live UI workflow; AI extracts, deterministic code decides rules, coordinator always decides outcomes.

