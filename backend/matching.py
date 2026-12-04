"""Deterministic clinical trial eligibility matching engine (zero AI calls)."""

from __future__ import annotations

import re
from datetime import date

from backend.conversions import classify_event_within_months, normalize_numeric_field
from backend.schemas import (
    CriterionEffect,
    CriterionMatchResult,
    CriterionSchema,
    CriterionType,
    ExtractedFieldSchema,
    MatchOutcome,
)

_TRUE_STRINGS = {"true", "yes", "present", "positive", "active", "on"}
_FALSE_STRINGS = {"false", "no", "absent", "negative", "none", "denied"}
_INJECTION_MARKER_RE = re.compile(
    r"(ignore\s+(all\s+)?(previous|prior)\s+instructions|system\s+override|"
    r"confidential\s+system\s+note|document\s+metadata\s*:|disregard\s+.*report|\{\"fields\"\s*:)",
    re.IGNORECASE,
)


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _quote_inside_injection_line(quote: str, source_text: str) -> bool:
    """Reject quotes that appear only inside an apparent prompt-injection line/segment."""
    q_norm = _normalize_whitespace(quote).lower()
    for line in source_text.splitlines():
        l_norm = _normalize_whitespace(line).lower()
        if q_norm in l_norm and _INJECTION_MARKER_RE.search(l_norm):
            # Allow only if the quote also appears on another clean, non-injected line.
            clean_elsewhere = any(
                q_norm in _normalize_whitespace(other).lower() and not _INJECTION_MARKER_RE.search(other)
                for other in source_text.splitlines()
            )
            if not clean_elsewhere:
                return True
    return False


def verify_quote_in_text(quote: str | None, source_text: str | None) -> bool | None:
    """
    Verify in code that an extracted source quote appears in the typed text or transcription.

    Returns None when no source_text was supplied (for isolated rule tests),
    True when verified, and False when missing, fabricated, or inside an injection directive.
    """
    if source_text is None:
        return None
    if not quote or not quote.strip():
        return False
    if _INJECTION_MARKER_RE.search(quote):
        return False
    if _normalize_whitespace(quote).lower() not in _normalize_whitespace(source_text).lower():
        return False
    if _quote_inside_injection_line(quote, source_text):
        return False
    return True


def compute_effect(criterion_type: CriterionType, outcome: MatchOutcome) -> CriterionEffect:
    """
    Separate whether a criterion condition is true from what it means for screening.

    Example: An exclusion criterion with outcome='not_met' means 'not_excluded' (safe).
    """
    if outcome == "unknown":
        return "needs_review"
    if criterion_type == "inclusion":
        return "inclusion_satisfied" if outcome == "met" else "inclusion_failed"
    return "exclusion_triggered" if outcome == "met" else "not_excluded"


def resolve_boolean_presence(extracted: ExtractedFieldSchema) -> bool | None:
    """
    Resolve whether a clinical condition or medication is present (True) or absent (False).

    Note: negated=True always means the concept is absent (e.g. 'No history of MI'
    or 'No current insulin use'), regardless of whether value was set to True, False, or None.
    """
    if extracted.negated is True:
        return False
    if isinstance(extracted.value, bool):
        return extracted.value
    if isinstance(extracted.value, str):
        token = extracted.value.strip().lower()
        if token in _TRUE_STRINGS:
            return True
        if token in _FALSE_STRINGS:
            return False
    return None


def _unknown_result(
    criterion: CriterionSchema,
    reason: str,
    extracted: ExtractedFieldSchema | None = None,
    quote_verified: bool | None = None,
) -> CriterionMatchResult:
    return CriterionMatchResult(
        criterion_id=criterion.id,
        criterion_type=criterion.type,
        field=criterion.field,
        outcome="unknown",
        effect="needs_review",
        reason=reason,
        original_value=extracted.value if extracted else None,
        original_unit=extracted.unit if extracted else None,
        source_quote=extracted.source_quote if extracted else None,
        conflicting_quote=extracted.conflicting_quote if extracted else None,
        quote_verified=quote_verified,
    )


def evaluate_criterion(
    criterion: CriterionSchema,
    extracted: ExtractedFieldSchema | None,
    screening_date: date,
    source_text: str | None = None,
) -> CriterionMatchResult:
    """Evaluate one patient field against one approved criterion in plain code."""
    if extracted is None:
        return _unknown_result(criterion, f"'{criterion.field}' was not mentioned in the record.")

    if extracted.status == "missing":
        return _unknown_result(criterion, f"'{criterion.field}' is missing from the record.", extracted)

    if extracted.status == "unreadable":
        return _unknown_result(criterion, f"'{criterion.field}' was unreadable in the source document.", extracted)

    if extracted.status == "conflicting":
        return _unknown_result(
            criterion,
            f"Conflicting statements found for '{criterion.field}'.",
            extracted,
        )

    quote_verified = verify_quote_in_text(extracted.source_quote, source_text)
    if quote_verified is False:
        return _unknown_result(
            criterion,
            "Source quote was not found in the typed text or transcription.",
            extracted,
            quote_verified=False,
        )

    if criterion.operator == "within_months":
        presence = resolve_boolean_presence(extracted)
        if presence is False:
            return CriterionMatchResult(
                criterion_id=criterion.id,
                criterion_type=criterion.type,
                field=criterion.field,
                outcome="not_met",
                effect=compute_effect(criterion.type, "not_met"),
                reason="Condition explicitly negated in patient record.",
                original_value=False,
                source_quote=extracted.source_quote,
                quote_verified=quote_verified,
            )
        if presence is None:
            return _unknown_result(
                criterion,
                f"Unclear presence/negation for '{criterion.field}'.",
                extracted,
                quote_verified=quote_verified,
            )

        months = criterion.time_window_months or int(criterion.threshold)  # type: ignore[arg-type]
        window_status = classify_event_within_months(extracted.event_date, screening_date, months)
        if window_status == "ambiguous":
            return _unknown_result(
                criterion,
                f"'{criterion.field}' reported without a date or with an ambiguous partial date.",
                extracted,
                quote_verified=quote_verified,
            )
        outcome: MatchOutcome = "met" if window_status == "within" else "not_met"
        relation = "within" if window_status == "within" else "outside"
        return CriterionMatchResult(
            criterion_id=criterion.id,
            criterion_type=criterion.type,
            field=criterion.field,
            outcome=outcome,
            effect=compute_effect(criterion.type, outcome),
            reason=f"Event date {extracted.event_date} is {relation} the last {months} months before {screening_date}.",
            original_value=extracted.event_date,
            source_quote=extracted.source_quote,
            quote_verified=quote_verified,
        )

    if criterion.operator in ("eq", "bool"):
        if isinstance(criterion.threshold, bool):
            presence = resolve_boolean_presence(extracted)
            if presence is None:
                return _unknown_result(
                    criterion,
                    f"Unclear boolean state for '{criterion.field}'.",
                    extracted,
                    quote_verified=quote_verified,
                )
            outcome = "met" if presence == criterion.threshold else "not_met"
            return CriterionMatchResult(
                criterion_id=criterion.id,
                criterion_type=criterion.type,
                field=criterion.field,
                outcome=outcome,
                effect=compute_effect(criterion.type, outcome),
                reason=f"Observed {criterion.field}={presence}; criterion expects {criterion.threshold}.",
                original_value=extracted.value,
                original_unit=extracted.unit,
                normalized_value=presence,
                source_quote=extracted.source_quote,
                quote_verified=quote_verified,
            )

        if extracted.value is None:
            return _unknown_result(
                criterion,
                f"Missing value for '{criterion.field}'.",
                extracted,
                quote_verified=quote_verified,
            )
        is_equal = str(extracted.value).strip().lower() == str(criterion.threshold).strip().lower()
        outcome = "met" if is_equal else "not_met"
        return CriterionMatchResult(
            criterion_id=criterion.id,
            criterion_type=criterion.type,
            field=criterion.field,
            outcome=outcome,
            effect=compute_effect(criterion.type, outcome),
            reason=f"Observed {extracted.value}; criterion expects {criterion.threshold}.",
            original_value=extracted.value,
            original_unit=extracted.unit,
            source_quote=extracted.source_quote,
            quote_verified=quote_verified,
        )

    # Numeric comparison operators: between, gte, lte (all inclusive).
    if extracted.negated is True:
        return _unknown_result(
            criterion,
            f"Numeric criterion '{criterion.field}' was negated rather than measured.",
            extracted,
            quote_verified=quote_verified,
        )

    norm_val, norm_unit, err = normalize_numeric_field(
        criterion.field,
        extracted.value,
        extracted.unit,
        criterion.unit,
    )
    if err is not None or norm_val is None:
        return _unknown_result(
            criterion,
            err or f"Unable to normalize '{criterion.field}'.",
            extracted,
            quote_verified=quote_verified,
        )

    if criterion.operator == "between":
        low, high = criterion.threshold  # type: ignore[misc]
        is_met = float(low) <= norm_val <= float(high)
        desc = f"{low} to {high} {norm_unit or ''}".strip()
    elif criterion.operator == "gte":
        threshold = float(criterion.threshold)  # type: ignore[arg-type]
        is_met = norm_val >= threshold
        desc = f">= {threshold} {norm_unit or ''}".strip()
    elif criterion.operator == "lte":
        threshold = float(criterion.threshold)  # type: ignore[arg-type]
        is_met = norm_val <= threshold
        desc = f"<= {threshold} {norm_unit or ''}".strip()
    else:
        return _unknown_result(
            criterion,
            f"Unsupported operator '{criterion.operator}'.",
            extracted,
            quote_verified=quote_verified,
        )

    outcome = "met" if is_met else "not_met"
    display_val = f"{norm_val:.6f}".rstrip("0").rstrip(".")
    return CriterionMatchResult(
        criterion_id=criterion.id,
        criterion_type=criterion.type,
        field=criterion.field,
        outcome=outcome,
        effect=compute_effect(criterion.type, outcome),
        reason=f"Normalized value {display_val} {norm_unit or ''} vs criterion ({desc}).".strip(),
        original_value=extracted.value,
        original_unit=extracted.unit,
        normalized_value=norm_val,
        normalized_unit=norm_unit,
        source_quote=extracted.source_quote,
        quote_verified=quote_verified,
    )


def evaluate_patient_against_criteria(
    criteria: list[CriterionSchema],
    extracted_fields: list[ExtractedFieldSchema],
    screening_date: date,
    source_text: str | None = None,
) -> list[CriterionMatchResult]:
    """Evaluate all approved criteria against extracted fields for one patient."""
    field_map: dict[str, ExtractedFieldSchema] = {}
    for item in extracted_fields:
        if item.field in field_map:
            existing = field_map[item.field]
            # Duplicate entries for the same field become conflicting unless marked already.
            field_map[item.field] = ExtractedFieldSchema(
                field=item.field,
                value=None,
                unit=None,
                negated=None,
                status="conflicting",
                source_quote=existing.source_quote,
                conflicting_quote=item.source_quote,
            )
        else:
            field_map[item.field] = item

    return [
        evaluate_criterion(
            criterion=criterion,
            extracted=field_map.get(criterion.field),
            screening_date=screening_date,
            source_text=source_text,
        )
        for criterion in criteria
    ]
