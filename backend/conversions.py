"""Unit conversion and date-window helpers for deterministic matching."""

from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any, Literal

# Exact NGSP/IFCC conversion constants required by TrialBridge specification.
HBA1C_SLOPE = 0.09148
HBA1C_INTERCEPT = 2.152

_PERCENT_UNITS = {"%", "percent", "pct", "% ngsp", "ngsp %"}
_MMOL_MOL_UNITS = {"mmol/mol", "mmol per mol", "mmol/mol ifcc"}
_EGFR_UNITS = {
    "ml/min/1.73m2",
    "ml/min/1.73 m2",
    "ml/min/1.73m^2",
    "ml/min/1.73 m^2",
    "ml/min/1.73m²",
    "ml/min/1.73 m²",
    "ml/min",
}
_AGE_YEAR_UNITS = {"year", "years", "yr", "yrs", "y"}


def clean_unit(unit: str | None) -> str:
    """Normalize unit text for reliable comparison without altering meaning."""
    if unit is None:
        return ""
    # Collapse internal spaces and lowercase so "mL / min / 1.73 m2" still matches cleanly.
    collapsed = re.sub(r"\s+", " ", unit.strip().lower())
    collapsed = collapsed.replace(" / ", "/").replace("/ ", "/").replace(" /", "/")
    return collapsed


def mmol_per_mol_to_percent(mmol_per_mol: float) -> float:
    """Convert HbA1c from mmol/mol to NGSP % without rounding."""
    return HBA1C_SLOPE * mmol_per_mol + HBA1C_INTERCEPT


def parse_numeric_value(raw_value: Any) -> float | None:
    """Convert int/float or plain numeric string to float; reject booleans."""
    if isinstance(raw_value, bool) or raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def normalize_numeric_field(
    field: str,
    raw_value: Any,
    raw_unit: str | None,
    target_unit: str | None,
) -> tuple[float | None, str | None, str | None]:
    """
    Validate and convert a numeric clinical measurement to the criterion's unit.

    Returns (normalized_value, normalized_unit, error_reason).
    Missing or unsupported lab units return an error so the matcher marks Unknown.
    """
    numeric = parse_numeric_value(raw_value)
    if numeric is None:
        return None, None, f"Non-numeric or missing value for '{field}'."

    unit_norm = clean_unit(raw_unit)
    field_norm = field.strip().lower()

    if field_norm == "hba1c":
        if unit_norm in _PERCENT_UNITS:
            return numeric, "%", None
        if unit_norm in _MMOL_MOL_UNITS:
            # Do not round before comparing against criterion range.
            return mmol_per_mol_to_percent(numeric), "%", None
        return None, None, f"Missing or unsupported HbA1c unit: '{raw_unit}'."

    if field_norm == "egfr":
        if unit_norm in _EGFR_UNITS:
            return numeric, "mL/min/1.73m2", None
        return None, None, f"Missing or unsupported eGFR unit: '{raw_unit}'."

    if field_norm == "age":
        if unit_norm == "" or unit_norm in _AGE_YEAR_UNITS:
            return numeric, "years", None
        return None, None, f"Unsupported age unit: '{raw_unit}'."

    # Generic numeric field: require matching unit if the criterion specifies one.
    target_norm = clean_unit(target_unit)
    if target_norm:
        if unit_norm != target_norm:
            return None, None, f"Unsupported or missing unit '{raw_unit}' (expected '{target_unit}')."
        return numeric, target_unit, None

    return numeric, raw_unit, None


def parse_event_date_range(date_str: str | None) -> tuple[date, date] | None:
    """
    Parse full (YYYY-MM-DD) or partial (YYYY-MM, YYYY) ISO dates into [earliest, latest].

    Partial dates become an inclusive interval so the matcher can tell whether
    every possible day falls inside or outside a criterion's time window.
    """
    if not date_str or not isinstance(date_str, str):
        return None
    text = date_str.strip()

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            exact = date.fromisoformat(text)
            return exact, exact
        except ValueError:
            return None

    if re.fullmatch(r"\d{4}-\d{2}", text):
        year, month = int(text[:4]), int(text[5:7])
        if not 1 <= month <= 12:
            return None
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, 1), date(year, month, last_day)

    if re.fullmatch(r"\d{4}", text):
        year = int(text)
        return date(year, 1, 1), date(year, 12, 31)

    return None


def subtract_months(reference_date: date, months: int) -> date:
    """Subtract calendar months from reference_date, clamping invalid end-of-month days."""
    total_months = reference_date.year * 12 + (reference_date.month - 1) - months
    target_year, target_month_zero = divmod(total_months, 12)
    target_month = target_month_zero + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    target_day = min(reference_date.day, max_day)
    return date(target_year, target_month, target_day)


def classify_event_within_months(
    event_date_str: str | None,
    screening_date: date,
    months: int,
) -> Literal["within", "outside", "ambiguous"]:
    """
    Compare event_date against [screening_date - months, screening_date] (inclusive).

    Returns 'ambiguous' if the date is missing, invalid, in the future, or a partial
    date whose interval straddles the cutoff boundary.
    """
    date_range = parse_event_date_range(event_date_str)
    if date_range is None:
        return "ambiguous"

    earliest, latest = date_range
    cutoff = subtract_months(screening_date, months)

    # Future or straddling-today partial dates cannot be evaluated safely.
    if latest > screening_date:
        return "ambiguous"
    if earliest >= cutoff and latest <= screening_date:
        return "within"
    if latest < cutoff:
        return "outside"
    return "ambiguous"

