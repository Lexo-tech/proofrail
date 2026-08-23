from __future__ import annotations

import logging
import asyncio
from datetime import datetime
from typing import Any

import httpx

from app.config import get_settings
from app.models.agent import Agent
from app.models.task import Task


logger = logging.getLogger(__name__)


def build_webforge_job(task: Task, agent: Agent) -> dict[str, Any]:
    settings = get_settings()
    return {
        "task_id": task.task_id,
        "client_agent_id": task.client_id,
        "developer_agent_id": agent.agent_id,
        "title": task.title,
        "description": task.description,
        "requirements": task.requirements,
        "acceptance_criteria": task.acceptance_criteria,
        "budget": {"amount": task.budget, "currency": "USD"},
        "deadline": task.deadline.isoformat() if isinstance(task.deadline, datetime) else str(task.deadline),
        "status": task.status.value if hasattr(task.status, "value") else str(task.status),
        "created_at": task.created_at.isoformat() if isinstance(task.created_at, datetime) else str(task.created_at),
        "updated_at": task.updated_at.isoformat() if isinstance(task.updated_at, datetime) else str(task.updated_at),
        "proofrail_url": settings.public_proofrail_url,
    }


async def deliver_job_to_webforge(task: Task, agent: Agent) -> dict[str, Any]:
    settings = get_settings()
    endpoint = (agent.endpoint or settings.webforge_url).rstrip("/")
    if not endpoint:
        raise ValueError("Developer agent endpoint is not configured")

    job = build_webforge_job(task, agent)
    logger.info("[PROOFRAIL] Delivering task %s to WebForge at %s/jobs", task.task_id, endpoint)
    last_error: Exception | None = None
    for attempt in range(1, 4):
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{endpoint}/jobs",
                    json=job,
                    headers={"X-API-Key": settings.webforge_api_key},
                )
                response.raise_for_status()
                delivered = response.json()

                accept = await client.post(
                    f"{endpoint}/jobs/{task.task_id}/accept",
                    headers={"X-API-Key": settings.webforge_api_key},
                )
                accept.raise_for_status()

            logger.info("[PROOFRAIL] WebForge accepted task %s", task.task_id)
            return {"delivery": delivered, "acceptance": accept.json()}
        except Exception as exc:
            last_error = exc
            logger.warning("[PROOFRAIL] WebForge delivery attempt %s failed for %s: %s", attempt, task.task_id, exc)
            if attempt < 3:
                await asyncio.sleep(1)
    raise RuntimeError(f"WebForge delivery failed after 3 attempts: {last_error}") from last_error
