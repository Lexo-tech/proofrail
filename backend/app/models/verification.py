from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.models.work_package import WorkPackageCreate


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class VerificationStatus(str, Enum):
    pending = "pending"
    verified = "verified"
    failed = "failed"
    review = "review"


class FinalVerificationStatus(str, Enum):
    verified = "VERIFIED"
    failed = "FAILED"
    review = "REVIEW"


class RequirementResultStatus(str, Enum):
    passed = "pass"
    failed = "fail"
    unable_to_verify = "unable_to_verify"


class RequirementResult(BaseModel):
    criterion: str = Field(..., min_length=1)
    status: RequirementResultStatus
    score: float = Field(..., ge=0, le=100)
    evidence: str | None = None
    reason: str | None = None
    mandatory: bool = True
    critical: bool = False


class CheckerResult(BaseModel):
    checker: str
    status: str
    score: float = Field(..., ge=0, le=100)
    results: list[RequirementResult] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class VerificationCreate(BaseModel):
    work_package: WorkPackageCreate


class Verification(BaseModel):
    verification_id: str = Field(default_factory=lambda: str(uuid4()))
    task_id: str
    work_id: str
    agent_id: str
    status: VerificationStatus = VerificationStatus.pending
    score: float = Field(default=0, ge=0, le=100)
    overall_score: float = Field(default=0, ge=0, le=100)
    passed_count: int = Field(default=0, ge=0)
    failed_count: int = Field(default=0, ge=0)
    unable_to_verify_count: int = Field(default=0, ge=0)
    passed_checks: int = Field(default=0, ge=0)
    failed_checks: int = Field(default=0, ge=0)
    unresolved_checks: int = Field(default=0, ge=0)
    final_status: FinalVerificationStatus = FinalVerificationStatus.review
    failure_reasons: list[str] = Field(default_factory=list)
    unresolved_results: list[RequirementResult] = Field(default_factory=list)
    requirement_results: list[RequirementResult] = Field(default_factory=list)
    test_results: dict[str, str] = Field(default_factory=dict)
    evidence: list[str] = Field(default_factory=list)
    checker_results: list[CheckerResult] = Field(default_factory=list)
    evidence_package: dict = Field(default_factory=dict)
    evidence_hash: str | None = None
    resubmission_of: str | None = None
    revision_number: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=utc_now)

    model_config = ConfigDict(from_attributes=True)
