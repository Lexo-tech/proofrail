from fastapi import APIRouter, Depends, HTTPException, status

from app.models.requirement import RequirementAnalysisRequest, RequirementAnalysisResponse
from app.services.requirements import (
    RequirementAgentError,
    RequirementProvider,
    get_requirement_provider,
    parse_task_specification,
)


router = APIRouter(prefix="/requirements", tags=["requirements"])


@router.post("/analyze", response_model=RequirementAnalysisResponse)
async def analyze_requirements(
    payload: RequirementAnalysisRequest,
    provider: RequirementProvider = Depends(get_requirement_provider),
) -> RequirementAnalysisResponse:
    try:
        raw_response = await provider.analyze(payload.description)
        task_specification = parse_task_specification(raw_response)
    except RequirementAgentError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    return RequirementAnalysisResponse(task_specification=task_specification)
