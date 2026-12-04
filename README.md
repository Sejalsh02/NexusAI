# TrialBridge — Clinical Trial Eligibility Pre-Screening Assistant

> **Pre-screening only. The coordinator decides.**  
> Built for the **Navigate Labs – Generative AI Level 1 Capstone**.

TrialBridge helps clinical research coordinators pre-screen synthetic patient summaries (typed text, photographed/scanned lab reports, and voice dictation) against structured clinical trial inclusion/exclusion criteria. All AI calls go **exclusively through the Nexus AI Platform** (`https://nexusapi.navigatelabs.ai/v1`), while all numeric comparisons, HbA1c unit conversions, date checks, quote verification, and approval gates run in **deterministic Python code**.

---

## Project Links
- **Deployed Application:** `<ADD_DEPLOYED_URL_AFTER_HOSTING>` (recommended free single-service host: Hugging Face Spaces Docker SDK or Render)
- **GitHub Repository:** https://github.com/Sejalsh02/NexusAI
- **Demo Video (<=3 min):** `<ADD_VIDEO_LINK>`
- **LinkedIn Showcase:** `<ADD_LINKEDIN_POST_URL>`
- **Real Reference Clinical Trial:** ClinicalTrials.gov **[NCT03315143](https://clinicaltrials.gov/study/NCT03315143)** (SCORED — Type 2 Diabetes & Moderate Renal Impairment)

---

## Key Features & Safety Boundaries
- **Criteria Setup & Server-Enforced Approval:** Parses pasted eligibility text into `<=10` Pydantic-validated rules. Nothing runs until the coordinator reviews and approves criteria on the server (`403` otherwise).
- **Multimodal Intake (3 Input, 2 Output Modalities):**
  - *Text Input:* Typed clinical summaries.
  - *Image Input:* Photographed/scanned reports parsed in **one vision call** (verbatim transcription + extracted fields), displayed side-by-side with the original photo.
  - *Audio Input:* Voice dictation transcribed into an **editable transcript** before extraction.
  - *Text Output:* Structured JSON criteria/extractions + plain-language *"what we still need"* message (generated solely from `Unknown` fields).
  - *Audio Output:* Coordinator-approved patient message synthesized via Nexus `polly-standard`.
- **Deterministic Matching Engine (Zero AI):**
  - Separates condition outcome (`met` / `not_met` / `unknown`) from trial effect (`inclusion_satisfied`, `inclusion_failed`, `exclusion_triggered`, `not_excluded`, `needs_review`).
  - Missing, unreadable, conflicting, or unsupported units always become `Unknown` (never `Not met`).
  - Exact HbA1c conversion without pre-rounding: `percent = 0.09148 * mmol_per_mol + 2.152`.
  - Compares MI dates (including partial `YYYY-MM` / `YYYY` intervals) against an explicit screening date.
  - Verifies in code that every `source_quote` exists in the source text/transcription and is not inside a prompt-injection line.
- **Human Review & Audit Trail:** Coordinator can override any field with a required reason (`OverrideLogEntry` logged) and must approve review before generating a patient message, and approve text before generating audio.
- **No Medical Advice / No Eligibility Claims:** Never states a patient is *eligible*, *ineligible*, or *enrolled*.

---

## Application of the Six Course Modules
1. **Introduction to AI & Digital Fluency:** Scoped a real healthcare workflow bottleneck (clinical trial pre-screening), separating deterministic rules (Python) from unstructured extraction (LLMs) and keeping humans in control.
2. **Basics of Generative AI:** Measured real token consumption (`prompt_tokens`, `completion_tokens`, `reasoning_tokens`), latency, temperature `0.0` determinism, and `max_tokens` output caps across multiple Nexus models (`nova-micro`, `gemma-4-e2b`, `llama3-8b-instruct`).
3. **Prompt Engineering with LLM:** Iterated from baseline prompts (`0d1f8fa`) to token-optimized structured JSON prompts (`PROMPTS.md`), achieving **43.5% total token reduction** (`18,254` -> `10,309` tokens across 16 cases) plus SQLite response caching.
4. **Prompt Engineering with Vision Models:** Designed single-call vision extraction (`VISION_SYSTEM_PROMPT`) returning verbatim transcription + fields in one API request (`gemma-4-e2b`), plus side-by-side photo inspection and unreadable-region handling.
5. **AI with Audio & Speech Models:** Implemented voice dictation STT (`whisper-1` with Nexus `gemma-4-e2b` MP3 fallback) with an editable transcript gate, and patient follow-up TTS (`polly-standard`, `Joanna` MP3) logging audio seconds and character counts.
6. **Ethical AI & Safety:** Enforced synthetic-only data, `.env` backend-only key isolation, `<<<DATA>>>` delimiter sanitization, quote-injection quarantine, Pydantic validation + 1 retry, `slowapi` rate limiting, server-side approval gates, and 12 adversarial tests across Categories A–F (`eval/SECURITY_REPORT.md`).

---

## Nexus Models & Measured Modality Support
All AI calls route through [backend/nexus_client.py](backend/nexus_client.py).

| Purpose | Configured / Verified Nexus Model | Notes from Phase 0 & Phase 3 |
|---|---|---|
| Criteria Parsing & Patient Message | `nova-micro` | `16/16` valid schemas, `2.32s` avg extraction latency |
| Text Extraction & Vision OCR+Extract | `gemma-4-e2b` | `16/16` valid schemas, supports PNG/JPEG vision + MP3 audio |
| Speech-to-Text | `whisper-1` (fallback: `gemma-4-e2b` MP3) | `whisper-1` returned upstream `401` during Phase 0; `gemma-4-e2b` MP3 verified working |
| Text-to-Speech | `polly-standard` (`Joanna` MP3) | Verified working (`~1.3s`, ~34–40 KB MP3) |

*(Note: `gemini-3.1-flash-lite` returned upstream `402` and `gpt-5-nano`, `claude-haiku-5-5`, `gpt-6-luna`, `whisper-1` returned upstream `401` on the Nexus gateway during Phase 0 smoke testing; `llama3-8b-instruct` failed 4/16 extraction schemas in Phase 3.)*

---

## Architecture
```
React + Vite SPA (frontend/dist)
        |  HTTP /api/*
FastAPI Single Service (backend/main.py, slowapi, upload validation)
   |             |                      |
SQLite       Deterministic          nexus_client.py
(backend/    Matcher & Gates        (cache, retry, usage log)
 db.py)      (matching.py,               |
              conversions.py,       Nexus AI Platform
              approvals.py)         (nexusapi.navigatelabs.ai/v1)
```

---

## Local Setup & Testing

### 1. Environment
```powershell
Copy-Item .env.example .env
# Edit .env and set your NEXUS_API_KEY (never commit .env)
pip install -r requirements.txt
```

### 2. Build Frontend & Run Single Service
```powershell
cd frontend
npm install
npm run build
cd ..
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000`.

### 3. Run Tests & Evaluations
```powershell
# Unit, API gate, and optimization tests (zero AI calls)
pytest -v

# Baseline vs optimized 16-case extraction evaluation (paced for 10 req/min Nexus limit)
python -u eval/run_eval.py --dataset eval/cases_baseline_15.json --out eval/optimized_results.json --model gemma-4-e2b --pace 6.5

# Security & prompt injection suite (Categories A-F)
python -u eval/run_security_tests.py --pace 6.5

# Mandatory Demo Test (photo with negations + missing eGFR -> text & audio)
python -u scripts/run_demo_test.py
```

---

## Deployment (Single Service)
A multi-stage [Dockerfile](Dockerfile) and [render.yaml](render.yaml) are included.
- **Hugging Face Spaces (Docker SDK, free):** Create a Docker Space, add `NEXUS_API_KEY` (Secret) and `NEXUS_API_BASE_URL=https://nexusapi.navigatelabs.ai/v1` in Space Settings -> Variables & Secrets, and push the repo. Limits: 2 vCPU, 16 GB RAM, sleeps after 48h inactivity, ephemeral SQLite storage.
- **Render (Free Web Service):** Connect repo using `render.yaml` and set `NEXUS_API_KEY`. Limits: 512 MB RAM, spins down after 15 min inactivity, ephemeral disk.

---

## Known Limitations
1. Your Nexus key has a **10 requests/minute** throttling limit; rapid bursts return HTTP `429`.
2. `whisper-1`, `gemini-3.1-flash-lite`, `gpt-5-nano`, `claude-haiku-5-5`, and `gpt-6-luna` returned upstream `401`/`402` errors on the Nexus router during smoke testing; `gemma-4-e2b` handles vision and MP3 audio transcription on Nexus until upstream keys are refreshed.
3. `eval/cases_baseline_15.json` expected labels must be filled in manually by the team via `eval/manual_labeling_sheet.md` and scored with `eval/score_labels.py`.
4. Free-tier container filesystems are ephemeral, so SQLite state resets on container rebuild/sleep.

