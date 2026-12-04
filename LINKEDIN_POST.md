# LinkedIn Showcase Post Draft (`LINKEDIN_POST.md`)

*(Replace `<DEPLOYED_URL>`, `<GITHUB_URL>`, and `<TEAM_MEMBERS>` before publishing, attach `project-writeup.pdf` and your <=3-minute demo video, and tag **Navigate Labs**, **Chandigarh University**, and **AIT/CSE**.)*

---

Excited to share **TrialBridge**, our capstone project built during the **Navigate Labs – Generative AI Level 1 Training Program at Chandigarh University**!

**The Problem:**  
Clinical research coordinators spend significant time pre-screening patient records (typed notes, photographed lab sheets, and voice dictations) against multi-rule clinical trial criteria—where missed negations (*"no current insulin use"*), unit mismatches (HbA1c `%` vs `mmol/mol`), or missing lab results easily cause errors.

**Our Solution — TrialBridge:**  
We built a multimodal, token-efficient, and security-hardened clinical trial pre-screening web app powered exclusively by the **Nexus AI Platform** (reference trial: ClinicalTrials.gov `NCT03315143`):
- **3 Input Modalities:** Typed text, single-call Vision OCR + field extraction (`gemma-4-e2b`), and voice dictation with an editable transcript.
- **2 Output Modalities:** Structured JSON evidence + plain-language follow-up text (`nova-micro`) and speech audio (`polly-standard`).
- **Deterministic Matching & Human-in-the-Loop Safety:** All numeric bounds, HbA1c unit conversions, MI date windows, and quote verifications run in plain Python code—never by an LLM. Every consequential step (criteria approval, coordinator review, patient message text) is server-enforced, and the app never declares eligibility or gives medical advice (*"Pre-screening only. The coordinator decides."*).

**What We Learned & Measured:**  
- **Multi-Model Benchmarking:** Compared `gemma-4-e2b`, `nova-micro`, and `llama3-8b-instruct` across 16 synthetic cases on schema validity, quote accuracy, tokens, and latency.
- **Token Optimization:** Reduced uncached extraction tokens by **43.5%** (`18,254` -> `10,309` tokens) via prompt compression, compact JSON outputs, `max_tokens` limits, and SQLite response caching.
- **Prompt Injection Defense:** Tested 12 attacks across text, documents, images, audio, and unsafe domain requests, hardening delimiter sanitization and quote-injection quarantine (`10 Pass / 2 Partial / 0 Fail`).

**Links & Artifacts:**  
- **Live App:** `<DEPLOYED_URL>`  
- **GitHub Repo:** https://github.com/Sejalsh02/NexusAI  
- **One-Page Write-Up & 3-Minute Demo Video:** Attached below!  

Grateful to our mentors and teammates `<TEAM_MEMBERS>`!  

@Navigate Labs @Chandigarh University @AIT/CSE  
#GenerativeAI #ClinicalTrials #HealthcareAI #NavigateLabs #ChandigarhUniversity #AITCSE #FastAPI #React

