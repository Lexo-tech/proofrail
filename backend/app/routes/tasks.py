from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database import get_database
from app.models.agent import Agent, AgentStatus
from app.models.bid import Bid, BidCreate, BidStatus
from app.models.task import Task, TaskAssignment, TaskCreate, TaskStatus
from app.models.work_package import WorkPackage, WorkPackageCreate
from app.config import get_settings
from app.services.webforge_delivery import deliver_job_to_webforge


router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=Task, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Task:
    task = Task(**payload.model_dump())
    await db.tasks.insert_one(task.model_dump(mode="json"))
    return task


@router.get("", response_model=list[Task])
async def list_tasks(db: AsyncIOMotorDatabase = Depends(get_database)) -> list[Task]:
    return [Task(**document) async for document in db.tasks.find({}, {"_id": 0})]


@router.get("/{task_id}", response_model=Task)
async def get_task(
    task_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Task:
    document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return Task(**document)


@router.post("/{task_id}/requirements/approve", response_model=Task)
async def approve_requirements(task_id: str, approved_by: str = "external-client-agent", db: AsyncIOMotorDatabase = Depends(get_database)) -> Task:
    document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Task not found")
    changes = {
        "requirements_approved": True,
        "requirements_approved_at": datetime.now(timezone.utc).isoformat(),
        "requirements_approved_by": approved_by,
    }
    await db.tasks.update_one({"task_id": task_id}, {"$set": changes})
    document.update(changes)
    return Task(**document)


@router.post("/{task_id}/assign", response_model=Task)
async def assign_task(task_id: str, payload: TaskAssignment, db: AsyncIOMotorDatabase = Depends(get_database)) -> Task:
    task_document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=404, detail="Task not found")
    agent_document = await db.agents.find_one({"agent_id": payload.agent_id}, {"_id": 0})
    if not agent_document:
        raise HTTPException(status_code=404, detail="Agent not found")
    if task_document.get("matched_agent_id"):
        payment = await db.payments.find_one({"task_id": task_id}, {"_id": 0})
        if not payment or payment.get("status") != "HELD":
            raise HTTPException(status_code=409, detail="Integration tasks require a HELD payment before assignment")
    agent = Agent(**agent_document)
    if agent.status != AgentStatus.active:
        raise HTTPException(status_code=409, detail="Agent is not active")
    changes = {"assigned_agent_id": agent.agent_id, "status": TaskStatus.assigned.value}
    await db.tasks.update_one(
        {"task_id": task_id},
        {"$set": changes},
    )
    task_document["assigned_agent_id"] = agent.agent_id
    task_document["status"] = TaskStatus.assigned.value
    task = Task(**task_document)
    endpoint = agent.endpoint.rstrip("/")
    local_webforge = endpoint.startswith("http://localhost") or endpoint.startswith("http://127.0.0.1")
    if local_webforge or endpoint == get_settings().webforge_url.rstrip("/"):
        try:
            await deliver_job_to_webforge(task, agent)
            await db.tasks.update_one(
                {"task_id": task_id},
                {"$set": {"status": TaskStatus.in_progress.value}},
            )
            task_document["status"] = TaskStatus.in_progress.value
        except Exception as exc:
            await db.tasks.update_one(
                {"task_id": task_id},
                {"$set": {"delivery_error": str(exc)}},
            )
            raise HTTPException(status_code=502, detail=f"Failed to deliver job to WebForge: {exc}") from exc
    return Task(**task_document)


@router.post("/{task_id}/work", response_model=WorkPackage, status_code=status.HTTP_201_CREATED)
async def submit_work(task_id: str, payload: WorkPackageCreate, db: AsyncIOMotorDatabase = Depends(get_database)) -> WorkPackage:
    task_document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=404, detail="Task not found")
    if payload.task_id != task_id:
        raise HTTPException(status_code=400, detail="Work package task_id does not match path")
    if task_document.get("assigned_agent_id") != payload.agent_id:
        raise HTTPException(status_code=409, detail="Agent is not assigned to this task")
    work_package = WorkPackage(**payload.model_dump(exclude_none=True))
    await db.work_packages.insert_one(work_package.model_dump(mode="json"))
    await db.tasks.update_one({"task_id": task_id}, {"$set": {"status": TaskStatus.submitted.value}})
    return work_package


@router.get("/{task_id}/work", response_model=list[WorkPackage])
async def list_work(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> list[WorkPackage]:
    if not await db.tasks.find_one({"task_id": task_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Task not found")
    return [WorkPackage(**document) async for document in db.work_packages.find({"task_id": task_id}, {"_id": 0})]


@router.post("/{task_id}/bids", response_model=Bid, status_code=status.HTTP_201_CREATED)
async def create_bid(task_id: str, payload: BidCreate, db: AsyncIOMotorDatabase = Depends(get_database)) -> Bid:
    task_document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=404, detail="Task not found")
    agent_document = await db.agents.find_one({"agent_id": payload.agent_id}, {"_id": 0})
    if not agent_document:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent_document.get("status") != AgentStatus.active.value:
        raise HTTPException(status_code=409, detail="Agent is not active")
    bid = Bid(task_id=task_id, **payload.model_dump())
    await db.bids.insert_one(bid.model_dump(mode="json"))
    return bid


@router.get("/{task_id}/bids", response_model=list[Bid])
async def list_bids(task_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> list[Bid]:
    return [Bid(**document) async for document in db.bids.find({"task_id": task_id}, {"_id": 0})]


@router.post("/{task_id}/bids/{bid_id}/accept", response_model=Task)
async def accept_bid(task_id: str, bid_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Task:
    task_document = await db.tasks.find_one({"task_id": task_id}, {"_id": 0})
    bid_document = await db.bids.find_one({"task_id": task_id, "bid_id": bid_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=404, detail="Task not found")
    if not bid_document:
        raise HTTPException(status_code=404, detail="Bid not found")
    await db.bids.update_one({"bid_id": bid_id}, {"$set": {"status": BidStatus.accepted.value}})
    await db.tasks.update_one(
        {"task_id": task_id},
        {"$set": {"assigned_agent_id": bid_document["agent_id"], "status": TaskStatus.assigned.value}},
    )
    task_document["assigned_agent_id"] = bid_document["agent_id"]
    task_document["status"] = TaskStatus.assigned.value
    return Task(**task_document)
