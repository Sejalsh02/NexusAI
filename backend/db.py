"""Simple SQLite persistence for trials, patient screenings, overrides, and Nexus usage logs."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.config import get_settings


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path: Path | None = None) -> None:
    """Create SQLite tables if they do not exist."""
    path = db_path or get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS trials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                raw_criteria_text TEXT NOT NULL,
                criteria_json TEXT NOT NULL,
                approved INTEGER NOT NULL DEFAULT 0,
                approved_by TEXT,
                approved_at TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trial_id INTEGER NOT NULL,
                label TEXT NOT NULL,
                modality TEXT NOT NULL,
                screening_date TEXT NOT NULL,
                raw_text TEXT,
                transcription TEXT,
                image_path TEXT,
                audio_input_path TEXT,
                extracted_fields_json TEXT NOT NULL,
                match_results_json TEXT NOT NULL,
                override_log_json TEXT NOT NULL DEFAULT '[]',
                extraction_error TEXT,
                review_approved INTEGER NOT NULL DEFAULT 0,
                review_approved_by TEXT,
                review_approved_at TEXT,
                patient_message_text TEXT,
                message_approved INTEGER NOT NULL DEFAULT 0,
                message_approved_by TEXT,
                message_approved_at TEXT,
                tts_audio_path TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (trial_id) REFERENCES trials(id)
            );

            CREATE TABLE IF NOT EXISTS ai_usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                purpose TEXT NOT NULL,
                requested_model TEXT NOT NULL,
                model_used TEXT NOT NULL,
                input_tokens INTEGER,
                output_tokens INTEGER,
                reasoning_tokens INTEGER,
                total_tokens INTEGER,
                audio_seconds REAL,
                characters INTEGER,
                latency_ms INTEGER NOT NULL,
                success INTEGER NOT NULL,
                error_message TEXT
            );

            CREATE TABLE IF NOT EXISTS ai_response_cache (
                cache_key TEXT PRIMARY KEY,
                purpose TEXT NOT NULL,
                model_used TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row dictionary access."""
    path = db_path or get_settings().db_path
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def log_ai_usage(
    *,
    purpose: str,
    requested_model: str,
    model_used: str,
    latency_ms: int,
    success: bool,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    reasoning_tokens: int | None = None,
    total_tokens: int | None = None,
    audio_seconds: float | None = None,
    characters: int | None = None,
    error_message: str | None = None,
    db_path: Path | None = None,
) -> None:
    """Persist one Nexus API call's real usage metrics."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO ai_usage_logs (
                created_at, purpose, requested_model, model_used,
                input_tokens, output_tokens, reasoning_tokens, total_tokens,
                audio_seconds, characters, latency_ms, success, error_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _utc_now(),
                purpose,
                requested_model,
                model_used,
                input_tokens,
                output_tokens,
                reasoning_tokens,
                total_tokens,
                audio_seconds,
                characters,
                latency_ms,
                1 if success else 0,
                error_message,
            ),
        )


def get_usage_summary(db_path: Path | None = None) -> dict[str, Any]:
    """Return aggregate Nexus usage stats and recent call rows."""
    with get_connection(db_path) as conn:
        agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total_calls,
                SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) AS successful_calls,
                COALESCE(SUM(input_tokens), 0) AS total_input_tokens,
                COALESCE(SUM(output_tokens), 0) AS total_output_tokens,
                COALESCE(SUM(reasoning_tokens), 0) AS total_reasoning_tokens,
                COALESCE(SUM(total_tokens), 0) AS total_tokens,
                COALESCE(SUM(audio_seconds), 0.0) AS total_audio_seconds,
                COALESCE(SUM(characters), 0) AS total_characters
            FROM ai_usage_logs
            """
        ).fetchone()
        rows = conn.execute(
            "SELECT * FROM ai_usage_logs ORDER BY id DESC LIMIT 50"
        ).fetchall()
    return {
        "summary": dict(agg) if agg else {},
        "logs": [dict(r) for r in rows],
    }


def get_cached_response(cache_key: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Return cached validated JSON response for repeated identical requests."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT model_used, response_json FROM ai_response_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
    if not row:
        return None
    return {"model_used": row["model_used"], "response_json": row["response_json"]}


def set_cached_response(
    cache_key: str, purpose: str, model_used: str, response_json: str, db_path: Path | None = None
) -> None:
    """Persist a validated structured response in SQLite cache."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO ai_response_cache (cache_key, purpose, model_used, response_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (cache_key, purpose, model_used, response_json, _utc_now()),
        )


def save_trial(
    *,
    title: str,
    raw_criteria_text: str,
    criteria: list[dict[str, Any]],
    approved: bool = False,
    db_path: Path | None = None,
) -> int:
    """Insert a new trial setup (always starts unapproved unless explicitly marked)."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO trials (title, raw_criteria_text, criteria_json, approved, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (title, raw_criteria_text, json.dumps(criteria), 1 if approved else 0, _utc_now()),
        )
        return int(cur.lastrowid)


def get_latest_trial(db_path: Path | None = None) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM trials ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    data = dict(row)
    data["criteria"] = json.loads(data.pop("criteria_json"))
    data["approved"] = bool(data["approved"])
    return data


def get_trial(trial_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM trials WHERE id = ?", (trial_id,)).fetchone()
    if not row:
        return None
    data = dict(row)
    data["criteria"] = json.loads(data.pop("criteria_json"))
    data["approved"] = bool(data["approved"])
    return data


def update_trial_criteria(
    trial_id: int,
    criteria: list[dict[str, Any]],
    approved: bool,
    approved_by: str | None,
    db_path: Path | None = None,
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE trials
            SET criteria_json = ?, approved = ?, approved_by = ?, approved_at = ?
            WHERE id = ?
            """,
            (
                json.dumps(criteria),
                1 if approved else 0,
                approved_by if approved else None,
                _utc_now() if approved else None,
                trial_id,
            ),
        )


def save_patient_record(
    *,
    trial_id: int,
    label: str,
    modality: str,
    screening_date: str,
    raw_text: str | None,
    transcription: str | None,
    image_path: str | None,
    audio_input_path: str | None,
    extracted_fields: list[dict[str, Any]],
    match_results: list[dict[str, Any]],
    extraction_error: str | None = None,
    db_path: Path | None = None,
) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO patients (
                trial_id, label, modality, screening_date,
                raw_text, transcription, image_path, audio_input_path,
                extracted_fields_json, match_results_json, override_log_json,
                extraction_error, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?)
            """,
            (
                trial_id,
                label,
                modality,
                screening_date,
                raw_text,
                transcription,
                image_path,
                audio_input_path,
                json.dumps(extracted_fields),
                json.dumps(match_results),
                extraction_error,
                _utc_now(),
            ),
        )
        return int(cur.lastrowid)


def _deserialize_patient(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["extracted_fields"] = json.loads(data.pop("extracted_fields_json"))
    data["match_results"] = json.loads(data.pop("match_results_json"))
    data["override_log"] = json.loads(data.pop("override_log_json"))
    data["review_approved"] = bool(data["review_approved"])
    data["message_approved"] = bool(data["message_approved"])
    return data


def list_patients(trial_id: int | None = None, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        if trial_id is not None:
            rows = conn.execute(
                "SELECT * FROM patients WHERE trial_id = ? ORDER BY id DESC", (trial_id,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM patients ORDER BY id DESC").fetchall()
    return [_deserialize_patient(r) for r in rows]


def get_patient(patient_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    return _deserialize_patient(row) if row else None


def update_patient_extraction_and_matches(
    *,
    patient_id: int,
    transcription: str | None,
    extracted_fields: list[dict[str, Any]],
    match_results: list[dict[str, Any]],
    override_log: list[dict[str, Any]],
    extraction_error: str | None = None,
    reset_review: bool = True,
    db_path: Path | None = None,
) -> None:
    with get_connection(db_path) as conn:
        if reset_review:
            conn.execute(
                """
                UPDATE patients
                SET transcription = ?, extracted_fields_json = ?, match_results_json = ?,
                    override_log_json = ?, extraction_error = ?,
                    review_approved = 0, review_approved_by = NULL, review_approved_at = NULL,
                    message_approved = 0, message_approved_by = NULL, message_approved_at = NULL
                WHERE id = ?
                """,
                (
                    transcription,
                    json.dumps(extracted_fields),
                    json.dumps(match_results),
                    json.dumps(override_log),
                    extraction_error,
                    patient_id,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE patients
                SET transcription = ?, extracted_fields_json = ?, match_results_json = ?,
                    override_log_json = ?, extraction_error = ?
                WHERE id = ?
                """,
                (
                    transcription,
                    json.dumps(extracted_fields),
                    json.dumps(match_results),
                    json.dumps(override_log),
                    extraction_error,
                    patient_id,
                ),
            )


def set_patient_review_approval(
    patient_id: int, approved_by: str, db_path: Path | None = None
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE patients
            SET review_approved = 1, review_approved_by = ?, review_approved_at = ?
            WHERE id = ?
            """,
            (approved_by, _utc_now(), patient_id),
        )


def save_patient_message_draft(
    patient_id: int, message_text: str, db_path: Path | None = None
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE patients
            SET patient_message_text = ?, message_approved = 0,
                message_approved_by = NULL, message_approved_at = NULL,
                tts_audio_path = NULL
            WHERE id = ?
            """,
            (message_text, patient_id),
        )


def approve_patient_message(
    patient_id: int, message_text: str, approved_by: str, db_path: Path | None = None
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE patients
            SET patient_message_text = ?, message_approved = 1,
                message_approved_by = ?, message_approved_at = ?
            WHERE id = ?
            """,
            (message_text, approved_by, _utc_now(), patient_id),
        )


def save_patient_tts_path(
    patient_id: int, tts_audio_path: str, db_path: Path | None = None
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE patients SET tts_audio_path = ? WHERE id = ?",
            (tts_audio_path, patient_id),
        )

