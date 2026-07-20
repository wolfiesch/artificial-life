"""Resumable matched-seed cohort execution over immutable run artifacts."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .experiment_runner import execute_experiment
from .experiments import ExperimentSpec, InterventionSpec
from .reference_case import load_reference_case
from .run_artifact import read_run_artifact, write_run_artifact
from .trajectory import artifact_sha256

COHORT_CONFIG_SCHEMA = "alien-garden-matched-cohort-config-v0.1"
COHORT_SPEC_SCHEMA = "alien-garden-matched-cohort-spec-v0.1"
COHORT_SUMMARY_SCHEMA = "alien-garden-matched-cohort-summary-v0.1"


@dataclass(frozen=True, slots=True)
class ConditionSpec:
    """One named condition applied to every seed in a matched cohort."""

    name: str
    interventions: tuple[InterventionSpec, ...]

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("condition name must be non-empty")
        if tuple(item.step for item in self.interventions) != tuple(
            sorted(item.step for item in self.interventions)
        ):
            raise ValueError("condition interventions must be ordered by step")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "interventions": [item.to_dict() for item in self.interventions],
        }


@dataclass(frozen=True, slots=True)
class MatchedCohortSpec:
    """A complete Cartesian pairing of conditions with the same seed cohort."""

    name: str
    case_id: str
    case_sha256: str
    steps: int
    checkpoints: tuple[int, ...]
    seeds: tuple[int, ...]
    conditions: tuple[ConditionSpec, ...]

    def __post_init__(self) -> None:
        if not self.name or not self.case_id:
            raise ValueError("cohort name and case_id must be non-empty")
        if len(self.case_sha256) != 64:
            raise ValueError("case_sha256 must be a SHA-256 value")
        if not self.seeds or self.seeds != tuple(sorted(set(self.seeds))):
            raise ValueError("cohort seeds must be non-empty, unique, and ordered")
        if any(seed < 0 for seed in self.seeds):
            raise ValueError("cohort seeds must be non-negative")
        if len(self.conditions) < 2:
            raise ValueError("a matched cohort requires at least two conditions")
        names = tuple(condition.name for condition in self.conditions)
        if len(set(names)) != len(names):
            raise ValueError("cohort condition names must be unique")
        for condition in self.conditions:
            ExperimentSpec(
                case_id=self.case_id,
                case_sha256=self.case_sha256,
                condition=condition.name,
                seed=self.seeds[0],
                steps=self.steps,
                checkpoints=self.checkpoints,
                interventions=condition.interventions,
            )

    @property
    def cohort_id(self) -> str:
        return hashlib.sha256(self.canonical_document).hexdigest()

    @property
    def canonical_document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def experiments(self) -> tuple[ExperimentSpec, ...]:
        return tuple(
            ExperimentSpec(
                case_id=self.case_id,
                case_sha256=self.case_sha256,
                condition=condition.name,
                seed=seed,
                steps=self.steps,
                checkpoints=self.checkpoints,
                interventions=condition.interventions,
            )
            for seed in self.seeds
            for condition in self.conditions
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": COHORT_SPEC_SCHEMA,
            "name": self.name,
            "case_id": self.case_id,
            "case_sha256": self.case_sha256,
            "steps": self.steps,
            "checkpoints": list(self.checkpoints),
            "seeds": list(self.seeds),
            "conditions": [condition.to_dict() for condition in self.conditions],
        }


@dataclass(frozen=True, slots=True)
class LoadedCohort:
    spec: MatchedCohortSpec
    case_path: Path


@dataclass(frozen=True, slots=True)
class CohortRunResult:
    """Observed resume behavior and immutable summary location."""

    cohort_id: str
    created: int
    resumed: int
    summary_path: Path
    run_paths: tuple[Path, ...]


def load_cohort_config(path: str | Path) -> LoadedCohort:
    """Load a user-facing cohort config and bind it to exact case bytes."""

    source = Path(path)
    values = json.loads(source.read_bytes())
    expected = {
        "schema_version",
        "name",
        "case",
        "steps",
        "checkpoints",
        "seeds",
        "conditions",
    }
    if not isinstance(values, dict) or set(values) != expected:
        raise ValueError("cohort config has unexpected or missing keys")
    if values["schema_version"] != COHORT_CONFIG_SCHEMA:
        raise ValueError("unsupported cohort config schema_version")
    case_path = (source.parent / str(values["case"])).resolve()
    case_document = case_path.read_bytes()
    case = load_reference_case(case_path)
    conditions = []
    for item in values["conditions"]:
        if set(item) != {"name", "interventions"}:
            raise ValueError("cohort condition has unexpected or missing keys")
        conditions.append(
            ConditionSpec(
                name=str(item["name"]),
                interventions=tuple(
                    InterventionSpec.from_dict(intervention)
                    for intervention in item["interventions"]
                ),
            )
        )
    spec = MatchedCohortSpec(
        name=str(values["name"]),
        case_id=case.identifier,
        case_sha256=hashlib.sha256(case_document).hexdigest(),
        steps=int(values["steps"]),
        checkpoints=tuple(int(step) for step in values["checkpoints"]),
        seeds=tuple(int(seed) for seed in values["seeds"]),
        conditions=tuple(conditions),
    )
    return LoadedCohort(spec=spec, case_path=case_path)


def run_matched_cohort(
    config_path: str | Path,
    output_directory: str | Path,
    *,
    project_root: str | Path | None = None,
) -> CohortRunResult:
    """Run or resume every condition for every seed in a matched cohort."""

    loaded = load_cohort_config(config_path)
    destination = Path(output_directory)
    runs_directory = destination / "runs"
    runs_directory.mkdir(parents=True, exist_ok=True)
    _write_or_verify(destination / "cohort.json", loaded.spec.canonical_document)

    created = 0
    resumed = 0
    run_paths = []
    run_summaries = []
    for experiment in loaded.spec.experiments:
        artifact_path = runs_directory / f"{experiment.run_id}.agrun"
        if artifact_path.exists():
            artifact = read_run_artifact(artifact_path)
            if artifact.spec.canonical_document != experiment.canonical_document:
                raise ValueError("existing run artifact does not match the cohort")
            resumed += 1
        else:
            artifact = execute_experiment(
                experiment,
                loaded.case_path,
                project_root=project_root,
            )
            write_run_artifact(artifact_path, artifact)
            created += 1
        run_paths.append(artifact_path)
        run_summaries.append(
            {
                "run_id": experiment.run_id,
                "condition": experiment.condition,
                "seed": experiment.seed,
                "artifact": f"runs/{artifact_path.name}",
                "artifact_sha256": artifact_sha256(artifact_path),
                "final_state_sha256": artifact.states[-1].state_sha256,
                "evidence_level": artifact.evidence.level.value,
            }
        )
    summary = {
        "schema_version": COHORT_SUMMARY_SCHEMA,
        "cohort_id": loaded.spec.cohort_id,
        "matched_seeds": list(loaded.spec.seeds),
        "conditions": [condition.name for condition in loaded.spec.conditions],
        "runs": run_summaries,
    }
    summary_path = destination / "summary.json"
    _write_or_verify(summary_path, _canonical_json(summary))
    return CohortRunResult(
        cohort_id=loaded.spec.cohort_id,
        created=created,
        resumed=resumed,
        summary_path=summary_path,
        run_paths=tuple(run_paths),
    )


def _write_or_verify(path: Path, payload: bytes) -> None:
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"existing {path.name} does not match the requested cohort")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False
        ) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.link(temporary_path, path)
    except FileExistsError:
        if path.read_bytes() != payload:
            raise ValueError(f"existing {path.name} does not match the requested cohort")
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )
