"""Unit tests for Phase 4 token optimization: caching and compact JSON extraction."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.db import init_db
from backend.matching import evaluate_patient_against_criteria
from backend.nexus_client import NexusClient
from backend.schemas import CriterionSchema, ExtractionResultSchema


def test_sqlite_response_cache_avoids_duplicate_api_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "cache_test.db"
    init_db(db_file)
    monkeypatch.setenv("NEXUS_API_KEY", "test-key-not-real")
    monkeypatch.setenv("NEXUS_MODEL_EXTRACTION", "gemma-4-e2b")

    client = NexusClient(db_path=db_file)
    calls = {"count": 0}

    def fake_create(**_kwargs):
        calls["count"] += 1
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"fields":[{"field":"age","value":50,"unit":"years","source_quote":"50 years"}]}'
                    )
                )
            ],
            usage=SimpleNamespace(prompt_tokens=200, completion_tokens=30, total_tokens=230),
        )

    monkeypatch.setattr(client._client.chat.completions, "create", fake_create)

    res1, meta1 = client.extract_from_text("sys", "user text", ExtractionResultSchema, use_cache=True)
    res2, meta2 = client.extract_from_text("sys", "user text", ExtractionResultSchema, use_cache=True)

    assert calls["count"] == 1
    assert meta1["cached"] is False
    assert meta1["total_tokens"] == 230
    assert meta2["cached"] is True
    assert meta2["total_tokens"] == 0
    assert res1.fields[0].value == res2.fields[0].value == 50


def test_compact_schema_omitted_fields_still_evaluate_to_unknown() -> None:
    criteria = [
        CriterionSchema(
            id="C1",
            type="inclusion",
            field="age",
            operator="between",
            threshold=[40, 65],
            unit="years",
            source_quote="age 40-65",
        ),
        CriterionSchema(
            id="C2",
            type="inclusion",
            field="egfr",
            operator="gte",
            threshold=45,
            unit="mL/min/1.73m2",
            source_quote="eGFR >= 45",
        ),
    ]
    compact = ExtractionResultSchema.model_validate(
        {"fields": [{"field": "age", "value": 55, "unit": "years", "source_quote": "55 years old"}]}
    )
    results = evaluate_patient_against_criteria(
        criteria=criteria,
        extracted_fields=compact.fields,
        screening_date=date(2026, 12, 4),
        source_text="Patient is 55 years old.",
    )
    by_id = {r.criterion_id: r.outcome for r in results}
    assert by_id == {"C1": "met", "C2": "unknown"}

