from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from app.config import get_settings
from app.database import get_database
from app.models.agent import Agent, AgentStatus
from app.models.payment import Payment, PaymentStatus
from app.models.task import Task, TaskStatus
from app.models.verification import Verification
from app.models.work_package import WorkPackage, WorkPackageCreate
from app.services.reputation import refresh_agent_reputation
from app.services.payments import create_payment_requirement
from app.services.agent_matching import match_agents_by_capabilities, required_capabilities_from_requirements
from app.services.requirements import RequirementAgentError, get_requirement_provider, parse_task_specification
from app.services.x402 import RealX402Service, X402PaymentError
from app.services.verification_orchestrator import run_verification
from app.services.webforge_delivery import deliver_job_to_webforge


router = APIRouter(tags=["integration"])


class ClientRegistration(BaseModel):
    client_id: str = Field(default="client-agent-001")
    agent_name: str = Field(default="ProofRail Client Agent")
    wallet_address: str = Field(default="")
    proofrail_endpoint: str = Field(default="")
    x402_config: dict[str, Any] = Field(default_factory=dict)


class DeveloperAgentRegistration(BaseModel):
    agent_id: str | None = None
    agent_name: str | None = None
    name: str | None = None
    description: str = "WebForge developer agent"
    category: str = "Web Development"
    capabilities: list[str] = Field(default_factory=list)
    input_types: list[str] = Field(default_factory=list)
    output_types: list[str] = Field(default_factory=list)
    endpoint: str
    version: str = "1.0.0"
    wallet_address: str = ""
    developer_id: str = ""
    developer_name: str = ""
    developer_email: str = ""
    pricing: dict[str, Any] = Field(default_factory=dict)
    payment_config: dict[str, Any] = Field(default_factory=dict)


class IntegrationTaskCreate(BaseModel):
    title: str
    description: str
    requirements: list[str] | dict[str, Any] | None = None
    acceptance_criteria: list[str] = Field(default_factory=list)
    budget: float = 25
    deadline: datetime | None = None
    client_id: str = "client-agent-001"
    client_agent_id: str | None = None


class MessagePayload(BaseModel):
    message_id: str | None = None
    task_id: str | None = None
    sender_agent_id: str
    recipient_agent_id: str
    type: str | None = None
    message_type: str | None = None
    content: str
    created_at: datetime | None = None
    timestamp: datetime | None = None


class StatusPayload(BaseModel):
    status: str
    reason: str | None = None


class PaymentPayload(BaseModel):
    payment_id: str | None = None
    task_id: str | None = None
    transaction_id: str | None = None
    demo: bool = True
    amount: float | None = None
    currency: str | None = None
    network: str | None = None
    token: str | None = None
    recipient: str | None = None
    payment_payload: dict[str, Any] | None = None


def _normalize_requirements(value: list[str] | dict[str, Any]) -> tuple[list[str], list[str]]:
    if isinstance(value, list):
        return [str(item) for item in value], []
    requirements: list[str] = []
    acceptance: list[str] = []
    for key in ("functional_requirements", "technical_requirements", "constraints", "deliverables"):
        items = value.get(key) or []
        requirements.extend(str(item) for item in items)
    acceptance.extend(str(item) for item in value.get("acceptance_criteria") or [])
    return requirements, acceptance


async def _requirements_from_agent(description: str) -> tuple[list[str], list[str], dict[str, Any]]:
    try:
        raw = await get_requirement_provider().analyze(description)
        specification = parse_task_specification(raw)
    except RequirementAgentError as exc:
        raise HTTPException(status_code=502, detail=f"Requirement Agent failed: {exc}") from exc
    requirements = [
        *specification.functional_requirements,
        *specification.technical_requirements,
        *specification.constraints,
        *specification.deliverables,
    ]
    return requirements, specification.acceptance_criteria, specification.model_dump(mode="json")


def _artifact_names(items: list[Any]) -> list[str]:
    names: list[str] = []
    for item in items:
        if isinstance(item, dict):
            names.append(str(item.get("path") or item.get("name") or item))
        else:
            names.append(str(item))
    return names


def _artifact_paths_for_verification(items: list[Any], task_id: str) -> list[str]:
    settings = get_settings()
    workspace_root = Path(settings.webforge_workspace_root)
    paths: list[str] = []
    for name in _artifact_names(items):
        normalized = name.replace("\\", "/")
        if normalized.startswith("workspace/"):
            candidate = workspace_root / task_id / normalized.removeprefix("workspace/")
        else:
            candidate = Path(name)
        if candidate.is_file():
            paths.append(str(candidate))
    return paths


def _verification_result(verification: Verification | None, work: WorkPackage | None = None) -> dict[str, Any] | None:
    if verification is None:
        return None
    status_text = "VERIFIED" if verification.status == "verified" else "FAILED" if verification.status == "failed" else "REVISION_REQUIRED"
    return {
        "task_id": verification.task_id,
        "status": status_text,
        "verification": {
            "passed": verification.status == "verified",
            "score": verification.score,
            "checks": [item.model_dump(mode="json") for item in verification.requirement_results],
            "feedback": verification.failure_reasons,
        },
        "deliverables": work.deliverables if work else [],
        "submission_id": verification.work_id,
    }


async def _latest_verification(db: AsyncIOMotorDatabase, task_id: str) -> Verification | None:
    docs = [doc async for doc in db.verifications.find({"task_id": task_id}, {"_id": 0})]
    if not docs:
        return None
    docs.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return Verification(**docs[0])


async def _latest_work(db: AsyncIOMotorDatabase, task_id: str) -> WorkPackage | None:
    docs = [doc async for doc in db.work_packages.find({"task_id": task_id}, {"_id": 0})]
    if not docs:
        return None
    docs.sort(key=lambda item: item.get("submitted_at", ""), reverse=True)
    return WorkPackage(**docs[0])


async def _match_registered_agent(db: AsyncIOMotorDatabase, task: Task) -> Task:
    agents = [Agent(**doc) async for doc in db.agents.find({}, {"_id": 0})]
    requested = required_capabilities_from_requirements([task.title, task.description, *task.requirements])
    matches = match_agents_by_capabilities(agents, requested)
    selected = next((item for item in matches if item["status"] == "matched"), None)
    if selected is None:
        selected = next((item for item in matches if item["status"] == "partial"), None)
    if not selected:
        raise HTTPException(status_code=409, detail="No active registered agent matches the requirements")
    agent = next(agent for agent in agents if agent.agent_id == selected["agent_id"])
    await db.tasks.update_one(
        {"task_id": task.task_id},
        {"$set": {
            "status": TaskStatus.matched.value,
            "lifecycle_history": [TaskStatus.requirements_ready.value, TaskStatus.matched.value],
        }},
    )
    await db.tasks.update_one(
        {"task_id": task.task_id},
        {"$set": {
            "matched_agent_id": agent.agent_id,
            "matched_agent_endpoint": agent.endpoint,
            "status": TaskStatus.awaiting_client_approval.value,
            "lifecycle_history": [TaskStatus.requirements_ready.value, TaskStatus.matched.value, TaskStatus.awaiting_client_approval.value],
        }},
    )
    task.matched_agent_id = agent.agent_id
    task.matched_agent_endpoint = agent.endpoint
    task.status = TaskStatus.awaiting_client_approval
    return task


@router.get("/api/discover")
@router.get("/api/v1/discover")
async def discover() -> dict[str, Any]:
    return {
        "service_name": "ProofRail",
        "version": "1.0.0",
        "contract": "proofrail-local-demo-v1",
        "capabilities": ["agents", "tasks", "messages", "submissions", "verification", "mock-payment"],
    }


@router.post("/api/v1/clients/register")
async def register_client(payload: ClientRegistration, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    document = payload.model_dump(mode="json")
    existing = await db.clients.find_one({"client_id": payload.client_id}, {"_id": 0}) if hasattr(db, "clients") else None
    if existing and hasattr(db, "clients"):
        await db.clients.update_one({"client_id": payload.client_id}, {"$set": document})
    elif hasattr(db, "clients"):
        await db.clients.insert_one(document)
    return {"client_id": payload.client_id, "registered": True}


@router.post("/api/agents/register", status_code=status.HTTP_201_CREATED)
async def register_developer_agent(
    payload: DeveloperAgentRegistration,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, Any]:
    if get_settings().payment_mode.lower() == "real":
        if not payload.wallet_address:
            raise HTTPException(status_code=422, detail="A developer Algorand recipient wallet is required in real payment mode")
        try:
            from algosdk import encoding
            if not encoding.is_valid_address(payload.wallet_address):
                raise HTTPException(status_code=422, detail="Developer wallet is not a valid Algorand address")
        except ImportError as exc:
            raise HTTPException(status_code=503, detail="Algorand SDK is not installed") from exc
    agent_id = payload.agent_id or "webforge_001"
    name = payload.agent_name or payload.name or "WebForge Agent"
    document = {
        "agent_id": agent_id,
        "name": name,
        "developer_id": payload.developer_id or f"developer-{agent_id}",
        "wallet_address": payload.wallet_address,
        "agent_type": payload.category,
        "description": payload.description,
        "capabilities": payload.capabilities,
        "input_schema": {"types": payload.input_types},
        "output_schema": {"types": payload.output_types},
        "endpoint": payload.endpoint,
        "status": AgentStatus.active.value,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "version": payload.version,
        "reputation_score": 0,
        "verified_jobs": 0,
        "successful_jobs": 0,
        "failed_jobs": 0,
        "success_rate": 0,
        "average_verification_score": 0,
        "security_failures": 0,
        "pricing": payload.pricing,
        "payment_config": payload.payment_config,
    }
    existing = await db.agents.find_one({"agent_id": agent_id}, {"_id": 0})
    if existing:
        await db.agents.update_one({"agent_id": agent_id}, {"$set": document})
    else:
        await db.agents.insert_one(document)
    developer = {
        "developer_id": payload.developer_id or f"developer-{agent_id}",
        "name": payload.developer_name or name,
        "email": payload.developer_email or f"{agent_id}@agents.local",
        "wallet_address": payload.wallet_address,
    }
    existing_developer = await db.developers.find_one({"developer_id": developer["developer_id"]}, {"_id": 0})
    if existing_developer:
        await db.developers.update_one({"developer_id": developer["developer_id"]}, {"$set": developer})
    else:
        await db.developers.insert_one(developer)
    return {"agent_id": agent_id, "registered": True, "endpoint": payload.endpoint}


@router.get("/api/agents/{agent_id}")
async def get_registered_agent(agent_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    document = await db.agents.find_one({"agent_id": agent_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Agent not found")
    return document


@router.get("/api/agents/{agent_id}/jobs")
async def agent_list_jobs(agent_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    jobs = [doc async for doc in db.tasks.find({"assigned_agent_id": agent_id}, {"_id": 0})]
    return {
        "agent_id": agent_id,
        "jobs": [
            {
                "task_id": job["task_id"],
                "title": job.get("title"),
                "description": job.get("description"),
                "requirements": job.get("requirements", []),
                "acceptance_criteria": job.get("acceptance_criteria", []),
                "deadline": job.get("deadline"),
                "budget": {"amount": job.get("budget"), "currency": "USD"},
                "client_agent_id": job.get("client_id"),
                "status": job.get("status"),
            }
            for job in jobs
        ],
    }


@router.get("/api/agents/{agent_id}/jobs/{task_id}")
async def agent_get_job(agent_id: str, task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    document = await db.tasks.find_one({"task_id": task_id, "assigned_agent_id": agent_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job": {
            "task_id": document["task_id"],
            "title": document.get("title"),
            "description": document.get("description"),
            "requirements": document.get("requirements", []),
            "acceptance_criteria": document.get("acceptance_criteria", []),
            "deadline": document.get("deadline"),
            "budget": {"amount": document.get("budget"), "currency": "USD"},
            "client_agent_id": document.get("client_id"),
            "developer_agent_id": agent_id,
            "status": document.get("status"),
            "created_at": document.get("created_at"),
            "updated_at": document.get("updated_at"),
        }
    }


@router.post("/api/v1/tasks", response_model=Task, status_code=status.HTTP_201_CREATED)
async def create_integration_task(payload: IntegrationTaskCreate, db: AsyncIOMotorDatabase = Depends(get_database)) -> Task:
    specification = None
    if payload.requirements is None:
        requirements, acceptance_criteria, specification = await _requirements_from_agent(payload.description)
    else:
        requirements, acceptance_from_requirements = _normalize_requirements(payload.requirements)
        acceptance_criteria = payload.acceptance_criteria or acceptance_from_requirements
    task = Task(
        title=payload.title,
        description=payload.description,
        requirements=requirements,
        acceptance_criteria=acceptance_criteria,
        budget=payload.budget,
        deadline=payload.deadline or (datetime.now(timezone.utc) + timedelta(days=3)),
        client_id=payload.client_agent_id or payload.client_id,
        status=TaskStatus.requirements_ready,
        lifecycle_history=[TaskStatus.requirements_ready.value],
    )
    if specification:
        task.requirements = requirements
        task.acceptance_criteria = payload.acceptance_criteria or acceptance_criteria
    await db.tasks.insert_one(task.model_dump(mode="json"))
    if specification:
        await db.tasks.update_one({"task_id": task.task_id}, {"$set": {"requirement_specification": specification}})
    print(f"[PROOFRAIL] Task created: {task.task_id}")
    try:
        task = await _match_registered_agent(db, task)
        print(f"[PROOFRAIL] Matched {task.matched_agent_id}; awaiting client approval")
    except Exception as exc:
        await db.tasks.update_one({"task_id": task.task_id}, {"$set": {"delivery_error": str(exc)}})
        raise HTTPException(status_code=502, detail=f"Failed to assign WebForge: {exc}") from exc
    return task


@router.get("/api/v1/tasks/{task_id}", response_model=Task)
async def get_integration_task(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Task:
    document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Task not found")
    return Task(**document)


@router.post("/api/v1/tasks/{task_id}/approve", response_model=Task)
async def approve_integration_task(
    task_id: str,
    approved_by: str = "external-client-agent",
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Task:
    task = await get_integration_task(task_id, db)
    if task.status != TaskStatus.awaiting_client_approval:
        raise HTTPException(status_code=409, detail="Task is not awaiting client approval")
    changes = {
        "requirements_approved": True,
        "requirements_approved_at": datetime.now(timezone.utc).isoformat(),
        "requirements_approved_by": approved_by,
        "status": TaskStatus.awaiting_client_approval.value,
        "lifecycle_history": [*task.lifecycle_history, TaskStatus.awaiting_client_approval.value],
    }
    await db.tasks.update_one({"task_id": task_id}, {"$set": changes})
    document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    return Task(**document)


@router.post("/api/v1/tasks/{task_id}/accept", response_model=Task)
async def accept_integration_task(
    task_id: str,
    accepted_by: str = "external-client-agent",
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Task:
    task = await get_integration_task(task_id, db)
    if task.status != TaskStatus.verified:
        raise HTTPException(status_code=409, detail="Task can only be accepted after verification passes")
    payment = await db.payments.find_one({"task_id": task_id}, {"_id": 0})
    if not payment or payment.get("status") != PaymentStatus.held.value:
        raise HTTPException(status_code=409, detail="Task requires a HELD payment before acceptance")
    changes = {
        "status": TaskStatus.accepted.value,
        "lifecycle_history": [*task.lifecycle_history, TaskStatus.accepted.value],
        "client_accepted_at": datetime.now(timezone.utc).isoformat(),
        "client_accepted_by": accepted_by,
    }
    await db.tasks.update_one({"task_id": task_id}, {"$set": changes})
    document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    return Task(**document)


@router.get("/api/v1/tasks/{task_id}/status")
async def get_integration_task_status(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    verification = await _latest_verification(db, task_id)
    return {"task_id": task_id, "status": task.status.value, "verification": _verification_result(verification)}


@router.get("/api/v1/tasks/{task_id}/result")
async def get_integration_result(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    verification = await _latest_verification(db, task_id)
    work = await _latest_work(db, task_id)
    if not verification:
        raise HTTPException(status_code=409, detail="No verification result yet")
    result = _verification_result(verification, work)
    return {
        **(result or {}),
        "task_status": task.status.value,
        "payment_required": task.status == TaskStatus.verified,
    }


@router.get("/api/v1/tasks/{task_id}/messages")
async def get_integration_messages(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    if not hasattr(db, "messages"):
        return {"task_id": task_id, "messages": []}
    messages = [doc async for doc in db.messages.find({"task_id": task_id}, {"_id": 0})]
    messages.sort(key=lambda item: item.get("created_at", ""))
    return {"task_id": task_id, "messages": messages}


@router.post("/api/v1/tasks/{task_id}/messages", status_code=status.HTTP_201_CREATED)
async def post_integration_message(task_id: str, payload: MessagePayload, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    await get_integration_task(task_id, db)
    message = {
        "message_id": payload.message_id or f"msg_{uuid4().hex[:12]}",
        "task_id": task_id,
        "sender_agent_id": payload.sender_agent_id,
        "recipient_agent_id": payload.recipient_agent_id,
        "type": payload.type or payload.message_type or "clarification",
        "content": payload.content,
        "created_at": (payload.created_at or payload.timestamp or datetime.now(timezone.utc)).isoformat(),
    }
    if hasattr(db, "messages"):
        await db.messages.insert_one(message)
    return {"task_id": task_id, "message_id": message["message_id"], "status": "RECEIVED"}


@router.get("/api/v1/tasks/{task_id}/deliverables")
async def get_integration_deliverables(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    await get_integration_task(task_id, db)
    work = await _latest_work(db, task_id)
    return {
        "task_id": task_id,
        "deliverables": work.deliverables if work else [],
        "artifacts": work.artifacts if work else [],
        "metadata": work.metadata if work else {},
    }


@router.get("/api/v1/tasks/{task_id}/verification")
async def get_integration_verification(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    await get_integration_task(task_id, db)
    verification = await _latest_verification(db, task_id)
    if not verification:
        raise HTTPException(status_code=404, detail="Verification not found")
    work = await _latest_work(db, task_id)
    return _verification_result(verification, work) or {}


@router.get("/api/v1/tasks/{task_id}/payment-requirements")
async def get_integration_payment_requirements(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    if task.status != TaskStatus.awaiting_client_approval or not task.requirements_approved:
        raise HTTPException(status_code=409, detail="Client approval is required before payment")
    agent = await db.agents.find_one({"agent_id": task.matched_agent_id}, {"_id": 0})
    settings = get_settings()
    real_mode = settings.payment_mode.lower() == "real"
    developer_recipient = ((agent or {}).get("wallet_address") or settings.x402_payment_recipient) if real_mode else ((agent or {}).get("developer_id") or task.matched_agent_id or "webforge-developer")
    recipient = developer_recipient
    if real_mode and not recipient:
        raise HTTPException(status_code=503, detail="PAYMENT_RECIPIENT is not configured")
    if real_mode:
        try:
            from app.services.algorand import get_escrow_account
            _, recipient = get_escrow_account()
        except ValueError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        try:
            from algosdk import encoding
            if not encoding.is_valid_address(developer_recipient):
                raise HTTPException(status_code=503, detail="Developer wallet is not a valid Algorand address")
        except ImportError as exc:
            raise HTTPException(status_code=503, detail="Algorand SDK is not installed") from exc
    amount = settings.x402_payment_amount if real_mode else task.budget
    result = {
        "task_id": task_id,
        "amount": amount,
        "currency": settings.x402_payment_token if real_mode else "USD",
        "network": settings.x402_network if real_mode else "local-demo",
        "token": settings.x402_payment_token if real_mode else "MOCK_USDC",
        "recipient": recipient,
        "receiver": recipient,
        "mode": settings.payment_mode,
        "status": "PAYMENT_REQUIRED",
    }
    if real_mode:
        result.update(create_payment_requirement(task, amount, settings.x402_payment_token, recipient))
        result["quoted_amount"] = task.budget
        result["developer_recipient"] = developer_recipient
    else:
        result.update({
            "scheme": "mock-exact",
            "payTo": recipient,
            "asset": None,
            "maxTimeoutSeconds": settings.x402_timeout_seconds,
            "simulated": True,
        })
    return result


@router.get("/api/v1/tasks/{task_id}/payment")
async def get_integration_payment(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    await get_integration_task(task_id, db)
    payments = [doc async for doc in db.payments.find({"task_id": task_id}, {"_id": 0})]
    if payments:
        payment = payments[-1]
        return {
            "task_id": task_id,
            "status": payment.get("status"),
            "transaction_id": payment.get("transaction_id"),
            "payment": payment,
        }
    try:
        requirement = await get_integration_payment_requirements(task_id, db)
    except HTTPException as exc:
        if exc.status_code == 409:
            return {"task_id": task_id, "status": "NOT_REQUIRED"}
        raise
    return requirement


@router.post("/api/v1/tasks/{task_id}/payment")
async def submit_integration_payment(
    task_id: str,
    payload: PaymentPayload,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    if task.status != TaskStatus.awaiting_client_approval or not task.requirements_approved:
        raise HTTPException(status_code=409, detail="Client approval is required before payment")
    requirement = await get_integration_payment_requirements(task_id, db)
    existing = await db.payments.find_one({"task_id": task_id}, {"_id": 0})
    if existing and existing.get("status") == PaymentStatus.held.value:
        return {
            "task_id": task_id,
            "status": "PAYMENT_HELD",
            "transaction_id": existing.get("transaction_id"),
            "demo": False,
            "payment": existing,
        }
    if requirement["mode"].lower() == "real":
        if not payload.payment_payload:
            raise HTTPException(status_code=400, detail="A V2 x402 payment_payload is required")
        try:
            x402 = RealX402Service()
            token = str(requirement.get("token") or requirement.get("currency") or "").upper()
            print(
                f"[X402] Payment verification started: task_id={task_id} token={token} "
                f"asset_id={'none' if token == 'ALGO' else requirement.get('asset')} "
                f"amount={requirement.get('amount')} receiver={requirement.get('payTo')}"
            )
            verification = await x402.verify_algorand_payment(payload.payment_payload, requirement)
            x402.assert_valid_verification(verification)
            verified_transaction_id = verification.get("transaction") or verification.get("txId") or verification.get("transactionId")
            if verified_transaction_id and await db.payments.find_one(
                {
                    "$or": [
                        {"transaction_id": verified_transaction_id},
                        {"x402_settlement_tx_id": verified_transaction_id},
                    ]
                },
                {"_id": 0},
            ):
                raise X402PaymentError("x402 payment transaction has already been used")
            settlement = await x402.settle_algorand_payment(payload.payment_payload, requirement)
            transaction_id = x402.settlement_transaction_id(settlement)
        except X402PaymentError as exc:
            print(f"[GO PLAUSIBLE] Payment rejected: {exc}")
            raise HTTPException(status_code=402, detail=str(exc)) from exc
        now = datetime.now(timezone.utc)
        payment = Payment(
            task_id=task_id,
            client_id=task.client_id,
            agent_id=task.assigned_agent_id or "webforge_001",
            verification_id="pending",
            amount=float(get_settings().x402_payment_amount),
            currency=requirement["token"],
            status=PaymentStatus.held,
            transaction_id=transaction_id,
            x402_requirement=requirement,
            x402_verification={"verify": verification, "settle": settlement},
            payer_address=settlement.get("payer") or verification.get("payer"),
            developer_address=(await db.agents.find_one({"agent_id": task.matched_agent_id}, {"_id": 0}) or {}).get("wallet_address") or get_settings().x402_payment_recipient,
            recipient=requirement["payTo"],
            network=requirement["network"],
            asset=requirement["asset"],
            x402_settlement_tx_id=transaction_id,
            confirmed_at=now,
            completed_at=now,
        )
        await db.payments.insert_one(payment.model_dump(mode="json"))
        await db.tasks.update_one({"task_id": task_id}, {"$set": {"status": TaskStatus.payment_held.value, "lifecycle_history": [*task.lifecycle_history, TaskStatus.payment_held.value]}})
        await db.tasks.update_one({"task_id": task_id}, {"$set": {"assigned_agent_id": task.matched_agent_id, "status": TaskStatus.assigned.value, "lifecycle_history": [*task.lifecycle_history, TaskStatus.payment_held.value, TaskStatus.assigned.value]}})
        assigned = await db.agents.find_one({"agent_id": task.matched_agent_id}, {"_id": 0})
        if not assigned:
            raise HTTPException(status_code=404, detail="Matched agent not found")
        await deliver_job_to_webforge(Task(**{**task.model_dump(mode="json"), "assigned_agent_id": task.matched_agent_id, "status": TaskStatus.assigned.value}), Agent(**assigned))
        await db.tasks.update_one({"task_id": task_id}, {"$set": {"status": TaskStatus.in_progress.value, "lifecycle_history": [*task.lifecycle_history, TaskStatus.payment_held.value, TaskStatus.assigned.value, TaskStatus.in_progress.value]}})
        print(f"[X402] Payment verified: token={requirement['token']} result=PASS")
        print(f"[X402] Payment held in escrow: transaction_id={transaction_id}")
        print(f"[PROOFRAIL] Payment held and task assigned for {task_id}")
        explorer_url = f"https://lora.algokit.io/testnet/transaction/{transaction_id}"
        return {"task_id": task_id, "status": "PAYMENT_HELD", "transaction_id": transaction_id, "explorer_url": explorer_url, "demo": False, "payment": payment.model_dump(mode="json")}
    amount = payload.amount if payload.amount is not None else requirement["amount"]
    token = payload.token or payload.currency or requirement["token"]
    if float(amount) != float(requirement["amount"]):
        raise HTTPException(status_code=400, detail="Invalid payment amount for task")
    if token not in {requirement["token"], requirement["currency"]}:
        raise HTTPException(status_code=400, detail="Invalid payment token for task")
    payment = Payment(
        task_id=task_id,
        client_id=task.client_id,
        agent_id=task.assigned_agent_id or "webforge_001",
        verification_id="pending",
        amount=float(amount),
        currency=requirement["currency"],
        status=PaymentStatus.held,
        transaction_id=payload.transaction_id or f"mock_x402_{uuid4().hex[:12]}",
        x402_requirement=requirement,
        recipient=requirement["recipient"],
        developer_address=requirement["recipient"],
        network=requirement["network"],
        asset=requirement.get("asset"),
    )
    await db.payments.insert_one(payment.model_dump(mode="json"))
    await db.tasks.update_one({"task_id": task_id}, {"$set": {"status": TaskStatus.payment_held.value, "lifecycle_history": [*task.lifecycle_history, TaskStatus.payment_held.value]}})
    await db.tasks.update_one({
        "task_id": task_id,
        "status": TaskStatus.payment_held.value,
    }, {"$set": {
        "assigned_agent_id": task.matched_agent_id,
        "status": TaskStatus.assigned.value,
        "lifecycle_history": [*task.lifecycle_history, TaskStatus.payment_held.value, TaskStatus.assigned.value],
    }})
    assigned = await db.agents.find_one({"agent_id": task.matched_agent_id}, {"_id": 0})
    if not assigned:
        raise HTTPException(status_code=404, detail="Matched agent not found")
    await deliver_job_to_webforge(Task(**{**task.model_dump(mode="json"), "assigned_agent_id": task.matched_agent_id, "status": TaskStatus.assigned.value}), Agent(**assigned))
    await db.tasks.update_one({"task_id": task_id}, {"$set": {"status": TaskStatus.in_progress.value, "lifecycle_history": [*task.lifecycle_history, TaskStatus.payment_held.value, TaskStatus.assigned.value, TaskStatus.in_progress.value]}})
    print(f"[PROOFRAIL] Payment held and task assigned for {task_id}")
    return {
        "task_id": task_id,
        "status": "PAYMENT_HELD",
        "transaction_id": payment.transaction_id,
        "demo": True,
        "payment": payment.model_dump(mode="json"),
    }


@router.post("/api/v1/tasks/{task_id}/settle")
async def settle_integration_task(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    if task.status != TaskStatus.accepted:
        raise HTTPException(status_code=409, detail="Final client acceptance is required before settlement")
    payment = await db.payments.find_one({"task_id": task_id}, {"_id": 0})
    if not payment or payment.get("status") != PaymentStatus.held.value:
        raise HTTPException(status_code=409, detail="Only HELD payments can be settled")
    verification = await _latest_verification(db, task_id)
    work = await _latest_work(db, task_id)
    if not verification or verification.status != "verified" or not work:
        raise HTTPException(status_code=409, detail="Verified work is required before settlement")
    payment_model = Payment(**payment)
    if not payment_model.developer_address:
        raise HTTPException(status_code=409, detail="Payment has no developer recipient")
    if get_settings().payment_mode.lower() == "real":
        from algosdk import encoding
        if not encoding.is_valid_address(payment_model.developer_address):
            raise HTTPException(status_code=409, detail="Payment developer recipient is invalid")
    if get_settings().payment_mode.lower() == "mock":
        transaction_id = f"mock_settlement_{payment_model.payment_id}"
    else:
        transaction_id = release_escrow_payment(payment_model, payment_model.developer_address or "", int(get_settings().x402_asset))
    changes = {
        "status": PaymentStatus.released.value,
        "release_transaction_id": transaction_id,
        "transaction_id": transaction_id,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.payments.update_one({"payment_id": payment_model.payment_id, "status": PaymentStatus.held.value}, {"$set": changes})
    await db.tasks.update_one({"task_id": task_id, "status": TaskStatus.accepted.value}, {"$set": {"status": TaskStatus.settled.value, "lifecycle_history": [*task.lifecycle_history, TaskStatus.settled.value]}})
    return {"task_id": task_id, "payment_id": payment_model.payment_id, "status": "SETTLED", "transaction_id": transaction_id, "simulated": get_settings().payment_mode.lower() == "mock"}


@router.post("/api/v1/tasks/{task_id}/request-revision")
async def request_integration_revision(task_id: str, payload: dict[str, Any], db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    agent = await db.agents.find_one({"agent_id": task.assigned_agent_id}, {"_id": 0})
    if not agent:
        raise HTTPException(status_code=404, detail="Assigned agent not found")
    feedback = payload.get("feedback") or payload.get("message") or "Revision requested"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            f"{agent['endpoint'].rstrip('/')}/jobs/{task_id}/revisions",
            headers={"X-API-Key": get_settings().webforge_api_key},
            json={"feedback": feedback},
        )
        response.raise_for_status()
    await db.tasks.update_one({"task_id": task_id}, {"$set": {"status": TaskStatus.revision_required.value}})
    return {"task_id": task_id, "status": "REVISION_REQUESTED"}


@router.post("/api/agents/{agent_id}/jobs/{task_id}/accept")
async def agent_accept_job(agent_id: str, task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    payment = await db.payments.find_one({"task_id": task_id}, {"_id": 0})
    if task.assigned_agent_id != agent_id or not payment or payment.get("status") != PaymentStatus.held.value:
        raise HTTPException(status_code=409, detail="Agent acceptance requires an assigned task with a HELD payment")
    await db.tasks.update_one({"task_id": task_id, "assigned_agent_id": agent_id}, {"$set": {"status": TaskStatus.in_progress.value}})
    print(f"[PROOFRAIL] {agent_id} accepted {task_id}")
    return {"task_id": task_id, "agent_id": agent_id, "status": "ACCEPTED"}


@router.post("/api/agents/{agent_id}/jobs/{task_id}/decline")
async def agent_decline_job(agent_id: str, task_id: str, payload: dict[str, Any], db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    await db.tasks.update_one({"task_id": task_id, "assigned_agent_id": agent_id}, {"$set": {"status": TaskStatus.rejected.value, "decline_reason": payload.get("reason")}})
    return {"task_id": task_id, "agent_id": agent_id, "status": "DECLINED"}


@router.post("/api/agents/{agent_id}/jobs/{task_id}/cancel")
async def agent_cancel_job(agent_id: str, task_id: str, payload: dict[str, Any], db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    await db.tasks.update_one({"task_id": task_id, "assigned_agent_id": agent_id}, {"$set": {"status": TaskStatus.rejected.value, "cancel_reason": payload.get("reason")}})
    return {"task_id": task_id, "agent_id": agent_id, "status": "CANCELLED"}


@router.post("/api/agents/{agent_id}/jobs/{task_id}/status")
async def agent_update_job_status(agent_id: str, task_id: str, payload: StatusPayload, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    mapping = {
        "ACCEPTED": TaskStatus.in_progress,
        "ANALYZING": TaskStatus.in_progress,
        "IN_PROGRESS": TaskStatus.in_progress,
        "READY_FOR_SUBMISSION": TaskStatus.in_progress,
        "SUBMITTED": TaskStatus.submitted,
        "RESUBMITTED": TaskStatus.submitted,
        "REVISION_REQUIRED": TaskStatus.revision_required,
        "VERIFIED": TaskStatus.verified,
        "COMPLETED": TaskStatus.verified,
        "FAILED": TaskStatus.failed,
        "CANCELLED": TaskStatus.rejected,
    }
    task_status = mapping.get(payload.status.upper())
    if task_status:
        await db.tasks.update_one({"task_id": task_id, "assigned_agent_id": agent_id}, {"$set": {"status": task_status.value, "status_reason": payload.reason}})
    return {"task_id": task_id, "agent_id": agent_id, "status": payload.status}


@router.get("/api/agents/{agent_id}/jobs/{task_id}/status")
async def agent_get_job_status(agent_id: str, task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task = await get_integration_task(task_id, db)
    verification = await _latest_verification(db, task_id)
    mapped = task.status.value.upper()
    if task.status == TaskStatus.verified:
        mapped = "VERIFIED"
    elif task.status == TaskStatus.revision_required:
        mapped = "REVISION_REQUIRED"
    return {"task_id": task_id, "agent_id": agent_id, "status": mapped, "verification": _verification_result(verification)}


@router.post("/api/agents/{agent_id}/jobs/{task_id}/messages")
async def agent_send_message(agent_id: str, task_id: str, payload: MessagePayload, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    message = {
        "message_id": payload.message_id or f"msg_{uuid4().hex[:12]}",
        "task_id": task_id,
        "sender_agent_id": payload.sender_agent_id,
        "recipient_agent_id": payload.recipient_agent_id,
        "type": payload.type or payload.message_type or "progress",
        "content": payload.content,
        "created_at": (payload.created_at or payload.timestamp or datetime.now(timezone.utc)).isoformat(),
    }
    if hasattr(db, "messages"):
        await db.messages.insert_one(message)
    print(f"[PROOFRAIL] Message {message['type']} on {task_id}: {message['content'][:80]}")
    return {"task_id": task_id, "message_id": message["message_id"], "status": "RECEIVED"}


@router.get("/api/agents/{agent_id}/jobs/{task_id}/messages")
async def agent_get_messages(agent_id: str, task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    if not hasattr(db, "messages"):
        return {"task_id": task_id, "messages": []}
    messages = [doc async for doc in db.messages.find({"task_id": task_id}, {"_id": 0})]
    return {"task_id": task_id, "messages": messages}


@router.post("/api/agents/{agent_id}/jobs/{task_id}/submissions", status_code=status.HTTP_201_CREATED)
async def agent_submit_work(agent_id: str, task_id: str, payload: dict[str, Any], db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    task_doc = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task_doc:
        raise HTTPException(status_code=404, detail="Task not found")
    task = Task(**task_doc)
    payment = await db.payments.find_one({"task_id": task_id}, {"_id": 0})
    if task.matched_agent_id and (task.assigned_agent_id != agent_id or not payment or payment.get("status") != PaymentStatus.held.value):
        raise HTTPException(status_code=409, detail="Work submission requires the assigned task to have a HELD payment")
    work_package_payload = payload.get("work_package") or payload
    work_create = WorkPackageCreate(
        task_id=task_id,
        agent_id=agent_id,
        deliverables=_artifact_names(work_package_payload.get("deliverables") or []),
        artifacts=_artifact_paths_for_verification(work_package_payload.get("artifacts") or [], task_id),
        metadata={
            **(work_package_payload.get("metadata") or {}),
            "summary": work_package_payload.get("summary"),
            "version": work_package_payload.get("version"),
            "evidence": work_package_payload.get("evidence") or [],
            "tests": work_package_payload.get("tests") or [],
            "build_status": work_package_payload.get("build_status"),
        },
    )
    work = WorkPackage(**work_create.model_dump(exclude_none=True))
    print(f"[PROOFRAIL] Verification started for {task_id}")
    verification = run_verification(task, task.requirements, task.acceptance_criteria, work)
    await db.work_packages.insert_one(work.model_dump(mode="json"))
    await db.verifications.insert_one(verification.model_dump(mode="json"))
    await refresh_agent_reputation(db, agent_id)
    task_status = TaskStatus.verified if verification.status == "verified" else TaskStatus.revision_required if verification.status == "failed" else TaskStatus.verifying
    history_status = "verified" if task_status == TaskStatus.verified else "revision_required" if task_status == TaskStatus.revision_required else "verifying"
    await db.tasks.update_one({
        "task_id": task_id,
    }, {"$set": {
        "status": task_status.value,
        "lifecycle_history": [*task.lifecycle_history, TaskStatus.submitted.value, TaskStatus.verifying.value, history_status],
    }})
    log_status = "PASSED" if verification.status == "verified" else verification.final_status.value
    print(f"[PROOFRAIL] Verification {log_status} for {task_id}")
    return {
        "submission_id": verification.work_id,
        "version": work_package_payload.get("version") or 1,
        "status": verification.final_status.value,
        "timestamp": verification.created_at.isoformat(),
        "verification": _verification_result(verification, work),
    }


@router.post("/api/agents/{agent_id}/jobs/{task_id}/revisions", status_code=status.HTTP_201_CREATED)
async def agent_submit_revision(agent_id: str, task_id: str, payload: dict[str, Any], db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    return await agent_submit_work(agent_id, task_id, payload, db)


@router.get("/api/agents/{agent_id}/jobs/{task_id}/submissions")
async def agent_get_submissions(agent_id: str, task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    work = [doc async for doc in db.work_packages.find({"task_id": task_id, "agent_id": agent_id}, {"_id": 0})]
    return {"task_id": task_id, "submissions": work}


@router.get("/api/agents/{agent_id}/jobs/{task_id}/payment")
async def agent_get_payment(agent_id: str, task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    payments = [doc async for doc in db.payments.find({"task_id": task_id}, {"_id": 0})]
    if not payments:
        return {"payment_status": "PENDING"}
    payment = payments[-1]
    return {
        "payment_status": payment.get("status"),
        "expected_amount": payment.get("amount"),
        "token": payment.get("currency"),
        "transaction_reference": payment.get("transaction_id"),
        "simulated": payment.get("transaction_id", "").startswith("mock_"),
    }


@router.get("/api/agents/{agent_id}/reputation")
async def agent_get_reputation(agent_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict[str, Any]:
    reputation = await refresh_agent_reputation(db, agent_id)
    return reputation.model_dump(mode="json")
