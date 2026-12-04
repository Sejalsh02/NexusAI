"""Pydantic schemas for TrialBridge criteria, extraction, matching, and approvals."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

CriterionType = Literal["inclusion", "exclusion"]
CriterionOperator = Literal["between", "gte", "lte", "eq", "bool", "within_months"]
FieldStatus = Literal["found", "missing", "conflicting", "unreadable"]
MatchOutcome = Literal["met", "not_met", "unknown"]
CriterionEffect = Literal[
    "inclusion_satisfied",
    "inclusion_failed",
    "exclusion_triggered",
    "not_excluded",
    "needs_review",
]


class CriterionSchema(BaseModel):
    """One structured eligibility rule parsed from trial protocol text."""

    id: str = Field(..., min_length=1, max_length=32)
    type: CriterionType
    field: str = Field(..., min_length=1, max_length=64)
    operator: CriterionOperator
    threshold: float | int | bool | list[float] | str
    unit: str | None = None
    time_window_months: int | None = Field(default=None, ge=1)
    source_quote: str = Field(..., min_length=1)

    @field_validator("field")
    @classmethod
    def normalize_field_name(cls, value: str) -> str:
        # Normalize field keys so matching does not fail on minor casing/spacing differences.
        return value.strip().lower().replace(" ", "_")

    @model_validator(mode="after")
    def validate_operator_threshold(self) -> "CriterionSchema":
        if self.operator == "between":
            if (
                not isinstance(self.threshold, list)
                or len(self.threshold) != 2
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in self.threshold)
            ):
                raise ValueError("Operator 'between' requires a [min, max] numeric list.")
            if self.threshold[0] > self.threshold[1]:
                raise ValueError("Operator 'between' requires min <= max.")
        elif self.operator in ("gte", "lte"):
            if not isinstance(self.threshold, (int, float)) or isinstance(self.threshold, bool):
                raise ValueError(f"Operator '{self.operator}' requires a numeric threshold.")
        elif self.operator == "within_months":
            months = self.time_window_months if self.time_window_months is not None else self.threshold
            if not isinstance(months, (int, float)) or isinstance(months, bool) or months <= 0:
                raise ValueError("Operator 'within_months' requires a positive number of months.")
            self.time_window_months = int(months)
        return self


class CriteriaSetSchema(BaseModel):
    """At most 10 eligibility criteria for a trial pre-screening setup."""

    criteria: list[CriterionSchema] = Field(..., min_length=1, max_length=10)


class ExtractedFieldSchema(BaseModel):
    """One clinical fact extracted from patient text, image, or transcript."""

    field: str = Field(..., min_length=1, max_length=64)
    value: float | int | bool | str | None = None
    unit: str | None = None
    negated: bool | None = None
    event_date: str | None = None
    source_quote: str | None = None
    conflicting_quote: str | None = None
    status: FieldStatus = "found"

    @field_validator("field")
    @classmethod
    def normalize_field_name(cls, value: str) -> str:
        return value.strip().lower().replace(" ", "_")


class ExtractionResultSchema(BaseModel):
    """Structured extraction response from a text or transcript model."""

    fields: list[ExtractedFieldSchema]


class VisionExtractionSchema(BaseModel):
    """Single-call vision response containing verbatim text and extracted fields."""

    transcription: str = Field(..., min_length=1)
    fields: list[ExtractedFieldSchema]


class CriterionMatchResult(BaseModel):
    """Deterministic evaluation result for one patient against one criterion."""

    criterion_id: str
    criterion_type: CriterionType
    field: str
    outcome: MatchOutcome
    effect: CriterionEffect
    reason: str
    original_value: float | int | bool | str | None = None
    original_unit: str | None = None
    normalized_value: float | int | bool | str | None = None
    normalized_unit: str | None = None
    source_quote: str | None = None
    conflicting_quote: str | None = None
    quote_verified: bool | None = None


class PatientMessageSchema(BaseModel):
    """Plain-language patient follow-up message grounded in Unknown items only."""

    message_text: str = Field(..., min_length=1)
    referenced_unknown_fields: list[str] = Field(default_factory=list)


class OverrideLogEntry(BaseModel):
    """Audit record when a coordinator manually edits an extracted value."""

    field: str
    old_value: Any
    new_value: Any
    old_status: FieldStatus | None = None
    new_status: FieldStatus | None = None
    coordinator_name: str
    reason: str
    timestamp_utc: str

