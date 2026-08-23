from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DeveloperStatus(str, Enum):
    active = "active"
    inactive = "inactive"
    suspended = "suspended"


class DeveloperCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3)
    wallet_address: str | None = None


class Developer(BaseModel):
    developer_id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    email: str
    wallet_address: str | None = None
    status: DeveloperStatus = DeveloperStatus.active
    created_at: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(from_attributes=True)
