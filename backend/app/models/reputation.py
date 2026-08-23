from pydantic import BaseModel, Field


class AgentReputation(BaseModel):
    agent_id: str
    reputation_score: float = Field(default=0, ge=0, le=100)
    verified_jobs: int = Field(default=0, ge=0)
    successful_jobs: int = Field(default=0, ge=0)
    failed_jobs: int = Field(default=0, ge=0)
    success_rate: float = Field(default=0, ge=0, le=100)
    average_verification_score: float = Field(default=0, ge=0, le=100)
    security_failures: int = Field(default=0, ge=0)
