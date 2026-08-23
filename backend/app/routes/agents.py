from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database import get_database
from app.models.agent import Agent, AgentCreate, AgentMatchRequest, AgentStatus, AgentUpdate
from app.services.agent_matching import match_agents_by_capabilities, required_capabilities_from_requirements
from app.models.reputation import AgentReputation
from app.services.reputation import refresh_agent_reputation


router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("", response_model=Agent, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: AgentCreate,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Agent:
    agent = Agent(**payload.model_dump())
    await db.agents.insert_one(agent.model_dump(mode="json"))
    return agent


@router.get("", response_model=list[Agent])
async def list_agents(
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[Agent]:
    cursor = db.agents.find({}, {"_id": 0})
    return [Agent(**document) async for document in cursor]


@router.get("/search", response_model=list[dict])
async def search_agents(capability: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> list[dict]:
    agents = [Agent(**document) async for document in db.agents.find({}, {"_id": 0})]
    return [agent.model_dump(mode="json") for agent in agents if capability.lower() in {item.lower() for item in agent.capabilities}]


@router.get("/{agent_id}", response_model=Agent)
async def get_agent(
    agent_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Agent:
    document = await db.agents.find_one({"agent_id": agent_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    return Agent(**document)


@router.get("/{agent_id}/reputation", response_model=AgentReputation)
async def get_agent_reputation(agent_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> AgentReputation:
    document = await db.agents.find_one({"agent_id": agent_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Agent not found")
    return await refresh_agent_reputation(db, agent_id)


@router.patch("/{agent_id}", response_model=Agent)
async def update_agent(agent_id: str, payload: AgentUpdate, db: AsyncIOMotorDatabase = Depends(get_database)) -> Agent:
    document = await db.agents.find_one({"agent_id": agent_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Agent not found")
    changes = payload.model_dump(exclude_none=True)
    document.update(changes)
    await db.agents.update_one({"agent_id": agent_id}, {"$set": changes})
    return Agent(**document)


async def _set_agent_status(agent_id: str, new_status: AgentStatus, db: AsyncIOMotorDatabase) -> Agent:
    document = await db.agents.find_one({"agent_id": agent_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Agent not found")
    await db.agents.update_one({"agent_id": agent_id}, {"$set": {"status": new_status.value}})
    document["status"] = new_status.value
    return Agent(**document)


@router.post("/{agent_id}/enable", response_model=Agent)
async def enable_agent(agent_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Agent:
    return await _set_agent_status(agent_id, AgentStatus.active, db)


@router.post("/{agent_id}/disable", response_model=Agent)
async def disable_agent(agent_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Agent:
    return await _set_agent_status(agent_id, AgentStatus.inactive, db)


@router.post("/match", response_model=list[dict])
async def match_agents(payload: AgentMatchRequest, db: AsyncIOMotorDatabase = Depends(get_database)) -> list[dict]:
    requested = payload.required_capabilities or required_capabilities_from_requirements(payload.requirements)
    agents = [Agent(**document) async for document in db.agents.find({}, {"_id": 0})]
    return match_agents_by_capabilities(agents, requested)
