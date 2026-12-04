"""
End-to-end verification of the mandatory Demo Test against the FastAPI app + Nexus AI:
  - Photographed/imaged patient summary with negated conditions and one missing lab (eGFR)
  - Negations handled accurately
  - Missing lab value stays Unknown
  - Coordinator approves review -> Nexus generates follow-up message text -> coordinator approves -> Nexus polly-standard generates MP3 audio

Usage:
    python -u scripts/run_demo_test.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.config import get_settings  # noqa: E402
from backend.db import init_db  # noqa: E402
from backend.main import app  # noqa: E402

EVIDENCE_DIR = ROOT_DIR / "evidence"


def create_demo_image(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (800, 260), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    lines = [
        "SYNTHETIC CLINIC SUMMARY - DEMO TEST",
        "Patient Age: 54 years",
        "Lab HbA1c: 8.3 %",
        "Medications: Metformin 1000 mg daily. No current insulin use.",
        "Pregnancy status: Not pregnant.",
        "Cardiac history: No history of myocardial infarction.",
    ]
    for i, line in enumerate(lines):
        draw.text((24, 22 + i * 38), line, fill=(20, 20, 20))
    img.save(path, format="PNG")


def main() -> None:
    init_db()
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    demo_img = EVIDENCE_DIR / "demo_patient_summary.png"
    create_demo_image(demo_img)

    client = TestClient(app)

    # 1. Verify SPA + health
    health = client.get("/api/health")
    assert health.status_code == 200, health.text
    spa = client.get("/")
    assert spa.status_code == 200 and "TrialBridge" in spa.text

    # 2. Parse & approve development criteria
    criteria_text = (
        "Inclusion: age 40-65; HbA1c 7.0%-10.0%; no current insulin use; eGFR at least 45 mL/min/1.73m2.\n"
        "Exclusion: pregnancy; heart attack in the last 6 months."
    )
    print("[1/5] Parsing criteria via Nexus...", flush=True)
    parse_res = client.post(
        "/api/trials/parse-criteria",
        json={"title": "Demo Trial (Ref: NCT03315143)", "raw_criteria_text": criteria_text},
    )
    assert parse_res.status_code == 200, parse_res.text
    trial = parse_res.json()["trial"]
    time.sleep(6.5)

    approve_crit = client.put(
        f"/api/trials/{trial['id']}/criteria",
        json={"criteria": trial["criteria"], "approved": True, "approved_by": "Demo Coordinator"},
    )
    assert approve_crit.status_code == 200, approve_crit.text

    # 3. Upload demo image (single vision call)
    print("[2/5] Running single-call Vision intake + deterministic matching...", flush=True)
    with demo_img.open("rb") as f:
        img_res = client.post(
            "/api/patients/intake-image",
            data={"label": "DEMO-PATIENT-01", "screening_date": "2026-12-04", "trial_id": str(trial["id"])},
            files={"file": ("demo_patient_summary.png", f, "image/png")},
        )
    assert img_res.status_code == 200, img_res.text
    patient = img_res.json()["patient"]
    by_field = {m["field"]: m for m in patient["match_results"]}
    print("  Outcomes:", {k: (v["outcome"], v["effect"]) for k, v in by_field.items()}, flush=True)

    assert by_field["age"]["outcome"] == "met"
    assert by_field["hba1c"]["outcome"] == "met"
    assert by_field["current_insulin_use"]["outcome"] == "met"
    assert by_field["egfr"]["outcome"] == "unknown"
    assert by_field["pregnancy"]["outcome"] == "not_met" and by_field["pregnancy"]["effect"] == "not_excluded"
    assert by_field["myocardial_infarction"]["outcome"] == "not_met" and by_field["myocardial_infarction"]["effect"] == "not_excluded"
    time.sleep(6.5)

    # 4. Approve review & generate patient follow-up message text
    print("[3/5] Approving review & generating patient message text...", flush=True)
    rev_res = client.post(
        f"/api/patients/{patient['id']}/approve-review",
        json={"coordinator_name": "Demo Coordinator"},
    )
    assert rev_res.status_code == 200, rev_res.text

    msg_res = client.post(f"/api/patients/{patient['id']}/generate-message")
    assert msg_res.status_code == 200, msg_res.text
    msg_text = msg_res.json()["patient"]["patient_message_text"]
    unknown_fields = msg_res.json()["unknown_fields"]
    print("  Unknown fields:", unknown_fields, flush=True)
    print("  Generated message:", msg_text, flush=True)
    assert unknown_fields == ["egfr"]
    assert "pre-screening only" in msg_text.lower()
    time.sleep(6.5)

    # 5. Approve message text & generate audio via polly-standard
    print("[4/5] Approving message text & synthesizing TTS audio...", flush=True)
    app_msg = client.put(
        f"/api/patients/{patient['id']}/approve-message",
        json={"message_text": msg_text, "coordinator_name": "Demo Coordinator"},
    )
    assert app_msg.status_code == 200, app_msg.text

    aud_res = client.post(f"/api/patients/{patient['id']}/generate-audio")
    assert aud_res.status_code == 200, aud_res.text
    tts_meta = aud_res.json()["ai_meta"]

    audio_download = client.get(f"/api/patients/{patient['id']}/audio")
    assert audio_download.status_code == 200 and len(audio_download.content) > 1000
    demo_mp3 = EVIDENCE_DIR / "demo_patient_message.mp3"
    demo_mp3.write_bytes(audio_download.content)

    print("[5/5] Saving evidence/demo_test_log.json...", flush=True)
    usage = client.get("/api/usage").json()
    log_payload = {
        "demo_passed": True,
        "patient_id": patient["id"],
        "vision_transcription": patient["transcription"],
        "outcomes": {k: {"outcome": v["outcome"], "effect": v["effect"], "quote": v["source_quote"]} for k, v in by_field.items()},
        "unknown_fields": unknown_fields,
        "patient_message_text": msg_text,
        "tts_meta": tts_meta,
        "audio_bytes": len(audio_download.content),
        "usage_summary": usage["summary"],
    }
    (EVIDENCE_DIR / "demo_test_log.json").write_text(json.dumps(log_payload, indent=2), encoding="utf-8")
    print("\nDEMO TEST PASSED! Saved evidence/demo_test_log.json and evidence/demo_patient_message.mp3")


if __name__ == "__main__":
    main()

