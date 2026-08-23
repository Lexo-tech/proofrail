from pydantic import BaseModel, ConfigDict, Field


class StandardAgentInput(BaseModel):
    task_id: str = Field(..., min_length=1)
    requirements: list[str]
    acceptance_criteria: list[str]
    constraints: list[str]
    input: dict = Field(default_factory=dict)


class StandardAgentOutput(BaseModel):
    task_id: str = Field(..., min_length=1)
    agent_id: str = Field(..., min_length=1)
    status: str = Field(..., min_length=1)
    deliverables: list[str]
    artifacts: list[str]
    metadata: dict = Field(default_factory=dict)

    model_config = ConfigDict(extra="forbid")
