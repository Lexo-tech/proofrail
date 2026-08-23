from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TaskStatus(str, Enum):
    pending = "pending"
    requirements_ready = "requirements_ready"
    matched = "matched"
    awaiting_client_approval = "awaiting_client_approval"
    payment_held = "payment_held"
    open = "open"
    assigned = "assigned"
    in_progress = "in_progress"
    submitted = "submitted"
    verifying = "verifying"
    verified = "verified"
    failed = "failed"
    revision_required = "revision_required"
    final_failed = "final_failed"
    rejected = "rejected"
    completed = "completed"
    accepted = "accepted"
    settled = "settled"


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1)
    requirements: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    budget: float = Field(..., gt=0)
    deadline: datetime
    client_id: str = Field(..., min_length=1)
    assigned_agent_id: str | None = None


class TaskAssignment(BaseModel):
    agent_id: str = Field(..., min_length=1)


class Task(BaseModel):
    task_id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    description: str
    requirements: list[str]
    acceptance_criteria: list[str]
    budget: float
    deadline: datetime
    client_id: str
    assigned_agent_id: str | None = None
    matched_agent_id: str | None = None
    matched_agent_endpoint: str | None = None
    status: TaskStatus = TaskStatus.pending
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    requirements_approved: bool = False
    requirements_approved_at: datetime | None = None
    requirements_approved_by: str | None = None
    client_accepted_at: datetime | None = None
    client_accepted_by: str | None = None
    lifecycle_history: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
