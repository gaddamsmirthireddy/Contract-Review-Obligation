"""
tests/test_validation.py
────────────────────────
Phase 6 dedicated unit tests for deterministic schema, citation, and
policy checks in Validation Node (BRD §5.2, §7, §13).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.graph.nodes.validation import validation_node


def _valid_base_state():
    return {
        "clauses": [
            {
                "clause_id": "CL-001",
                "clause_type": "confidentiality",
                "source_text": "Keep secrets for 5 years.",
                "page": 1,
            }
        ],
        "deviations": [
            {
                "clause_id": "CL-001",
                "clause_type": "confidentiality",
                "status": "COMPLIANT",
                "description": "Matches playbook.",
                "contract_citation": "Keep secrets for 5 years.",
                "playbook_citation": "[1] Source: playbook.json, p.0, Score: 0.850",
            }
        ],
        "obligations": [
            {
                "obligation_id": "OBL-001",
                "clause_id": "CL-001",
                "party": "Acme Corp",
                "owner": "Legal",
                "due_date": "2027-01-01",
                "amount": "USD 10,000",
                "uncertain": False,
            }
        ],
        "node_history": [],
    }


class TestValidationNode:
    def test_valid_state_passes(self):
        res = validation_node(_valid_base_state())
        assert res["validation_status"] == "PASS"
        assert res["validation_errors"] == []
        assert res["workflow_status"] == "AWAITING_REVIEW"

    def test_empty_clauses_fails(self):
        state = _valid_base_state()
        state["clauses"] = []
        res = validation_node(state)
        assert res["validation_status"] == "FAIL"
        assert any("No clauses" in e for e in res["validation_errors"])

    def test_missing_contract_citation_fails(self):
        state = _valid_base_state()
        state["deviations"][0]["contract_citation"] = ""
        res = validation_node(state)
        assert res["validation_status"] == "FAIL"
        assert any("contract_citation" in e for e in res["validation_errors"])

    def test_missing_playbook_citation_fails_when_evidenced(self):
        state = _valid_base_state()
        state["deviations"][0]["playbook_citation"] = ""
        res = validation_node(state)
        assert res["validation_status"] == "FAIL"
        assert any("playbook_citation" in e for e in res["validation_errors"])

    def test_not_evidenced_allowed_without_playbook_citation(self):
        state = _valid_base_state()
        state["deviations"][0]["status"] = "NOT_EVIDENCED"
        state["deviations"][0]["playbook_citation"] = ""
        res = validation_node(state)
        assert res["validation_status"] == "PASS"

    def test_invalid_due_date_fails(self):
        state = _valid_base_state()
        state["obligations"][0]["due_date"] = "01/15/2027"
        res = validation_node(state)
        assert res["validation_status"] == "FAIL"
        assert any("due_date" in e for e in res["validation_errors"])

    def test_uncertain_due_date_and_amount_pass(self):
        state = _valid_base_state()
        state["obligations"][0]["due_date"] = "UNCERTAIN"
        state["obligations"][0]["amount"] = "UNCERTAIN"
        res = validation_node(state)
        assert res["validation_status"] == "PASS"

    def test_percentage_per_month_amount_passes(self):
        state = _valid_base_state()
        state["obligations"][0]["amount"] = "2% per month"
        res = validation_node(state)
        assert res["validation_status"] == "PASS"

    def test_invalid_amount_fails(self):
        state = _valid_base_state()
        state["obligations"][0]["amount"] = "ten thousand dollars"
        res = validation_node(state)
        assert res["validation_status"] == "FAIL"
        assert any("amount" in e for e in res["validation_errors"])

    def test_missing_party_fails(self):
        state = _valid_base_state()
        state["obligations"][0]["party"] = ""
        res = validation_node(state)
        assert res["validation_status"] == "FAIL"
        assert any("party" in e for e in res["validation_errors"])
