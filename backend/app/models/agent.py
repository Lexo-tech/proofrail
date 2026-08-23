from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AgentStatus(str, Enum):
    active = "active"
    inactive = "inactive"
    suspended = "suspended"


class AgentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    developer_id: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    capabilities: list[str] = Field(default_factory=list)
    input_schema: dict = Field(default_factory=dict)
    output_schema: dict = Field(default_factory=dict)
    endpoint: str = Field(..., min_length=1)
    agent_type: str = Field(default="general", min_length=1, max_length=80)
    version: str = Field(default="1.0.0", min_length=1, max_length=40)


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, min_length=1)
    capabilities: list[str] | None = None
    input_schema: dict | None = None
    output_schema: dict | None = None
    endpoint: str | None = Field(default=None, min_length=1)
    version: str | None = Field(default=None, min_length=1, max_length=40)


class AgentMatchRequest(BaseModel):
    requirements: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)


class Agent(BaseModel):
    agent_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    developer_id: str
    agent_type: str
    description: str
    capabilities: list[str]
    input_schema: dict
    output_schema: dict
    endpoint: str
    status: AgentStatus = AgentStatus.active
    created_at: datetime = Field(default_factory=utc_now)
    version: str = "1.0.0"
    pricing: dict = Field(default_factory=dict)
    payment_config: dict = Field(default_factory=dict)
    reputation_score: float = Field(default=0, ge=0, le=100)
    verified_jobs: int = Field(default=0, ge=0)
    successful_jobs: int = Field(default=0, ge=0)
    failed_jobs: int = Field(default=0, ge=0)
    success_rate: float = Field(default=0, ge=0, le=100)
    average_verification_score: float = Field(default=0, ge=0, le=100)
    security_failures: int = Field(default=0, ge=0)

    model_config = ConfigDict(from_attributes=True)
