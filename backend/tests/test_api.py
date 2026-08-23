from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
import hashlib
import json

from fastapi.testclient import TestClient

from app.database import get_database
from app.config import get_settings
from app.main import app
from app.models.agent import Agent, AgentStatus
from app.models.agent_interface import StandardAgentInput, StandardAgentOutput
from app.models.payment import PaymentStatus
from app.models.task import Task
from app.models.verification import RequirementResultStatus, VerificationStatus
from app.models.work_package import WorkPackage
from app.services.agent_matching import find_agents_by_capabilities
from app.services.requirements import get_requirement_provider
from app.services.verification_orchestrator import run_verification
from app.services.verifier import RequirementChecker
from app.services.verification_checkers import FunctionalQAChecker, QualityChecker, SecurityChecker
from app.services.payment_settlement import prepare_payment_settlement
from app.services.payments import authorize_payment


class FakeCursor:
    def __init__(self, documents: list[dict]):
        self._documents = documents

    def __aiter__(self) -> AsyncIterator[dict]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[dict]:
        for document in self._documents:
            yield document


class FakeCollection:
    def __init__(self):
        self.documents: list[dict] = []

    async def insert_one(self, document: dict):
        self.documents.append(document)

    async def update_one(self, query: dict, update: dict):
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                document.update(update.get("$set", {}))
                return

    async def find_one(self, query: dict, projection: dict | None = None):
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                return dict(document)
        return None

    def find(self, query: dict, projection: dict | None = None):
        documents = [
            dict(document)
            for document in self.documents
            if all(document.get(key) == value for key, value in query.items())
        ]
        return FakeCursor(documents)


class FakeDatabase:
    def __init__(self):
        self.developers = FakeCollection()
        self.clients = FakeCollection()
        self.users = FakeCollection()
        self.bids = FakeCollection()
        self.tasks = FakeCollection()
        self.agents = FakeCollection()
        self.work_packages = FakeCollection()
        self.verifications = FakeCollection()
        self.payments = FakeCollection()
        self.messages = FakeCollection()


fake_db = FakeDatabase()


async def override_get_database():
    yield fake_db


app.dependency_overrides[get_database] = override_get_database
client = TestClient(app)


class MockRequirementProvider:
    def __init__(self, response: str):
        self.response = response

    async def analyze(self, description: str) -> str:
        return self.response


def task_payload() -> dict:
    return {
        "title": "Build API endpoint",
        "description": "Create a clean endpoint for task submission.",
        "requirements": ["Use FastAPI"],
        "acceptance_criteria": ["Returns JSON"],
        "budget": 100,
        "deadline": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
        "client_id": "client-1",
    }


def agent_payload() -> dict:
    return {
        "name": "Backend Agent",
        "developer_id": "developer-1",
        "agent_type": "backend",
        "description": "Handles backend implementation tasks.",
        "capabilities": ["fastapi", "mongodb"],
        "input_schema": {
            "type": "object",
            "required": ["task_id", "requirements", "acceptance_criteria", "constraints"],
        },
        "output_schema": {
            "type": "object",
            "required": ["task_id", "agent_id", "status", "deliverables", "artifacts", "metadata"],
        },
        "endpoint": "https://example.com/agents/backend",
    }


def test_health_works():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_task_creation_works():
    response = client.post("/tasks", json=task_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Build API endpoint"
    assert body["task_id"]


def test_agent_creation_works():
    response = client.post("/agents", json=agent_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Backend Agent"
    assert body["developer_id"] == "developer-1"
    assert body["agent_id"]
    assert body["endpoint"] == "https://example.com/agents/backend"


def test_get_agent_works():
    created = client.post("/agents", json=agent_payload()).json()
    response = client.get(f"/agents/{created['agent_id']}")

    assert response.status_code == 200
    assert response.json()["agent_id"] == created["agent_id"]


def test_developer_onboarding_and_agent_registry_updates():
    developer = client.post(
        "/developers",
        json={"name": "Developer One", "email": "developer@example.com", "wallet_address": "ALGO-WALLET"},
    )
    assert developer.status_code == 201
    developer_body = developer.json()
    assert developer_body["developer_id"]
    assert client.get("/developers").status_code == 200

    agent = client.post("/agents", json={**agent_payload(), "developer_id": developer_body["developer_id"]}).json()
    updated = client.patch(
        f"/agents/{agent['agent_id']}",
        json={"version": "2.0.0", "capabilities": ["fastapi", "python"]},
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == "2.0.0"

    disabled = client.post(f"/agents/{agent['agent_id']}/disable")
    enabled = client.post(f"/agents/{agent['agent_id']}/enable")
    assert disabled.json()["status"] == "inactive"
    assert enabled.json()["status"] == "active"


def test_authentication_supports_developer_and_client_roles():
    developer = client.post(
        "/auth/register",
        json={
            "name": "Auth Developer",
            "email": "auth-developer@example.com",
            "password": "developer-password",
            "role": "DEVELOPER",
            "wallet_address": "ALGO-AUTH",
        },
    )
    client_user = client.post(
        "/auth/register",
        json={
            "name": "Auth Client",
            "email": "auth-client@example.com",
            "password": "client-password",
            "role": "CLIENT",
        },
    )
    assert developer.status_code == 201
    assert client_user.status_code == 201
    assert developer.json()["user"]["role"] == "DEVELOPER"
    assert client_user.json()["user"]["role"] == "CLIENT"
    assert client.post(
        "/auth/login",
        json={"email": "auth-client@example.com", "password": "wrong-password"},
    ).status_code == 401

    token = client_user.json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "auth-client@example.com"


def test_reputation_updates_after_verified_and_failed_jobs():
    agent = client.post("/agents", json=agent_payload()).json()
    verified_task = client.post(
        "/tasks",
        json={**task_payload(), "requirements": [], "acceptance_criteria": ["Required deliverable exists"]},
    ).json()
    failed_task = client.post(
        "/tasks",
        json={**task_payload(), "requirements": [], "acceptance_criteria": ["Required artifact exists"]},
    ).json()
    for task in (verified_task, failed_task):
        assert client.post(f"/tasks/{task['task_id']}/assign", json={"agent_id": agent["agent_id"]}).status_code == 200

    verified_work = client.post(
        f"/tasks/{verified_task['task_id']}/work",
        json={
            "task_id": verified_task["task_id"],
            "agent_id": agent["agent_id"],
            "deliverables": ["Source code"],
            "artifacts": ["app/services/requirements.py"],
            "metadata": {"commit": "verified"},
        },
    ).json()
    failed_work = client.post(
        f"/tasks/{failed_task['task_id']}/work",
        json={
            "task_id": failed_task["task_id"],
            "agent_id": agent["agent_id"],
            "deliverables": ["Source code"],
            "artifacts": ["missing-reputation-artifact.zip"],
            "metadata": {"commit": "failed"},
        },
    ).json()
    for task, work in ((verified_task, verified_work), (failed_task, failed_work)):
        response = client.post(
            "/verifications",
            json={
                "work_package": {
                    "work_id": work["work_id"],
                    "task_id": task["task_id"],
                    "agent_id": agent["agent_id"],
                    "deliverables": work["deliverables"],
                    "artifacts": work["artifacts"],
                    "metadata": work["metadata"],
                }
            },
        )
        assert response.status_code == 201

    reputation = client.get(f"/agents/{agent['agent_id']}/reputation")
    assert reputation.status_code == 200
    body = reputation.json()
    assert body["verified_jobs"] == 1
    assert body["successful_jobs"] == 1
    assert body["failed_jobs"] == 1
    assert body["success_rate"] == 50


def test_agent_capability_search_and_matching():
    agent = client.post("/agents", json=agent_payload()).json()
    search = client.get("/agents/search", params={"capability": "mongodb"})
    assert search.status_code == 200
    assert any(item["agent_id"] == agent["agent_id"] for item in search.json())

    matching = client.post(
        "/agents/match",
        json={"requirements": ["Build a FastAPI service with MongoDB"]},
    )
    assert matching.status_code == 200
    match = next(item for item in matching.json() if item["agent_id"] == agent["agent_id"])
    assert match["status"] == "matched"
    assert match["match_score"] == 100
    assert match["missing_capabilities"] == []


def test_verification_creation_works():
    task = client.post("/tasks", json=task_payload()).json()
    agent = client.post("/agents", json=agent_payload()).json()

    response = client.post(
        "/verifications",
        json={
            "work_package": {
                "task_id": task["task_id"],
                "agent_id": agent["agent_id"],
                "deliverables": ["Source code"],
                "artifacts": ["https://example.com/submission.zip"],
                "metadata": {"commit": "abc123"},
            }
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["verification_id"]
    assert body["task_id"] == task["task_id"]
    assert body["agent_id"] == agent["agent_id"]
    assert body["work_id"]
    assert body["status"] == "review"
    assert body["requirement_results"][0]["status"] == "unable_to_verify"
    assert body["evidence_hash"]
    assert body["final_status"] == "REVIEW"


def test_task_assignment_and_work_submission():
    agent = client.post("/agents", json=agent_payload()).json()
    task = client.post("/tasks", json={**task_payload(), "requirements": [], "acceptance_criteria": []}).json()

    assigned = client.post(f"/tasks/{task['task_id']}/assign", json={"agent_id": agent["agent_id"]})
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "assigned"

    submitted = client.post(
        f"/tasks/{task['task_id']}/work",
        json={
            "task_id": task["task_id"],
            "agent_id": agent["agent_id"],
            "deliverables": ["Source code"],
            "artifacts": ["app/services/requirements.py"],
            "metadata": {"commit": "lifecycle"},
        },
    )
    assert submitted.status_code == 201
    assert submitted.json()["work_id"]
    assert client.get(f"/tasks/{task['task_id']}").json()["status"] == "submitted"


def test_open_bidding_accepts_bid_into_task_assignment():
    agent = client.post("/agents", json=agent_payload()).json()
    task = client.post("/tasks", json={**task_payload(), "requirements": [], "acceptance_criteria": []}).json()
    bid = client.post(
        f"/tasks/{task['task_id']}/bids",
        json={
            "agent_id": agent["agent_id"],
            "amount": 75,
            "estimated_completion_time": "3 days",
            "proposal": "I can deliver the requested service.",
            "capabilities": ["fastapi", "mongodb"],
        },
    )
    assert bid.status_code == 201
    assert client.get(f"/tasks/{task['task_id']}/bids").json()[0]["bid_id"] == bid.json()["bid_id"]

    accepted = client.post(f"/tasks/{task['task_id']}/bids/{bid.json()['bid_id']}/accept")

    assert accepted.status_code == 200
    assert accepted.json()["assigned_agent_id"] == agent["agent_id"]
    assert accepted.json()["status"] == "assigned"


def test_complete_task_lifecycle_verification_then_payment():
    agent = client.post("/agents", json=agent_payload()).json()
    task = client.post(
        "/tasks",
        json={**task_payload(), "requirements": [], "acceptance_criteria": ["Required deliverable exists"]},
    ).json()
    assert client.post(f"/tasks/{task['task_id']}/assign", json={"agent_id": agent["agent_id"]}).status_code == 200
    work = client.post(
        f"/tasks/{task['task_id']}/work",
        json={
            "task_id": task["task_id"],
            "agent_id": agent["agent_id"],
            "deliverables": ["Source code"],
            "artifacts": ["app/services/requirements.py"],
            "metadata": {"commit": "end-to-end"},
        },
    ).json()

    verification = client.post(
        "/verifications",
        json={
            "work_package": {
                "work_id": work["work_id"],
                "task_id": task["task_id"],
                "agent_id": agent["agent_id"],
                "deliverables": work["deliverables"],
                "artifacts": work["artifacts"],
                "metadata": work["metadata"],
            }
        },
    )
    assert verification.status_code == 201
    verification_body = verification.json()
    assert verification_body["final_status"] == "VERIFIED"
    assert client.get(f"/tasks/{task['task_id']}").json()["status"] == "verified"

    payment = client.post("/payments/authorize", json=payment_payload(task, verification_body))
    assert payment.status_code == 201
    assert payment.json()["status"] == "AUTHORIZED"


def test_verification_retrieval_works():
    task = client.post("/tasks", json=task_payload()).json()
    agent = client.post("/agents", json=agent_payload()).json()
    created = client.post(
        "/verifications",
        json={
            "work_package": {
                "task_id": task["task_id"],
                "agent_id": agent["agent_id"],
                "deliverables": ["Working service"],
                "artifacts": ["https://example.com/service.zip"],
                "metadata": {},
            }
        },
    ).json()

    response = client.get(f"/verifications/{created['verification_id']}")

    assert response.status_code == 200
    assert response.json()["verification_id"] == created["verification_id"]


def test_work_package_model_validates_submission():
    work_package = WorkPackage(
        task_id="task-1",
        agent_id="agent-1",
        deliverables=["Source code"],
        artifacts=["https://example.com/artifact.zip"],
        metadata={"commit": "abc123"},
    )

    assert work_package.work_id
    assert work_package.status == "submitted"


def verification_task(criteria: list[str]) -> Task:
    return Task(
        task_id="task-verification",
        title="Verification task",
        description="A deterministic verification test task.",
        requirements=["Submit work"],
        acceptance_criteria=criteria,
        budget=100,
        deadline=datetime.now(timezone.utc) + timedelta(days=1),
        client_id="client-1",
    )


def verification_work_package(artifact: str = "app/services/requirements.py", metadata: dict | None = None) -> WorkPackage:
    return WorkPackage(
        task_id="task-verification",
        agent_id="agent-verification",
        deliverables=["Source code"],
        artifacts=[artifact],
        metadata=metadata if metadata is not None else {"commit": "abc123"},
    )


def test_verification_all_requirements_pass():
    result = run_verification(
        verification_task(["Required deliverable exists", "Expected .py file"]),
        [],
        verification_task(["Required deliverable exists", "Expected .py file"]).acceptance_criteria,
        verification_work_package(),
    )

    assert result.status == VerificationStatus.verified
    assert result.final_status == "VERIFIED"
    assert result.passed_count == 6
    assert result.passed_checks == 6
    assert result.failed_count == 0
    assert result.score == 100


def test_verification_mandatory_requirement_fails():
    result = run_verification(
        verification_task(["Mandatory: Required artifact exists"]),
        [],
        ["Mandatory: Required artifact exists"],
        verification_work_package(artifact="missing-artifact.zip"),
    )

    assert result.status == VerificationStatus.failed
    assert result.final_status == "FAILED"
    assert result.failed_count >= 1
    assert result.failure_reasons
    assert result.requirement_results[0].mandatory is True


def test_verification_marks_subjective_criterion_unable_to_verify():
    result = run_verification(
        verification_task(["Homepage looks polished"]),
        [],
        ["Homepage looks polished"],
        verification_work_package(),
    )

    assert result.status == VerificationStatus.review
    assert result.final_status == "REVIEW"
    assert result.unable_to_verify_count == 2
    assert result.unresolved_results
    assert result.requirement_results[0].status == RequirementResultStatus.unable_to_verify


def test_verification_missing_artifact_fails():
    result = run_verification(
        verification_task(["Required artifact exists"]),
        [],
        ["Required artifact exists"],
        verification_work_package(artifact="does-not-exist.zip"),
    )

    assert result.requirement_results[0].status == RequirementResultStatus.failed
    assert "missing" in (result.requirement_results[0].reason or "")


def test_verification_score_and_evidence_hash_are_generated():
    result = run_verification(
        verification_task(["Required deliverable exists", "Homepage loads"]),
        [],
        ["Required deliverable exists", "Homepage loads"],
        verification_work_package(),
    )

    assert result.score == 83.33
    assert len(result.evidence_hash or "") == 64
    assert result.evidence_package["verification_id"] == result.verification_id
    assert len(result.evidence_package["results"]) == 4
    serialized = json.dumps(result.evidence_package, sort_keys=True, separators=(",", ":"))
    assert result.evidence_hash == hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def test_requirement_checker_returns_structured_results():
    work_package = verification_work_package()
    results = RequirementChecker().check(
        verification_task(["Required deliverable exists"]),
        [],
        ["Required deliverable exists"],
        work_package,
    )

    assert results[0].status == RequirementResultStatus.passed
    assert results[0].evidence
    assert results[0].reason


def test_functional_qa_checker_reports_missing_artifact():
    results = FunctionalQAChecker().check(
        verification_task([]),
        [],
        [],
        verification_work_package(artifact="missing-functional-artifact.zip"),
    )

    assert results[0].status == RequirementResultStatus.failed
    assert "missing" in results[0].evidence.lower()


def test_quality_checker_checks_submission_completeness():
    work_package = WorkPackage(
        task_id="task-verification",
        agent_id="agent-verification",
        deliverables=[],
        artifacts=[],
        metadata={},
    )
    results = QualityChecker().check(verification_task([]), [], [], work_package)

    assert results[0].status == RequirementResultStatus.failed
    assert results[1].status == RequirementResultStatus.unable_to_verify


def test_security_checker_flags_obvious_secret(tmp_path):
    secret_file = tmp_path / "settings.py"
    secret_file.write_text('API_KEY = "sk-test-secret-value-123456"', encoding="utf-8")
    results = SecurityChecker().check(
        verification_task([]),
        [],
        [],
        verification_work_package(artifact=str(secret_file)),
    )

    assert results[0].status == RequirementResultStatus.failed
    assert results[0].critical is True


def test_orchestrator_preserves_all_checker_results_and_security_failure():
    result = run_verification(
        verification_task(["Required deliverable exists"]),
        [],
        ["Required deliverable exists"],
        verification_work_package(),
    )

    assert [item.checker for item in result.checker_results] == [
        "requirement",
        "functional_qa",
        "quality",
        "security",
    ]
    assert result.status == VerificationStatus.verified
    assert result.checker_results[0].results[0].status == RequirementResultStatus.passed


def test_resubmission_preserves_failed_verification():
    task_response = client.post(
        "/tasks",
        json={**task_payload(), "requirements": [], "acceptance_criteria": ["Required artifact exists"]},
    )
    agent = client.post("/agents", json=agent_payload()).json()
    original = client.post(
        "/verifications",
        json={
            "work_package": {
                "task_id": task_response.json()["task_id"],
                "agent_id": agent["agent_id"],
                "deliverables": ["Source code"],
                "artifacts": ["missing.zip"],
                "metadata": {"commit": "bad"},
            }
        },
    ).json()

    assert original["final_status"] == "FAILED"
    resubmitted = client.post(
        f"/verifications/{original['verification_id']}/resubmit",
        json={
            "work_package": {
                "task_id": task_response.json()["task_id"],
                "agent_id": agent["agent_id"],
                "deliverables": ["Source code"],
                "artifacts": ["app/services/requirements.py"],
                "metadata": {"commit": "fixed"},
            }
        },
    )

    assert resubmitted.status_code == 201
    body = resubmitted.json()
    assert body["verification_id"] != original["verification_id"]
    assert body["resubmission_of"] == original["verification_id"]
    assert body["revision_number"] == 1
    assert body["evidence_package"]["resubmission_of"] == original["verification_id"]
    assert len(fake_db.verifications.documents) >= 2


def create_payment_verification(acceptance_criteria: list[str], artifact: str = "app/services/requirements.py") -> tuple[dict, dict, dict]:
    task = client.post(
        "/tasks",
        json={**task_payload(), "requirements": [], "acceptance_criteria": acceptance_criteria},
    ).json()
    agent = client.post("/agents", json=agent_payload()).json()
    verification = client.post(
        "/verifications",
        json={
            "work_package": {
                "task_id": task["task_id"],
                "agent_id": agent["agent_id"],
                "deliverables": ["Source code"],
                "artifacts": [artifact],
                "metadata": {"commit": "abc123"},
            }
        },
    ).json()
    return task, agent, verification


def payment_payload(task: dict, verification: dict) -> dict:
    return {
        "task_id": task["task_id"],
        "verification_id": verification["verification_id"],
        "amount": 1.5,
        "currency": "ALGO",
    }


def test_verified_verification_authorizes_payment():
    task, _, verification = create_payment_verification(["Required deliverable exists"])
    assert verification["final_status"] == "VERIFIED"

    response = client.post("/payments/authorize", json=payment_payload(task, verification))

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == PaymentStatus.authorized
    assert body["client_id"] == task["client_id"]
    assert body["transaction_id"] is None
    assert body["x402_requirement"]["available"] is False


def test_failed_verification_rejects_payment():
    task, _, verification = create_payment_verification(["Required artifact exists"], artifact="missing-payment-artifact.zip")
    assert verification["final_status"] == "FAILED"

    response = client.post("/payments/authorize", json=payment_payload(task, verification))

    assert response.status_code == 400


def test_review_verification_rejects_payment():
    task, _, verification = create_payment_verification(["Homepage loads"], artifact="https://example.com/site.zip")
    assert verification["final_status"] == "REVIEW"

    response = client.post("/payments/authorize", json=payment_payload(task, verification))

    assert response.status_code == 400


def test_wrong_task_verification_combination_is_rejected():
    task, _, verification = create_payment_verification(["Required deliverable exists"])
    other_task = client.post("/tasks", json={**task_payload(), "requirements": [], "acceptance_criteria": []}).json()

    response = client.post("/payments/authorize", json=payment_payload(other_task, verification))

    assert response.status_code == 400


def test_duplicate_payment_is_rejected():
    task, _, verification = create_payment_verification(["Required deliverable exists"])
    payload = payment_payload(task, verification)
    first = client.post("/payments/authorize", json=payload)
    second = client.post("/payments/authorize", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_payment_status_retrieval():
    task, _, verification = create_payment_verification(["Required deliverable exists"])
    created = client.post("/payments/authorize", json=payment_payload(task, verification)).json()

    response = client.get(f"/payments/{created['payment_id']}")

    assert response.status_code == 200
    assert response.json()["payment_id"] == created["payment_id"]
    assert response.json()["transaction_id"] is None


def test_algorand_settlement_prepares_without_broadcast(monkeypatch):
    calls: list[dict] = []

    def fake_prepare_algo_transaction(receiver: str, amount_microalgos: int, note: str | None = None) -> dict:
        calls.append({"receiver": receiver, "amount_microalgos": amount_microalgos, "note": note})
        return {"receiver": receiver, "amount_microalgos": amount_microalgos, "note": note}

    monkeypatch.setattr("app.services.payment_settlement.prepare_algo_transaction", fake_prepare_algo_transaction)
    task, _, verification = create_payment_verification(["Required deliverable exists"])
    payment_response = client.post("/payments/authorize", json=payment_payload(task, verification))
    payment = payment_response.json()

    from app.models.payment import Payment
    prepared = prepare_payment_settlement(Payment(**payment), "ALGO-RECEIVER")

    assert prepared["amount_microalgos"] == 1_500_000
    assert calls == [{"receiver": "ALGO-RECEIVER", "amount_microalgos": 1_500_000, "note": f"Payment {payment['payment_id']}"}]


def test_algorand_service_prepares_transaction_without_sending(monkeypatch):
    from algosdk import account
    from algosdk.transaction import SuggestedParams
    from app.services.algorand import prepare_algo_transaction

    private_key, sender = account.generate_account()
    _, receiver = account.generate_account()
    params = SuggestedParams(1000, 1, 100, b"0" * 32, flat_fee=True)

    class FakeAlgodClient:
        def suggested_params(self):
            return params

        def send_transaction(self, signed_transaction):
            raise AssertionError("Transaction must not be broadcast during preparation")

    monkeypatch.setattr("app.services.algorand.get_algod_client", lambda: FakeAlgodClient())
    monkeypatch.setattr("app.services.algorand.get_creator_account", lambda: (private_key, sender))

    prepared = prepare_algo_transaction(receiver, 2_000_000, "payment-test")

    assert prepared["sender"] == sender
    assert prepared["receiver"] == receiver
    assert prepared["amount_microalgos"] == 2_000_000


def test_requirement_analysis_works():
    app.dependency_overrides[get_requirement_provider] = lambda: MockRequirementProvider(
        """
        {
            "summary": "Build a responsive AI startup landing page",
            "functional_requirements": ["Hero section", "Pricing section", "Contact form"],
            "technical_requirements": ["Responsive design"],
            "deliverables": ["Source code", "Working website"],
            "constraints": ["Dark theme"],
            "acceptance_criteria": ["Homepage loads successfully"],
            "verification_plan": ["Check homepage loads"]
        }
        """
    )

    response = client.post(
        "/requirements/analyze",
        json={"description": "Build a responsive landing page for an AI startup."},
    )

    assert response.status_code == 200
    body = response.json()["task_specification"]
    assert set(body) == {
        "summary",
        "functional_requirements",
        "technical_requirements",
        "deliverables",
        "constraints",
        "acceptance_criteria",
        "verification_plan",
    }
    assert body["summary"] == "Build a responsive AI startup landing page"


def test_requirement_analysis_accepts_wrapped_structured_response():
    app.dependency_overrides[get_requirement_provider] = lambda: MockRequirementProvider(
        """
        {
            "task_specification": {
                "summary": "Create portfolio site",
                "functional_requirements": ["Project gallery"],
                "technical_requirements": ["Mobile responsive"],
                "deliverables": ["Source code"],
                "constraints": ["Use static pages"],
                "acceptance_criteria": ["Gallery is visible"],
                "verification_plan": ["Inspect project gallery"]
            }
        }
        """
    )

    response = client.post(
        "/requirements/analyze",
        json={"description": "Create a responsive portfolio site."},
    )

    assert response.status_code == 200
    assert response.json()["task_specification"]["summary"] == "Create portfolio site"


def test_requirement_analysis_rejects_empty_input():
    response = client.post("/requirements/analyze", json={"description": ""})
    assert response.status_code == 422


def test_requirement_analysis_handles_malformed_ai_response():
    app.dependency_overrides[get_requirement_provider] = lambda: MockRequirementProvider(
        '{"summary": "Missing required fields"}'
    )

    response = client.post(
        "/requirements/analyze",
        json={"description": "Build a landing page."},
    )

    assert response.status_code == 502
    assert "malformed" in response.json()["detail"]


def test_standard_agent_interface_models_validate():
    agent_input = StandardAgentInput(
        task_id="task-1",
        requirements=["Build landing page"],
        acceptance_criteria=["Page loads"],
        constraints=["Dark theme"],
    )
    agent_output = StandardAgentOutput(
        task_id=agent_input.task_id,
        agent_id="agent-1",
        status="completed",
        deliverables=["Source code"],
        artifacts=["https://example.com/artifact.zip"],
        metadata={},
    )

    assert agent_output.task_id == "task-1"
    assert agent_output.status == "completed"


def test_agent_capability_matching_returns_active_matches():
    matching_agent = Agent(
        name="Web Agent",
        developer_id="developer-1",
        agent_type="web",
        description="Builds websites.",
        capabilities=["responsive-design", "html", "css"],
        input_schema={},
        output_schema={},
        endpoint="https://example.com/web-agent",
    )
    inactive_agent = Agent(
        name="Inactive Agent",
        developer_id="developer-2",
        agent_type="web",
        description="Unavailable.",
        capabilities=["responsive-design", "html", "css"],
        input_schema={},
        output_schema={},
        endpoint="https://example.com/inactive-agent",
        status=AgentStatus.inactive,
    )

    matches = find_agents_by_capabilities(
        [matching_agent, inactive_agent],
        ["HTML", "responsive-design"],
    )

    assert matches == [matching_agent]


def webforge_agent_payload() -> dict:
    return {
        "agent_name": "WebForge Agent",
        "description": "Builds frontend applications and landing pages.",
        "category": "Web Development",
        "capabilities": ["Landing Pages", "HTML", "CSS", "Frontend Development"],
        "input_types": ["structured_task"],
        "output_types": ["source_code", "zip", "evidence"],
        "endpoint": "http://localhost:8080",
        "version": "1.0.0",
        "wallet_address": "TICMXPWYLCWHAVXOLXUST53ZACCUJVGI2QR6N3LYSKQBJPSXL25OS6MHWA",
        "developer_id": "webforge-developer",
        "developer_name": "WebForge Developer",
        "developer_email": "developer@example.com",
        "pricing": {"currency": "ALGO", "amount": "0.01"},
        "payment_config": {"token": "ALGO", "network": "algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI="},
    }


def integration_task_payload(budget: float = 25) -> dict:
    return {
        "client_agent_id": "client-agent-001",
        "title": "Build a modern landing page for an AI startup",
        "description": "Create a responsive landing page with real HTML/CSS/JS deliverables.",
        "requirements": ["Required deliverable exists"],
        "acceptance_criteria": ["Required deliverable exists", "Expected .html file"],
        "budget": budget,
        "deadline": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
    }


def test_integration_contract_happy_path_verification_payment_and_task_id(monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "mock")
    get_settings.cache_clear()
    delivered: list[dict] = []

    async def fake_deliver(task, agent):
        delivered.append({"task_id": task.task_id, "agent_id": agent.agent_id})
        return {"delivery": {"task_id": task.task_id}, "acceptance": {"status": "ACCEPTED"}}

    monkeypatch.setattr("app.routes.integration.deliver_job_to_webforge", fake_deliver)

    registered = client.post("/api/agents/register", json=webforge_agent_payload())
    assert registered.status_code == 201
    assert registered.json()["agent_id"] == "webforge_001"

    task_response = client.post("/api/v1/tasks", json=integration_task_payload())
    assert task_response.status_code == 201
    task = task_response.json()
    assert task["task_id"]
    assert task["client_id"] == "client-agent-001"
    assert task["assigned_agent_id"] is None
    assert task["matched_agent_id"] == "webforge_001"
    assert task["status"] == "awaiting_client_approval"
    assert delivered == []

    approved = client.post(f"/api/v1/tasks/{task['task_id']}/approve")
    assert approved.status_code == 200
    payment = client.post(
        f"/api/v1/tasks/{task['task_id']}/payment",
        json={"amount": 25, "currency": "USD", "token": "MOCK_USDC"},
    )
    assert payment.status_code == 200
    assert payment.json()["status"] == "PAYMENT_HELD"
    assert delivered == [{"task_id": task["task_id"], "agent_id": "webforge_001"}]

    fetched = client.get(f"/api/v1/tasks/{task['task_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["task_id"] == task["task_id"]

    submission = client.post(
        f"/api/agents/webforge_001/jobs/{task['task_id']}/submissions",
        json={
            "work_package": {
                "task_id": task["task_id"],
                "version": 1,
                "summary": "Implemented landing page",
                "deliverables": [{"name": "index.html", "type": "file", "path": "index.html"}],
                "artifacts": [{"name": "requirements.py", "type": "file", "path": "app/services/requirements.py"}],
                "metadata": {"build_status": "PASSED"},
            }
        },
    )
    assert submission.status_code == 201
    assert submission.json()["status"] == "VERIFIED"

    verification = client.get(f"/api/v1/tasks/{task['task_id']}/verification")
    assert verification.status_code == 200
    assert verification.json()["status"] == "VERIFIED"

    deliverables = client.get(f"/api/v1/tasks/{task['task_id']}/deliverables")
    assert deliverables.status_code == 200
    assert "index.html" in deliverables.json()["deliverables"]

    accepted = client.post(f"/api/v1/tasks/{task['task_id']}/accept")
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    settled = client.post(f"/api/v1/tasks/{task['task_id']}/settle")
    assert settled.status_code == 200
    assert settled.json()["status"] == "SETTLED"
    assert client.get(f"/api/v1/tasks/{task['task_id']}").json()["status"] == "settled"
    get_settings.cache_clear()


def test_integration_messages_round_trip_through_proofrail(monkeypatch):
    async def fake_deliver(task, agent):
        return {"delivery": {"task_id": task.task_id}, "acceptance": {"status": "ACCEPTED"}}

    monkeypatch.setattr("app.routes.integration.deliver_job_to_webforge", fake_deliver)
    client.post("/api/agents/register", json=webforge_agent_payload())
    task = client.post("/api/v1/tasks", json=integration_task_payload()).json()

    question = client.post(
        f"/api/agents/webforge_001/jobs/{task['task_id']}/messages",
        json={
            "sender_agent_id": "webforge_001",
            "recipient_agent_id": "client-agent-001",
            "message_type": "question",
            "content": "Should the landing page use a dark theme?",
        },
    )
    assert question.status_code == 200

    response = client.post(
        f"/api/v1/tasks/{task['task_id']}/messages",
        json={
            "sender_agent_id": "client-agent-001",
            "recipient_agent_id": "webforge_001",
            "type": "clarification",
            "content": "Use a clean light theme.",
        },
    )
    assert response.status_code == 201

    messages = client.get(f"/api/v1/tasks/{task['task_id']}/messages")
    assert messages.status_code == 200
    contents = [item["content"] for item in messages.json()["messages"]]
    assert "Should the landing page use a dark theme?" in contents
    assert "Use a clean light theme." in contents


def test_integration_revision_required_after_failed_verification(monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "mock")
    get_settings.cache_clear()
    async def fake_deliver(task, agent):
        return {"delivery": {"task_id": task.task_id}, "acceptance": {"status": "ACCEPTED"}}

    monkeypatch.setattr("app.routes.integration.deliver_job_to_webforge", fake_deliver)
    client.post("/api/agents/register", json=webforge_agent_payload())
    payload = integration_task_payload()
    payload["acceptance_criteria"] = ["Required artifact exists"]
    task = client.post("/api/v1/tasks", json=payload).json()

    assert client.post(f"/api/v1/tasks/{task['task_id']}/approve").status_code == 200
    payment = client.post(
        f"/api/v1/tasks/{task['task_id']}/payment",
        json={"amount": 25, "currency": "USD", "token": "MOCK_USDC"},
    )
    assert payment.status_code == 200
    assert payment.json()["status"] == "PAYMENT_HELD"

    submission = client.post(
        f"/api/agents/webforge_001/jobs/{task['task_id']}/submissions",
        json={
            "work_package": {
                "task_id": task["task_id"],
                "version": 1,
                "summary": "Incomplete landing page",
                "deliverables": ["index.html"],
                "artifacts": ["missing.zip"],
                "metadata": {},
            }
        },
    )
    assert submission.status_code == 201
    assert submission.json()["status"] == "FAILED"
    assert client.get(f"/api/v1/tasks/{task['task_id']}").json()["status"] == "revision_required"


def test_integration_requirement_agent_and_matcher_produce_approval_proposal(monkeypatch):
    monkeypatch.setenv("REQUIREMENT_AGENT_PROVIDER", "mock")
    get_settings.cache_clear()
    client.post("/api/agents/register", json=webforge_agent_payload())
    response = client.post(
        "/api/v1/tasks",
        json={
            "client_agent_id": "client-agent-001",
            "title": "NovaLabs landing page",
            "description": "Build a responsive landing page for NovaLabs.",
            "budget": 25,
            "deadline": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "awaiting_client_approval"
    assert body["requirements"]
    assert body["matched_agent_id"] == "webforge_001"
    assert body["assigned_agent_id"] is None


def test_integration_state_machine_blocks_invalid_transitions_and_completes(monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "mock")
    get_settings.cache_clear()
    delivered: list[str] = []

    async def fake_deliver(task, agent):
        delivered.append(task.task_id)
        return {"delivery": {"task_id": task.task_id}, "acceptance": {"status": "ACCEPTED"}}

    monkeypatch.setattr("app.routes.integration.deliver_job_to_webforge", fake_deliver)
    client.post("/api/agents/register", json=webforge_agent_payload())
    task = client.post("/api/v1/tasks", json=integration_task_payload()).json()
    task_id = task["task_id"]

    assert client.get(f"/api/v1/tasks/{task_id}/payment-requirements").status_code == 409
    assert client.post(f"/tasks/{task_id}/assign", json={"agent_id": "webforge_001"}).status_code == 409
    assert client.post(f"/api/v1/tasks/{task_id}/accept").status_code == 409
    assert client.post(f"/api/v1/tasks/{task_id}/settle").status_code == 409
    assert client.post(
        f"/api/agents/webforge_001/jobs/{task_id}/submissions",
        json={"work_package": {"task_id": task_id, "deliverables": ["index.html"], "artifacts": [], "metadata": {}}},
    ).status_code == 409

    assert client.post(f"/api/v1/tasks/{task_id}/approve").status_code == 200
    held = client.post(
        f"/api/v1/tasks/{task_id}/payment",
        json={"amount": 25, "currency": "USD", "token": "MOCK_USDC"},
    )
    assert held.status_code == 200
    assert held.json()["status"] == "PAYMENT_HELD"
    assert delivered == [task_id]
    payment_id = held.json()["payment"]["payment_id"]

    assert client.post(f"/api/v1/tasks/{task_id}/settle").status_code == 409
    assert client.post(f"/api/v1/tasks/{task_id}/accept").status_code == 409

    failed = client.post(
        f"/api/agents/webforge_001/jobs/{task_id}/submissions",
        json={"work_package": {"task_id": task_id, "version": 1, "deliverables": ["index.html"], "artifacts": ["missing.zip"], "metadata": {}}},
    )
    assert failed.status_code == 201
    assert failed.json()["status"] == "FAILED"
    assert client.post(f"/api/v1/tasks/{task_id}/accept").status_code == 409
    assert client.post(f"/api/v1/tasks/{task_id}/settle").status_code == 409

    revised = client.post(
        f"/api/agents/webforge_001/jobs/{task_id}/revisions",
        json={"work_package": {"task_id": task_id, "version": 2, "deliverables": ["index.html"], "artifacts": ["app/services/requirements.py"], "metadata": {}}},
    )
    assert revised.status_code == 201
    assert revised.json()["status"] == "VERIFIED"
    assert client.post(f"/api/v1/tasks/{task_id}/accept").status_code == 200
    payment_document = next(item for item in fake_db.payments.documents if item["payment_id"] == payment_id)
    payment_document["developer_address"] = "incorrect-recipient"
    monkeypatch.setenv("PAYMENT_MODE", "real")
    get_settings.cache_clear()
    assert client.post(f"/payments/{payment_id}/release").status_code == 409
    monkeypatch.setenv("PAYMENT_MODE", "mock")
    get_settings.cache_clear()
    payment_document["developer_address"] = payment_document["recipient"]
    settled = client.post(f"/api/v1/tasks/{task_id}/settle")
    assert settled.status_code == 200
    assert settled.json()["status"] == "SETTLED"
    assert client.post(f"/api/v1/tasks/{task_id}/settle").status_code == 409
    assert client.get(f"/payments/{payment_id}").json()["status"] == "RELEASED"
    history = client.get(f"/api/v1/tasks/{task_id}").json()["lifecycle_history"]
    expected = [
        "requirements_ready", "matched", "awaiting_client_approval", "payment_held",
        "assigned", "in_progress", "submitted", "verifying", "revision_required",
        "submitted", "verifying", "verified", "accepted", "settled",
    ]
    assert all(state in history for state in expected)
    print("E2E state sequence: " + " -> ".join(history))
