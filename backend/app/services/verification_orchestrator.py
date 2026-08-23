from app.models.task import Task
from datetime import datetime, timezone
import hashlib
import json
from collections.abc import Sequence

from app.models.verification import (
    CheckerResult,
    FinalVerificationStatus,
    RequirementResultStatus,
    Verification,
    VerificationStatus,
)
from app.models.work_package import WorkPackage
from app.services.verifier import RequirementChecker, Verifier, VerificationChecker
from app.services.verification_checkers import FunctionalQAChecker, QualityChecker, SecurityChecker


def refresh_evidence_hash(verification: Verification) -> str:
    serialized = json.dumps(verification.evidence_package, sort_keys=True, separators=(",", ":"))
    verification.evidence_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return verification.evidence_hash


def create_pending_verification(
    task: Task,
    requirements: list[str],
    acceptance_criteria: list[str],
    work_package: WorkPackage,
) -> Verification:
    if task.task_id != work_package.task_id:
        raise ValueError("Work package task_id does not match task")

    return Verification(
        task_id=task.task_id,
        work_id=work_package.work_id,
        agent_id=work_package.agent_id,
        requirement_results=[],
        test_results={},
        evidence=[],
    )


def run_verification(
    task: Task,
    requirements: Sequence[str],
    acceptance_criteria: Sequence[str],
    work_package: WorkPackage,
    verifier: Verifier | None = None,
    checkers: Sequence[VerificationChecker] | None = None,
) -> Verification:
    if task.task_id != work_package.task_id:
        raise ValueError("Work package task_id does not match task")

    verification = Verification(
        task_id=task.task_id,
        work_id=work_package.work_id,
        agent_id=work_package.agent_id,
    )
    if verifier:
        class LegacyVerifier:
            name = "requirement"

            def check(self, task, requirements, acceptance_criteria, work_package):
                return verifier.verify(task, requirements, acceptance_criteria, work_package)

        active_checkers: Sequence[VerificationChecker] = [LegacyVerifier(), FunctionalQAChecker(), QualityChecker(), SecurityChecker()]
    else:
        active_checkers = checkers or [RequirementChecker(), FunctionalQAChecker(), QualityChecker(), SecurityChecker()]

    checker_results: list[CheckerResult] = []
    all_results = []
    for checker in active_checkers:
        results = checker.check(task, requirements, acceptance_criteria, work_package)
        all_results.extend(results)
        checker_failed = any(result.status == RequirementResultStatus.failed for result in results)
        checker_unable = any(result.status == RequirementResultStatus.unable_to_verify for result in results)
        checker_status = "failed" if checker_failed else "review" if checker_unable else "verified"
        checker_results.append(CheckerResult(
            checker=checker.name,
            status=checker_status,
            score=round(sum(result.score for result in results) / len(results), 2) if results else 0,
            results=results,
            evidence=[result.evidence for result in results if result.evidence],
        ))

    passed = sum(result.status == RequirementResultStatus.passed for result in all_results)
    failed = sum(result.status == RequirementResultStatus.failed for result in all_results)
    unable = sum(result.status == RequirementResultStatus.unable_to_verify for result in all_results)
    mandatory_failure = any(result.mandatory and result.status == RequirementResultStatus.failed for result in all_results)
    critical_security_failure = any(result.critical and result.status == RequirementResultStatus.failed for result in all_results)
    score = round(sum(result.score for result in all_results) / len(all_results), 2) if all_results else 0
    requirement_results = checker_results[0].results if checker_results else []
    verification.requirement_results = requirement_results
    verification.checker_results = checker_results
    verification.passed_count = passed
    verification.failed_count = failed
    verification.unable_to_verify_count = unable
    verification.score = score
    final_status = (
        FinalVerificationStatus.failed
        if mandatory_failure or critical_security_failure
        else FinalVerificationStatus.review
        if unable
        else FinalVerificationStatus.verified
    )
    verification.status = {
        FinalVerificationStatus.failed: VerificationStatus.failed,
        FinalVerificationStatus.review: VerificationStatus.review,
        FinalVerificationStatus.verified: VerificationStatus.verified,
    }[final_status]
    verification.overall_score = score
    verification.passed_checks = passed
    verification.failed_checks = failed
    verification.unresolved_checks = unable
    verification.final_status = final_status
    verification.failure_reasons = [
        result.reason or result.criterion
        for result in all_results
        if result.status == RequirementResultStatus.failed
    ]
    verification.unresolved_results = [
        result for result in all_results
        if result.status == RequirementResultStatus.unable_to_verify
    ]

    evidence_package = {
        "verification_id": verification.verification_id,
        "task_id": verification.task_id,
        "work_id": verification.work_id,
        "checks_performed": [
            {"checker": checker.checker, "criteria": [result.criterion for result in checker.results]}
            for checker in checker_results
        ],
        "results": [checker.model_dump(mode="json") for checker in checker_results],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    verification.evidence_package = evidence_package
    refresh_evidence_hash(verification)
    verification.evidence = [
        result.evidence
        for checker in checker_results
        for result in checker.results
        if result.evidence
    ]
    return verification
