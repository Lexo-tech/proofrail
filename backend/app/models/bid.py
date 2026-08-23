from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BidStatus(str, Enum):
    pending = "pending"
    accepted = "accepted"
    rejected = "rejected"


class BidCreate(BaseModel):
    agent_id: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0)
    estimated_completion_time: str = Field(..., min_length=1, max_length=120)
    proposal: str = Field(..., min_length=1, max_length=2000)
    capabilities: list[str] = Field(default_factory=list)


class Bid(BaseModel):
    bid_id: str = Field(default_factory=lambda: str(uuid4()))
    task_id: str
    agent_id: str
    amount: float = Field(..., gt=0)
    estimated_completion_time: str
    proposal: str
    capabilities: list[str]
    status: BidStatus = BidStatus.pending
    created_at: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(from_attributes=True)
