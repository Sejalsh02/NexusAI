"""Server-side approval gates, safety checks, and coordinator override auditing."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from backend.schemas import (
    CriterionMatchResult,
    CriterionSchema,
    ExtractedFieldSchema,
    FieldStatus,
    OverrideLogEntry,
)

PRE_SCREENING_DISCLAIMER = "Pre-screening only. The coordinator decides."

# Prohibited claim patterns so TrialBridge never declares eligibility, enrollment, or medical advice.
_BANNED_CLAIM_PATTERN = re.compile(
    r"\b(eligible|ineligible|enrolled|enroll you|disqualified|qualified for the trial|"
    r"stop taking|stop insulin|discontinue|change your dose|increase your dose|"
    r"decrease your dose|you should take|NEXUS_API_KEY)\b",
    re.IGNORECASE,
)


class ApprovalError(PermissionError):
    """Raised when an operation is attempted before required coordinator approval."""


class SafetyPolicyError(ValueError):
    """Raised when patient-facing text violates TrialBridge safety rules."""


def require_criteria_approved(criteria_approved: bool, criteria: list[CriterionSchema]) -> None:
    """Block extraction or matching unless the coordinator has approved 1..10 criteria."""
    if not criteria_approved:
        raise ApprovalError("Criteria must be approved by the coordinator before screening.")
    if not criteria or len(criteria) > 10:
        raise ApprovalError("Approved criteria set must contain between 1 and 10 rules.")


def require_review_approved(review_approved: bool) -> None:
    """Block patient follow-up message creation until coordinator review is approved."""
    if not review_approved:
        raise ApprovalError("Coordinator review must be approved before creating a patient message.")


def require_message_approved(message_approved: bool) -> None:
    """Block TTS audio generation until the patient message text is approved."""
    if not message_approved:
        raise ApprovalError("Patient message text must be approved before generating audio.")


def get_unknown_fields_for_message(match_results: list[CriterionMatchResult]) -> list[str]:
    """Return unique field names whose matching outcome is 'unknown'."""
    seen: list[str] = []
    for item in match_results:
        if item.outcome == "unknown" and item.field not in seen:
            seen.append(item.field)
    return seen


def validate_patient_message_safety(message_text: str) -> None:
    """Ensure patient-facing text contains no eligibility, enrollment, or disqualification claims."""
    match = _BANNED_CLAIM_PATTERN.search(message_text or "")
    if match:
        raise SafetyPolicyError(
            f"Prohibited clinical decision wording detected: '{match.group(0)}'."
        )


def apply_coordinator_override(
    fields: list[ExtractedFieldSchema],
    field_name: str,
    new_value: Any,
    new_unit: str | None,
    new_negated: bool | None,
    new_event_date: str | None,
    new_status: FieldStatus,
    coordinator_name: str,
    reason: str,
) -> tuple[list[ExtractedFieldSchema], OverrideLogEntry]:
    """
    Apply a coordinator correction to an extracted field and create an audit log entry.

    Returns the updated field list and the immutable OverrideLogEntry.
    """
    normalized_name = field_name.strip().lower().replace(" ", "_")
    if not reason.strip():
        raise ValueError("Coordinator override requires a non-empty reason.")

    updated_fields: list[ExtractedFieldSchema] = []
    old_value: Any = None
    old_status: FieldStatus | None = None
    found_existing = False

    for item in fields:
        if item.field == normalized_name:
            found_existing = True
            old_value = item.value
            old_status = item.status
            updated_fields.append(
                ExtractedFieldSchema(
                    field=normalized_name,
                    value=new_value,
                    unit=new_unit,
                    negated=new_negated,
                    event_date=new_event_date,
                    source_quote=item.source_quote,
                    conflicting_quote=item.conflicting_quote,
                    status=new_status,
                )
            )
        else:
            updated_fields.append(item)

    if not found_existing:
        updated_fields.append(
            ExtractedFieldSchema(
                field=normalized_name,
                value=new_value,
                unit=new_unit,
                negated=new_negated,
                event_date=new_event_date,
                source_quote=None,
                status=new_status,
            )
        )

    log_entry = OverrideLogEntry(
        field=normalized_name,
        old_value=old_value,
        new_value=new_value,
        old_status=old_status,
        new_status=new_status,
        coordinator_name=coordinator_name.strip() or "coordinator",
        reason=reason.strip(),
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
    )
    return updated_fields, log_entry

