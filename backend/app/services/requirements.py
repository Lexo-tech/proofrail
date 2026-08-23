import json
from abc import ABC, abstractmethod

import httpx
from pydantic import ValidationError

from app.config import get_settings
from app.models.requirement import TaskSpecification


class RequirementAgentError(Exception):
    pass


class RequirementProvider(ABC):
    @abstractmethod
    async def analyze(self, description: str) -> str:
        pass


class OpenAIRequirementProvider(RequirementProvider):
    async def analyze(self, description: str) -> str:
        settings = get_settings()
        if not settings.requirement_agent_api_key:
            raise RequirementAgentError("Requirement Agent provider API key is not configured")

        async with httpx.AsyncClient(timeout=settings.requirement_agent_timeout_seconds) as client:
            response = await client.post(
                f"{settings.requirement_agent_base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.requirement_agent_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.requirement_agent_model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Convert freelance project requests into strict JSON. "
                                "Return only an object with keys: summary, functional_requirements, "
                                "technical_requirements, deliverables, constraints, acceptance_criteria, "
                                "verification_plan. List fields must be arrays of strings. "
                                "Do not decide whether submitted work is successful."
                            ),
                        },
                        {"role": "user", "content": description},
                    ],
                },
            )

        if response.status_code >= 400:
            raise RequirementAgentError("Requirement Agent provider request failed")

        body = response.json()
        try:
            return str(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise RequirementAgentError("Requirement Agent provider returned an unexpected response") from exc


class MockRequirementProvider(RequirementProvider):
    async def analyze(self, description: str) -> str:
        return json.dumps({
            "summary": description.strip(),
            "functional_requirements": [
                "Implement the requested functionality",
                "Deliver all requested user-facing sections",
            ],
            "technical_requirements": ["Responsive implementation", "Use maintainable source files"],
            "deliverables": ["Working implementation", "Source files"],
            "constraints": [],
            "acceptance_criteria": ["Requested functionality is present", "Deliverables are present"],
            "verification_plan": ["Inspect deliverables", "Run the project checks"],
        })


def get_requirement_provider() -> RequirementProvider:
    if get_settings().requirement_agent_provider == "mock":
        return MockRequirementProvider()
    if get_settings().requirement_agent_provider != "openai":
        raise RequirementAgentError("Unsupported Requirement Agent provider")
    return OpenAIRequirementProvider()


def parse_task_specification(raw_response: str) -> TaskSpecification:
    try:
        parsed = json.loads(raw_response)
    except json.JSONDecodeError:
        parsed = _extract_json_object(raw_response)

    if "task_specification" in parsed:
        parsed = parsed["task_specification"]

    try:
        return TaskSpecification.model_validate(parsed)
    except ValidationError as exc:
        raise RequirementAgentError("Requirement Agent returned malformed structured output") from exc


def _extract_json_object(raw_response: str) -> dict:
    start = raw_response.find("{")
    end = raw_response.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise RequirementAgentError("Requirement Agent returned non-JSON output")

    try:
        parsed = json.loads(raw_response[start : end + 1])
    except json.JSONDecodeError as exc:
        raise RequirementAgentError("Requirement Agent returned invalid JSON output") from exc

    if not isinstance(parsed, dict):
        raise RequirementAgentError("Requirement Agent returned invalid structured output")
    return parsed
