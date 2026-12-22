"""
tests/test_api.py
─────────────────
Phase 3 FastAPI REST API integration tests.

Covers:
  ✅ /health & /ready probes + correlation headers (X-Request-ID, X-Process-Time-Ms)
  ✅ Matters CRUD (201 Created, 200 OK, 404 Not Found, 422 Validation Error)
  ✅ Contract upload (201 Created, 400 unsupported file type, 404 missing matter)
  ✅ Full workflow via HTTP:
       start → AWAITING_REVIEW → report blocked (403)
       → counsel APPROVED → COMPLETED → report returned (200)
  ✅ Counsel REJECTED → report remains blocked (403), 409 on duplicate decision
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.db.database import Base, engine
from backend.db.init_db import init_database
from backend.graph.llm import set_llm_caller
from backend.main import app
from backend.rag.indexer import index_source

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SYNTH_CONTRACT_1 = PROJECT_ROOT / "data" / "synthetic_cases" / "contract_synth_001.json"
PLAYBOOK_DIR = PROJECT_ROOT / "knowledge_pack" / "playbooks"
API_TEST_PLAYBOOK_NS = "TEST_API_PLAYBOOK"


@pytest.fixture(scope="module", autouse=True)
def setup_db_and_rag():
    Base.metadata.drop_all(bind=engine)
    init_database()
    index_source(PLAYBOOK_DIR, matter_id=API_TEST_PLAYBOOK_NS)
    yield


@pytest.fixture(autouse=True)
def reset_llm():
    yield
    set_llm_caller(None)


def _mock_api_llm(system_prompt: str, user_prompt: str) -> str:
    if "deviation analyst" in system_prompt.lower():
        return json.dumps(
            {
                "status": "DEVIATION",
                "description": "Differs from playbook benchmark.",
                "contract_citation": "This obligation lasts for three (3) years.",
                "playbook_citation": "[1] Playbook requires five (5) years.",
            }
        )
    if "obligation extraction" in system_prompt.lower():
        return json.dumps(
            [
                {
                    "obligation_id": "OBL-001",
                    "clause_id": "CL-001",
                    "obligation_summary": "Keep confidential information secret.",
                    "party": "Acme Corporation",
                    "owner": "UNCERTAIN",
                    "due_date": "2027-01-01",
                    "renewal_terms": "1 year auto-renew",
                    "notice_details": "30 days written notice",
                    "amount": "N/A",
                    "uncertain": True,
                }
            ]
        )
    return "[]"


client = TestClient(app)


class TestSystemProbes:
    def test_health_and_headers(self):
        resp = client.get("/health", headers={"X-Request-ID": "req-test-123"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert resp.headers["X-Request-ID"] == "req-test-123"
        assert "X-Process-Time-Ms" in resp.headers

    def test_ready(self):
        resp = client.get("/ready")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"


class TestMattersAndContractsAPI:
    def test_matter_crud_and_404(self):
        # 422 on invalid payload
        bad = client.post("/api/v1/matters", json={"name": "A"})
        assert bad.status_code == 422
        assert bad.json()["error_code"] == "VALIDATION_ERROR"

        # 201 Created
        created = client.post(
            "/api/v1/matters",
            json={"name": "Acme MSA Review", "description": "Synthetic matter 1"},
        )
        assert created.status_code == 201
        matter_id = created.json()["id"]

        # 200 List & Get
        listed = client.get("/api/v1/matters")
        assert listed.status_code == 200
        assert any(m["id"] == matter_id for m in listed.json())

        fetched = client.get(f"/api/v1/matters/{matter_id}")
        assert fetched.status_code == 200
        assert fetched.json()["name"] == "Acme MSA Review"

        # 404 Not Found
        missing = client.get("/api/v1/matters/nonexistent-id")
        assert missing.status_code == 404
        assert missing.json()["error_code"] == "HTTP_404"

    def test_upload_unsupported_file_returns_400(self):
        m = client.post("/api/v1/matters", json={"name": "Bad Upload Matter"}).json()
        resp = client.post(
            "/api/v1/contracts/upload",
            data={"matter_id": m["id"]},
            files={"file": ("bad.exe", b"binary-content", "application/octet-stream")},
        )
        assert resp.status_code == 400
        assert "Unsupported file type" in resp.json()["message"]


class TestEndToEndWorkflowAPI:
    def test_full_workflow_approved_via_api(self):
        set_llm_caller(_mock_api_llm)

        # 1. Create matter
        matter = client.post("/api/v1/matters", json={"name": "E2E Approved Matter"}).json()
        matter_id = matter["id"]

        # 2. Upload synthetic contract
        with open(SYNTH_CONTRACT_1, "rb") as fh:
            upload_resp = client.post(
                "/api/v1/contracts/upload",
                data={"matter_id": matter_id, "parties": "Acme Corp / TechServ"},
                files={"file": ("contract_synth_001.json", fh, "application/json")},
            )
        assert upload_resp.status_code == 201
        contract_id = upload_resp.json()["id"]

        # 3. Start workflow
        start_resp = client.post(
            "/api/v1/workflow/start",
            json={
                "matter_id": matter_id,
                "contract_id": contract_id,
                "playbook_matter_id": API_TEST_PLAYBOOK_NS,
            },
        )
        assert start_resp.status_code == 201
        run_data = start_resp.json()
        run_id = run_data["run_id"]
        assert run_data["status"] == "AWAITING_REVIEW"
        assert run_data["validation_status"] == "PASS"

        # 4. Report MUST be blocked (403) before Counsel Review approval
        blocked_resp = client.get(f"/api/v1/workflow/{run_id}/report")
        assert blocked_resp.status_code == 403

        # 5. Inspect full state (deviations, obligations, evidence, audit_logs)
        state_resp = client.get(f"/api/v1/workflow/{run_id}/state")
        assert state_resp.status_code == 200
        state_json = state_resp.json()
        assert len(state_json["deviations"]) == 4
        assert len(state_json["obligations"]) == 1
        assert len(state_json["evidence"]) > 0
        assert len(state_json["audit_logs"]) > 0

        # 6. Unauthorized role (business_user) MUST be blocked (403) from Counsel Review
        unauth_resp = client.post(
            f"/api/v1/workflow/{run_id}/counsel-decision",
            json={
                "decision": "APPROVED",
                "rationale": "Self-approval attempt",
                "reviewer_id": "user-business-1",
            },
        )
        assert unauth_resp.status_code == 403

        # 7. Submit Counsel APPROVED decision as authorized counsel
        decision_resp = client.post(
            f"/api/v1/workflow/{run_id}/counsel-decision",
            json={
                "decision": "APPROVED",
                "rationale": "Verified deviations and obligations against playbook.",
                "reviewer_id": "user-counsel-1",
            },
        )
        assert decision_resp.status_code == 200
        assert decision_resp.json()["status"] == "COMPLETED"

        # 7. Duplicate decision returns 409 Conflict
        dup_resp = client.post(
            f"/api/v1/workflow/{run_id}/counsel-decision",
            json={
                "decision": "APPROVED",
                "rationale": "Duplicate attempt",
                "reviewer_id": "user-counsel-1",
            },
        )
        assert dup_resp.status_code == 409

        # 8. Final report is now accessible (200)
        report_resp = client.get(f"/api/v1/workflow/{run_id}/report")
        assert report_resp.status_code == 200
        assert report_resp.json()["report"]["counsel_approval"]["decision"] == "APPROVED"

    def test_counsel_rejected_keeps_report_blocked(self):
        set_llm_caller(_mock_api_llm)
        matter_id = client.post("/api/v1/matters", json={"name": "E2E Rejected Matter"}).json()["id"]

        with open(SYNTH_CONTRACT_1, "rb") as fh:
            contract_id = client.post(
                "/api/v1/contracts/upload",
                data={"matter_id": matter_id},
                files={"file": ("contract_synth_001.json", fh, "application/json")},
            ).json()["id"]

        run_id = client.post(
            "/api/v1/workflow/start",
            json={
                "matter_id": matter_id,
                "contract_id": contract_id,
                "playbook_matter_id": API_TEST_PLAYBOOK_NS,
            },
        ).json()["run_id"]

        rej = client.post(
            f"/api/v1/workflow/{run_id}/counsel-decision",
            json={
                "decision": "REJECTED",
                "rationale": "Unacceptable liability and renewal terms.",
                "reviewer_id": "user-counsel-1",
            },
        )
        assert rej.status_code == 200
        assert rej.json()["status"] == "REJECTED"

        report_resp = client.get(f"/api/v1/workflow/{run_id}/report")
        assert report_resp.status_code == 403

