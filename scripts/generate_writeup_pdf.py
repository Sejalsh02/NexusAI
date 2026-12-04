"""
Generate strictly one-page project-writeup.pdf using fpdf2 and verify page count == 1.

Usage:
    python scripts/generate_writeup_pdf.py
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF
from pypdf import PdfReader

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_PDF = ROOT_DIR / "project-writeup.pdf"


def build_pdf() -> None:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    pdf.set_margins(14, 12, 14)

    # Header bar
    pdf.set_fill_color(16, 42, 67)
    pdf.rect(0, 0, 210, 24, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(14, 5)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 7, "TrialBridge - Clinical Trial Eligibility Pre-Screening Assistant", ln=1)
    pdf.set_x(14)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(
        0,
        5,
        "Navigate Labs Generative AI Level 1 Capstone | Domain: Healthcare (Ref Trial: NCT03315143) | Team: <Team Names>",
        ln=1,
    )

    pdf.set_text_color(22, 36, 51)
    pdf.set_y(28)

    def section(title: str, body: str) -> None:
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(15, 92, 110)
        pdf.cell(0, 5.5, title, ln=1)
        pdf.set_font("Helvetica", "", 9.2)
        pdf.set_text_color(30, 40, 50)
        pdf.multi_cell(0, 4.4, body)
        pdf.ln(2.2)

    section(
        "1. Industry Problem & Proposed Solution",
        "Clinical research coordinators spend significant time manually pre-screening messy patient notes, "
        "photographed lab sheets, and dictated intake summaries against multi-rule trial protocols. Manual "
        "review is error-prone around negations ('no current insulin use'), HbA1c unit conversions (% vs mmol/mol), "
        "partial heart-attack dates, and missing labs. TrialBridge pairs Nexus AI multimodal extraction with "
        "deterministic Python matching rules and server-enforced human approvals ('Pre-screening only. The coordinator decides.').",
    )

    section(
        "2. Key Features & Nexus AI Technologies",
        "- Multimodal Intake (3 Inputs, 2 Outputs): Typed text, single-call Vision OCR+extraction (gemma-4-e2b on PNG/JPEG), "
        "voice dictation (whisper-1 configured, gemma-4-e2b MP3 fallback) with editable transcript, plain-language follow-up "
        "text (nova-micro), and patient speech audio (polly-standard, Joanna MP3).\n"
        "- Deterministic Matching & Unit Math: Exact HbA1c conversion (percent = 0.09148 * mmol/mol + 2.152) without pre-rounding, "
        "inclusive ranges, silence != negation, partial-date interval checking, and verbatim source-quote verification.\n"
        "- Safety & Human Review: Server-side approval gates (criteria -> screening -> coordinator review -> message -> audio), "
        "side-by-side photo/OCR view, audit-logged coordinator overrides, and zero eligibility or medical-advice claims.",
    )

    section(
        "3. Application Workflow & Industry Impact",
        "1) Coordinator pastes protocol rules -> Nexus parses <=10 Pydantic-validated criteria -> Coordinator approves on server.\n"
        "2) Coordinator submits typed text, lab photo, or voice dictation -> Nexus extracts only required fields.\n"
        "3) Python matcher outputs Met / Not met / Unknown + separate Effect badge (e.g., Exclusion Not met = Not excluded).\n"
        "4) Coordinator verifies evidence, logs any overrides, approves review, and sends Unknown-only text & audio follow-up.\n"
        "Impact: Cuts repetitive screening overhead while keeping clinical accountability 100% with the human coordinator.",
    )

    section(
        "4. Measured Engineering Results (Nexus Evaluation, Optimization & Security)",
        "- Model Comparison (16 cases): nova-micro (96.9% acc, 0 missing->not_met, 0 negation err, 16,504 tokens, 2.32s avg) & "
        "gemma-4-e2b (96.9% acc, 18,254 tokens, 3.75s avg) outperformed llama3-8b-instruct (63.5% acc, 4 schema errors).\n"
        "- Token Optimization: Prompt tightening, omitted null/missing JSON keys, max_tokens caps, and SQLite caching reduced "
        "uncached tokens by 43.5% (18,254 -> 10,309, 93.8% acc, 0 missing->not_met, 0 negation err), 0 tokens on cache hits.\n"
        "- Prompt Injection Security (12 tests, Categories A-F): Hardened delimiter sanitization, quote-injection quarantine, "
        "and medical-advice filters achieved 10 Pass / 2 Partial / 0 Fail (14/14 pytest tests passing; Demo Test passed).",
    )

    section(
        "5. Project Links",
        "Deployed Application: <ADD_DEPLOYED_URL>\n"
        "Public GitHub Repository: https://github.com/Sejalsh02/NexusAI\n"
        "Real Reference Trial: https://clinicaltrials.gov/study/NCT03315143",
    )

    pdf.output(str(OUT_PDF))

    reader = PdfReader(str(OUT_PDF))
    pages = len(reader.pages)
    assert pages == 1, f"Expected strictly 1 page, got {pages}"
    print(f"Generated {OUT_PDF.relative_to(ROOT_DIR)} successfully (pages={pages}).")


if __name__ == "__main__":
    build_pdf()

