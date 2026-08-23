import re
from typing import ClassVar

from app.models.task import Task
from app.models.verification import RequirementResult, RequirementResultStatus
from app.models.work_package import WorkPackage
from app.services.verifier import (
    VerificationChecker,
    _local_artifact_paths,
)


def _result(
    criterion: str,
    status: RequirementResultStatus,
    evidence: str,
    reason: str,
    *,
    mandatory: bool = True,
    critical: bool = False,
) -> RequirementResult:
    return RequirementResult(
        criterion=criterion,
        status=status,
        score=100 if status == RequirementResultStatus.passed else 0,
        evidence=evidence,
        reason=reason,
        mandatory=mandatory,
        critical=critical,
    )


class FunctionalQAChecker:
    name = "functional_qa"

    def check(self, task: Task, requirements, acceptance_criteria, work_package: WorkPackage) -> list[RequirementResult]:
        del task, requirements, acceptance_criteria
        if not work_package.artifacts:
            return [_result("Functional artifacts", RequirementResultStatus.failed, "No artifacts submitted.", "Functional behavior cannot be checked without artifacts.")]
        paths = _local_artifact_paths(work_package)
        if not paths:
            return [_result("Functional artifacts", RequirementResultStatus.unable_to_verify, "Only remote artifact references were submitted.", "Functional behavior requires an executable or inspectable local artifact.")]
        missing = [str(path) for path in paths if not path.exists()]
        if missing:
            return [_result("Functional artifacts", RequirementResultStatus.failed, f"Missing local artifacts: {', '.join(missing)}.", "One or more submitted artifacts do not exist.")]
        return [_result("Functional artifacts", RequirementResultStatus.passed, "All submitted local artifacts exist.", "Only artifact presence was verified; behavior was not executed.")]


class QualityChecker:
    name = "quality"

    def check(self, task: Task, requirements, acceptance_criteria, work_package: WorkPackage) -> list[RequirementResult]:
        del task, requirements
        results = [
            _result(
                "Required deliverables",
                RequirementResultStatus.passed if work_package.deliverables else RequirementResultStatus.failed,
                f"{len(work_package.deliverables)} deliverable(s) submitted." if work_package.deliverables else "No deliverables submitted.",
                "Deliverables are present." if work_package.deliverables else "The submission is incomplete because it has no deliverables.",
            ),
            _result(
                "Submission metadata",
                RequirementResultStatus.passed if work_package.metadata else RequirementResultStatus.unable_to_verify,
                "Submission metadata is present." if work_package.metadata else "No submission metadata was provided.",
                "Basic submission consistency can be checked." if work_package.metadata else "Metadata-dependent quality checks cannot be completed.",
            ),
        ]
        if any(word in " ".join(acceptance_criteria).lower() for word in ("polished", "high quality", "user friendly", "aesthetic")):
            results.append(_result("Subjective quality", RequirementResultStatus.unable_to_verify, "No subjective quality assessment was performed.", "Subjective quality requires human or future AI review."))
        return results


class SecurityChecker:
    name = "security"
    secret_patterns: ClassVar[tuple[re.Pattern[str], ...]] = (
        re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        re.compile(r"(?i)\b(?:api[_-]?key|password|secret)\s*[:=]\s*['\"][^'\"]+['\"]"),
    )

    def check(self, task: Task, requirements, acceptance_criteria, work_package: WorkPackage) -> list[RequirementResult]:
        del task, requirements, acceptance_criteria
        paths = _local_artifact_paths(work_package)
        if not paths:
            return [_result("Secret scan", RequirementResultStatus.unable_to_verify, "Remote artifacts were not downloaded or inspected.", "A local security scan cannot inspect remote references.")]
        findings: list[str] = []
        unreadable: list[str] = []
        for path in paths:
            if not path.exists() or not path.is_file():
                unreadable.append(str(path))
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")[:1_000_000]
            except OSError:
                unreadable.append(str(path))
                continue
            if any(pattern.search(content) for pattern in self.secret_patterns):
                findings.append(str(path))
        if findings:
            return [_result("Secret scan", RequirementResultStatus.failed, f"Secret-like values detected in: {', '.join(findings)}.", "Obvious secret-like content requires remediation before approval.", critical=True)]
        if unreadable:
            return [_result("Secret scan", RequirementResultStatus.unable_to_verify, f"Could not inspect: {', '.join(unreadable)}.", "Some artifacts could not be read by the basic scanner.")]
        return [_result("Secret scan", RequirementResultStatus.passed, "Inspected local artifacts for common secret patterns.", "No obvious API key or password-like pattern was detected.")]

