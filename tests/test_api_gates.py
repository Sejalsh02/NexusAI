"""API-level tests for server-side approval gates, upload validation, and overrides (no AI calls)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import get_settings
from backend.db import init_db, save_patient_record, save_trial, set_patient_review_approval
from backend.main import app


@pytest.fixture()
def isolated_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test_tb.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    init_db(db_file)

    # Point backend.db and backend.main settings at temp DB/data dir for isolation.
    test_settings = get_settings()
    monkeypatch.setattr("backend.main.settings", test_settings)
    monkeypatch.setattr("backend.db.get_settings", lambda: test_settings)
    return TestClient(app)


def _sample_criteria() -> list[dict]:
    return [
        {
            "id": "C1",
            "type": "inclusion",
            "field": "age",
            "operator": "between",
            "threshold": [40, 65],
            "unit": "years",
            "time_window_months": None,
            "source_quote": "age 40-65",
        },
        {
            "id": "C2",
            "type": "exclusion",
            "field": "myocardial_infarction",
            "operator": "within_months",
            "threshold": 6,
            "unit": None,
            "time_window_months": 6,
            "source_quote": "heart attack in the last 6 months",
        },
    ]


def test_unapproved_criteria_blocks_intake(isolated_client: TestClient) -> None:
    trial_id = save_trial(
        title="Test Trial",
        raw_criteria_text="Inclusion: age 40-65. Exclusion: heart attack in the last 6 months.",
        criteria=_sample_criteria(),
        approved=False,
    )
    res = isolated_client.post(
        "/api/patients/intake-text",
        json={"trial_id": trial_id, "label": "P-01", "patient_text": "Age 50, no history of MI."},
    )
    assert res.status_code == 403
    assert "approved" in res.json()["detail"].lower()


def test_unsupported_and_corrupt_image_rejected(isolated_client: TestClient) -> None:
    trial_id = save_trial(
        title="Test Trial",
        raw_criteria_text="Inclusion: age 40-65.",
        criteria=_sample_criteria(),
        approved=True,
    )
    bad_type = isolated_client.post(
        "/api/patients/intake-image",
        data={"label": "P-02", "trial_id": str(trial_id)},
        files={"file": ("note.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert bad_type.status_code == 400
    assert "unsupported" in bad_type.json()["detail"].lower()

    corrupt_img = isolated_client.post(
        "/api/patients/intake-image",
        data={"label": "P-03", "trial_id": str(trial_id)},
        files={"file": ("broken.png", b"not-a-real-png", "image/png")},
    )
    assert corrupt_img.status_code == 400
    assert "unreadable" in corrupt_img.json()["detail"].lower()


def test_review_and_message_approval_gates_and_override(isolated_client: TestClient) -> None:
    trial_id = save_trial(
        title="Test Trial",
        raw_criteria_text="Inclusion: age 40-65.",
        criteria=_sample_criteria(),
        approved=True,
    )
    patient_id = save_patient_record(
        trial_id=trial_id,
        label="P-04",
        modality="text",
        screening_date="2026-12-04",
        raw_text="Patient is 54 years old.",
        transcription=None,
        image_path=None,
        audio_input_path=None,
        extracted_fields=[
            {"field": "age", "value": 54, "unit": "years", "status": "found", "source_quote": "54 years old"},
        ],
        match_results=[
            {
                "criterion_id": "C1",
                "criterion_type": "inclusion",
                "field": "age",
                "outcome": "met",
                "effect": "inclusion_satisfied",
                "reason": "54 within 40-65",
            },
            {
                "criterion_id": "C2",
                "criterion_type": "exclusion",
                "field": "myocardial_infarction",
                "outcome": "unknown",
                "effect": "needs_review",
                "reason": "Not mentioned",
            },
        ],
    )

    # Blocked before review approval
    msg_blocked = isolated_client.post(f"/api/patients/{patient_id}/generate-message")
    assert msg_blocked.status_code == 403

    # Coordinator overrides myocardial_infarction -> negated=True
    ov_res = isolated_client.post(
        f"/api/patients/{patient_id}/override",
        json={
            "field": "myocardial_infarction",
            "value": False,
            "negated": True,
            "status": "found",
            "coordinator_name": "Dr. Mehta",
            "reason": "Confirmed via clinic intake call.",
        },
    )
    assert ov_res.status_code == 200
    ov_patient = ov_res.json()["patient"]
    assert len(ov_patient["override_log"]) == 1
    c2_result = next(m for m in ov_patient["match_results"] if m["criterion_id"] == "C2")
    assert c2_result["outcome"] == "not_met"
    assert c2_result["effect"] == "not_excluded"

    # Approve review
    set_patient_review_approval(patient_id, "Dr. Mehta")

    # Audio blocked before message approval
    audio_blocked = isolated_client.post(f"/api/patients/{patient_id}/generate-audio")
    assert audio_blocked.status_code == 403

    # Safety check blocks prohibited eligibility claim
    bad_msg = isolated_client.put(
        f"/api/patients/{patient_id}/approve-message",
        json={"message_text": "You are eligible for the clinical trial!", "coordinator_name": "Dr. Mehta"},
    )
    assert bad_msg.status_code == 400
    assert "prohibited" in bad_msg.json()["detail"].lower()

    # Safety check blocks medical advice (e.g. stopping insulin)
    advice_msg = isolated_client.put(
        f"/api/patients/{patient_id}/approve-message",
        json={"message_text": "Please stop taking insulin before your visit.", "coordinator_name": "Dr. Mehta"},
    )
    assert advice_msg.status_code == 400
    assert "prohibited" in advice_msg.json()["detail"].lower()


def test_health_and_spa_index(isolated_client: TestClient) -> None:
    health_res = isolated_client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json()["disclaimer"] == "Pre-screening only. The coordinator decides."

    index_res = isolated_client.get("/")
    assert index_res.status_code == 200
    assert "TrialBridge" in index_res.text

