from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WorkStatus(str, Enum):
    submitted = "submitted"
    accepted = "accepted"
    rejected = "rejected"


class WorkPackageCreate(BaseModel):
    work_id: str | None = None
    task_id: str = Field(..., min_length=1)
    agent_id: str = Field(..., min_length=1)
    deliverables: list[str]
    artifacts: list[str]
    metadata: dict = Field(default_factory=dict)


class WorkPackage(BaseModel):
    work_id: str = Field(default_factory=lambda: str(uuid4()))
    task_id: str
    agent_id: str
    status: WorkStatus = WorkStatus.submitted
    deliverables: list[str]
    artifacts: list[str]
    metadata: dict = Field(default_factory=dict)
    submitted_at: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(from_attributes=True)
