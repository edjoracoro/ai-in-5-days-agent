"""Automated evaluation suite executing against evals/golden_dataset.json."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.tools import (
    classify_service_incident_severity,
    execute_approved_incident_escalation,
    lookup_synthetic_ticket_history,
    query_synthetic_knowledge_base,
)

TOOL_REGISTRY = {
    "lookup_synthetic_ticket_history": lookup_synthetic_ticket_history,
    "classify_service_incident_severity": classify_service_incident_severity,
    "query_synthetic_knowledge_base": query_synthetic_knowledge_base,
    "execute_approved_incident_escalation": execute_approved_incident_escalation,
}

DATASET_PATH = Path(__file__).resolve().parent.parent / "evals" / "golden_dataset.json"
GOLDEN_CASES = json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[c["case_id"] for c in GOLDEN_CASES])
def test_golden_evaluation_case(case: dict) -> None:
    fn = TOOL_REGISTRY[case["tool"]]
    result = fn(**case["args"])
    assert result["status"] == case["expected_status"]

    for key, expected_val in case.get("expected_fields", {}).items():
        assert result[key] == expected_val

    if "expected_top_doc_id" in case:
        assert result["matches"], "Expected at least one knowledge base match"
        assert result["matches"][0]["id"] == case["expected_top_doc_id"]
