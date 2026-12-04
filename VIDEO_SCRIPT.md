# TrialBridge — 3-Minute Demonstration Video Script

**Target Duration:** 2:45 – 3:00 (All team members should speak on their section)

---

### [0:00 – 0:30] Problem & Solution (Speaker 1)
- **Visual:** Slide 1–2 + TrialBridge banner showing *"Pre-screening only. The coordinator decides."*
- **Narration:** "Hi, we're Team `<Team Name>` from Chandigarh University, and this is **TrialBridge**, our clinical trial eligibility pre-screening assistant built for the Navigate Labs Generative AI Level 1 Capstone. Clinical research coordinators spend hours reviewing typed notes, lab photos, and dictated intakes against trial protocols like ClinicalTrials.gov `NCT03315143`—where missing a negation like 'no insulin', misreading `mmol/mol` HbA1c, or guessing missing labs can cause costly screening errors. TrialBridge uses the **Nexus AI Platform** for multimodal extraction and messaging, while keeping all math, unit conversions, matching, and approval gates in deterministic Python code."

### [0:30 – 1:15] Live Criteria Approval & Multimodal Photo Demo (Speaker 2)
- **Visual:** Screen share of `http://127.0.0.1:8000` (or deployed URL).
- **Actions & Narration:**
  1. **Tab 1 (Criteria Setup):** Click *Load Dev Scenario*, click *Parse Criteria with Nexus* (`nova-micro`), show the 6 structured rules, and click *Approve Criteria on Server* (noting intake is blocked with `403` until approved).
  2. **Tab 2 (Patient Intake — Photo):** Upload the photographed patient summary (`demo_patient_summary.png`) that has negated conditions (*no insulin, not pregnant, no history of MI*) and a **missing eGFR**. Click *Run Single-Call Vision & Match* (`gemma-4-e2b`).

### [1:15 – 2:05] Coordinator Review Matrix, Overrides & Patient Text/Audio (Speaker 3)
- **Visual:** Tab 3 (Review Matrix & Detail Panel).
- **Actions & Narration:**
  - "In the Review Matrix, TrialBridge separates the condition outcome from the trial effect—so 'Not met' on pregnancy and heart attack clearly shows **Not excluded (OK)**, while the missing eGFR stays **Unknown (Needs review)**, never Not met."
  - Show the original photo side-by-side with the vision transcription and verbatim source quotes.
  - Click *Approve Coordinator Review*, then *Generate Patient Follow-Up Draft* (`nova-micro`), showing it asks **only** for the missing eGFR and never states eligibility or medical advice.
  - Edit/confirm text -> click *Approve Message Text* -> click *Generate Audio (`polly-standard`)* and play the generated MP3 audio live.

### [2:05 – 2:55] Engineering Rigor: Model Comparison, Token Savings & Security (Speaker 4 / All)
- **Visual:** Tab 4 (Nexus Usage) + quick glance at `MODEL_COMPARISON.md`, `OPTIMIZATION_REPORT.md`, and `SECURITY_REPORT.md`.
- **Narration:**
  - "All Nexus calls route through `nexus_client.py`, logging real tokens and latency. Comparing 3 Nexus models across 16 synthetic cases showed `nova-micro` and `gemma-4-e2b` both achieved 16/16 valid schemas while `llama3-8b-instruct` failed 4/16."
  - "In Phase 4, tightening prompts, omitting null/missing JSON fields, enforcing `max_tokens`, and adding a SQLite response cache cut uncached total tokens by **43.5%** (`18,254` down to `10,309`), and repeated requests cost **0 tokens**."
  - "In Phase 5, we ran 12 prompt-injection tests across all 6 categories (text, document, image, audio, and unsafe clinical requests). After discovering 3 edge-model injection failures initially, we added quote-injection quarantine and medical-advice filters, bringing results to **10 Pass, 2 Partial, 0 Fail**. Thank you!"

