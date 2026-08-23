from collections.abc import Iterable

from app.models.reputation import AgentReputation
from app.models.verification import FinalVerificationStatus, RequirementResultStatus, Verification


def calculate_reputation(agent_id: str, verifications: Iterable[Verification]) -> AgentReputation:
    records = [verification for verification in verifications if verification.agent_id == agent_id]
    successful = sum(record.final_status == FinalVerificationStatus.verified for record in records)
    failed = sum(record.final_status == FinalVerificationStatus.failed for record in records)
    completed = successful + failed
    scores = [record.overall_score for record in records if record.final_status != FinalVerificationStatus.review]
    security_failures = sum(
        1
        for record in records
        for checker in record.checker_results
        if checker.checker == "security"
        and any(result.status == RequirementResultStatus.failed for result in checker.results)
    )
    success_rate = round(successful / completed * 100, 2) if completed else 0
    average_score = round(sum(scores) / len(scores), 2) if scores else 0
    reputation_score = round(max(0, success_rate * 0.6 + average_score * 0.4 - security_failures * 10), 2)
    return AgentReputation(
        agent_id=agent_id,
        reputation_score=reputation_score,
        verified_jobs=successful,
        successful_jobs=successful,
        failed_jobs=failed,
        success_rate=success_rate,
        average_verification_score=average_score,
        security_failures=security_failures,
    )


async def refresh_agent_reputation(db, agent_id: str) -> AgentReputation:
    documents = [document async for document in db.verifications.find({"agent_id": agent_id}, {"_id": 0})]
    records = [Verification(**document) for document in documents]
    reputation = calculate_reputation(agent_id, records)
    await db.agents.update_one(
        {"agent_id": agent_id},
        {"$set": reputation.model_dump(mode="json")},
    )
    return reputation
