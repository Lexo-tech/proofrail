from pydantic import BaseModel, ConfigDict, Field


class RequirementAnalysisRequest(BaseModel):
    description: str = Field(..., min_length=1)

    model_config = ConfigDict(str_strip_whitespace=True)


class TaskSpecification(BaseModel):
    summary: str = Field(..., min_length=1)
    functional_requirements: list[str]
    technical_requirements: list[str]
    deliverables: list[str]
    constraints: list[str]
    acceptance_criteria: list[str]
    verification_plan: list[str]


class RequirementAnalysisResponse(BaseModel):
    task_specification: TaskSpecification
