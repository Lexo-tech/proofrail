from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.models.task import Task
from app.database import get_database
from app.models.verification import Verification, VerificationCreate
from app.models.work_package import WorkPackage
from app.models.task import TaskStatus
from app.services.verification_orchestrator import refresh_evidence_hash, run_verification
from app.services.reputation import refresh_agent_reputation
from app.services.payment_lifecycle import sync_payment_after_verification
from app.config import get_settings


router = APIRouter(prefix="/verifications", tags=["verifications"])


@router.post("", response_model=Verification, status_code=status.HTTP_201_CREATED)
async def create_verification(
    payload: VerificationCreate,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Verification:
    task_document = await db.tasks.find_one({"task_id": payload.work_package.task_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    agent = await db.agents.find_one({"agent_id": payload.work_package.agent_id}, {"_id": 0})
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")

    task = Task(**task_document)
    work_data = payload.work_package.model_dump(exclude_none=True)
    existing_work = None
    if payload.work_package.work_id:
        existing_work = await db.work_packages.find_one({"work_id": payload.work_package.work_id}, {"_id": 0})
        if not existing_work:
            raise HTTPException(status_code=404, detail="Work package not found")
        if existing_work.get("task_id") != task.task_id or existing_work.get("agent_id") != payload.work_package.agent_id:
            raise HTTPException(status_code=400, detail="Work package does not match task or agent")
    work_package = WorkPackage(**(existing_work or work_data))
    verification = run_verification(
        task=task,
        requirements=task.requirements,
        acceptance_criteria=task.acceptance_criteria,
        work_package=work_package,
    )

    if not existing_work:
        await db.work_packages.insert_one(work_package.model_dump(mode="json"))
    await db.verifications.insert_one(verification.model_dump(mode="json"))
    await refresh_agent_reputation(db, verification.agent_id)
    task_status = TaskStatus.verified if verification.status == "verified" else TaskStatus.revision_required if verification.status == "failed" and verification.revision_number < get_settings().max_revisions else TaskStatus.final_failed if verification.status == "failed" else TaskStatus.verifying
    await db.tasks.update_one({"task_id": task.task_id}, {"$set": {"status": task_status.value}})
    await sync_payment_after_verification(db, verification)
    return verification


@router.post("/{verification_id}/resubmit", response_model=Verification, status_code=status.HTTP_201_CREATED)
async def resubmit_verification(
    verification_id: str,
    payload: VerificationCreate,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Verification:
    original_document = await db.verifications.find_one({"verification_id": verification_id}, {"_id": 0})
    if not original_document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification not found")

    original = Verification(**original_document)
    if original.status != "failed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only failed verifications can be resubmitted")
    if original.revision_number >= get_settings().max_revisions:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Maximum revisions exhausted")
    if payload.work_package.task_id != original.task_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resubmission task_id does not match original task")

    task_document = await db.tasks.find_one({"task_id": payload.work_package.task_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    agent = await db.agents.find_one({"agent_id": payload.work_package.agent_id}, {"_id": 0})
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")

    task = Task(**task_document)
    work_package = WorkPackage(**payload.work_package.model_dump(exclude_none=True))
    verification = run_verification(
        task=task,
        requirements=task.requirements,
        acceptance_criteria=task.acceptance_criteria,
        work_package=work_package,
    )
    verification.resubmission_of = original.verification_id
    verification.revision_number = original.revision_number + 1
    verification.evidence_package["resubmission_of"] = original.verification_id
    verification.evidence_package["revision_number"] = verification.revision_number
    refresh_evidence_hash(verification)

    await db.work_packages.insert_one(work_package.model_dump(mode="json"))
    await db.verifications.insert_one(verification.model_dump(mode="json"))
    await refresh_agent_reputation(db, verification.agent_id)
    task_status = TaskStatus.verified if verification.status == "verified" else TaskStatus.revision_required if verification.status == "failed" and verification.revision_number < get_settings().max_revisions else TaskStatus.final_failed if verification.status == "failed" else TaskStatus.verifying
    await db.tasks.update_one({"task_id": task.task_id}, {"$set": {"status": task_status.value}})
    await sync_payment_after_verification(db, verification)
    return verification


@router.get("", response_model=list[Verification])
async def list_verifications(
    task_id: str | None = None,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[Verification]:
    query = {"task_id": task_id} if task_id else {}
    return [Verification(**document) async for document in db.verifications.find(query, {"_id": 0})]


@router.get("/{verification_id}", response_model=Verification)
async def get_verification(
    verification_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Verification:
    document = await db.verifications.find_one({"verification_id": verification_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification not found")
    return Verification(**document)
