from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from app.models.task import Task
from app.models.verification import RequirementResult, RequirementResultStatus
from app.models.work_package import WorkPackage


class VerificationChecker(Protocol):
    name: str

    def check(
        self,
        task: Task,
        requirements: Sequence[str],
        acceptance_criteria: Sequence[str],
        work_package: WorkPackage,
    ) -> list[RequirementResult]: ...


class Verifier(Protocol):
    def verify(
        self,
        task: Task,
        requirements: Sequence[str],
        acceptance_criteria: Sequence[str],
        work_package: WorkPackage,
    ) -> list[RequirementResult]: ...


def _is_mandatory(criterion: str) -> bool:
    lowered = criterion.strip().lower()
    return not (lowered.startswith("optional:") or lowered.startswith("[optional]"))


def _clean_criterion(criterion: str) -> str:
    for prefix in ("mandatory:", "optional:", "[mandatory]", "[optional]"):
        if criterion.strip().lower().startswith(prefix):
            return criterion.strip()[len(prefix):].strip()
    return criterion.strip()


def _local_artifact_paths(work_package: WorkPackage) -> list[Path]:
    paths: list[Path] = []
    for artifact in work_package.artifacts:
        if not artifact.startswith(("http://", "https://")):
            paths.append(Path(artifact))
    return paths


def _check_criterion(criterion: str, work_package: WorkPackage) -> RequirementResult:
    mandatory = _is_mandatory(criterion)
    clean_criterion = _clean_criterion(criterion)
    lowered = clean_criterion.lower()
    local_paths = _local_artifact_paths(work_package)

    if "metadata" in lowered:
        key = next((key for key in work_package.metadata if key.lower() in lowered), None)
        if key:
            present = bool(work_package.metadata[key])
            return RequirementResult(
                criterion=clean_criterion,
                mandatory=mandatory,
                status=RequirementResultStatus.passed if present else RequirementResultStatus.failed,
                score=100 if present else 0,
                evidence=f"metadata[{key}] is present" if present else f"metadata[{key}] is empty or missing",
                reason="Required metadata was found." if present else "Required metadata is missing.",
            )
        return RequirementResult(
            criterion=clean_criterion,
            mandatory=mandatory,
            status=RequirementResultStatus.passed if work_package.metadata else RequirementResultStatus.failed,
            score=100 if work_package.metadata else 0,
            evidence="Work package metadata is present." if work_package.metadata else "Work package metadata is empty.",
            reason="Metadata exists." if work_package.metadata else "The work package has no metadata.",
        )

    if "deliverable" in lowered:
        matches = [item for item in work_package.deliverables if item.strip()]
        return RequirementResult(
            criterion=clean_criterion,
            mandatory=mandatory,
            status=RequirementResultStatus.passed if matches else RequirementResultStatus.failed,
            score=100 if matches else 0,
            evidence=f"{len(matches)} deliverable(s) submitted." if matches else "No deliverables submitted.",
            reason="At least one deliverable was submitted." if matches else "The work package has no deliverables.",
        )

    if "file exists" in lowered or "required file" in lowered:
        if not local_paths:
            return RequirementResult(
                criterion=clean_criterion,
                mandatory=mandatory,
                status=RequirementResultStatus.unable_to_verify,
                score=0,
                evidence="No local file path was submitted for inspection.",
                reason="File existence cannot be checked for remote artifact references.",
            )
        existing = [path for path in local_paths if path.exists()]
        return RequirementResult(
            criterion=clean_criterion,
            mandatory=mandatory,
            status=RequirementResultStatus.passed if len(existing) == len(local_paths) else RequirementResultStatus.failed,
            score=100 if len(existing) == len(local_paths) else 0,
            evidence="All submitted local files exist." if len(existing) == len(local_paths) else "One or more submitted local files do not exist.",
            reason="Required files were found." if len(existing) == len(local_paths) else "A required file is missing.",
        )

    if "artifact" in lowered:
        if not work_package.artifacts:
            return RequirementResult(
                criterion=clean_criterion,
                mandatory=mandatory,
                status=RequirementResultStatus.failed,
                score=0,
                evidence="No artifacts submitted.",
                reason="The work package has no artifacts.",
            )
        existing = [path for path in local_paths if path.exists()]
        remote = len(work_package.artifacts) - len(local_paths)
        if existing and len(existing) == len(local_paths):
            return RequirementResult(
                criterion=clean_criterion,
                mandatory=mandatory,
                status=RequirementResultStatus.passed,
                score=100,
                evidence=f"{len(existing)} local artifact(s) exist.",
                reason="All submitted local artifacts were found.",
            )
        if remote or not local_paths:
            return RequirementResult(
                criterion=clean_criterion,
                mandatory=mandatory,
                status=RequirementResultStatus.unable_to_verify,
                score=0,
                evidence="Artifact references were submitted, but their contents were not inspected.",
                reason="Remote or non-file artifacts require an external verifier.",
            )
        return RequirementResult(
            criterion=clean_criterion,
            mandatory=mandatory,
            status=RequirementResultStatus.failed,
            score=0,
            evidence="One or more local artifact paths do not exist.",
            reason="A required artifact is missing.",
        )

    extension = next((suffix for suffix in (".html", ".css", ".js", ".py", ".json", ".pdf", ".zip") if suffix in lowered), None)
    if extension:
        candidates = work_package.artifacts + work_package.deliverables
        matches = [item for item in candidates if item.lower().endswith(extension)]
        return RequirementResult(
            criterion=clean_criterion,
            mandatory=mandatory,
            status=RequirementResultStatus.passed if matches else RequirementResultStatus.failed,
            score=100 if matches else 0,
            evidence=f"Matching {extension} file reference found." if matches else f"No {extension} file reference found.",
            reason="Expected file type is represented in the submission." if matches else "The expected file type was not submitted.",
        )

    return RequirementResult(
        criterion=clean_criterion,
        mandatory=mandatory,
        status=RequirementResultStatus.unable_to_verify,
        score=0,
        evidence="No deterministic check applies to this criterion.",
        reason="This criterion requires subjective or external verification.",
    )


class DeterministicVerifier:
    def verify(
        self,
        task: Task,
        requirements: Sequence[str],
        acceptance_criteria: Sequence[str],
        work_package: WorkPackage,
    ) -> list[RequirementResult]:
        del task, requirements
        return [_check_criterion(criterion, work_package) for criterion in acceptance_criteria]


class RequirementChecker:
    name = "requirement"

    def check(
        self,
        task: Task,
        requirements: Sequence[str],
        acceptance_criteria: Sequence[str],
        work_package: WorkPackage,
    ) -> list[RequirementResult]:
        del task
        criteria = list(dict.fromkeys([*requirements, *acceptance_criteria]))
        return [_check_criterion(criterion, work_package) for criterion in criteria]
