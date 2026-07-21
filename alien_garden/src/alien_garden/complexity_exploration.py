"""Complexity-guided, staged search for large coordinated patterns.

This lane is additive to the v0.2 explorer.  It keeps every early evaluation,
uses the six-axis raw-state descriptor during archive selection, and grants
longer runs only to eligible early-stage champions.  The retained regions and
changes remain engineering search proxies, not biological claims.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from .complexity import (
    COMPLEXITY_COMPONENTS,
    COMPLEXITY_GATES,
    ComplexityDescriptor,
    complexity_archive_cell,
    complexity_distance,
    descriptor_from_artifact,
    regional_channel_differentiation,
)
from .experiment_runner import execute_experiment
from .experiments import ExperimentSpec
from .exploration import CandidateGenotype, NumericRange
from .run_artifact import RunArtifact, read_run_artifact, write_run_artifact
from .trajectory import artifact_sha256

COMPLEXITY_EXPEDITION_SCHEMA = "alien-garden-complexity-expedition-v0.2"
COMPLEXITY_ARCHIVE_SCHEMA = "alien-garden-complexity-expedition-archive-v0.2"
COMPLEXITY_PROMOTION_PLAN_SCHEMA = "alien-garden-complexity-promotion-plan-v0.2"
COMPLEXITY_GENERATED_CASE_SCHEMA = (
    "alien-garden-complexity-generated-flow-lenia-case-v0.2"
)
COMPLEXITY_BENCHMARK_SCHEMA = "alien-garden-complexity-benchmark-v0.2"
SEARCH_PROOF_BOUNDARY = (
    "This development search selects saved candidate patterns using raw-state size, "
    "structure, channel-role, coordination, and sustainment proxies. It does not "
    "establish biological modules, organs, organisms, reproduction, adaptation, "
    "evolution, or open-endedness."
)


def _canonical(values: Any) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _seed(*parts: object) -> int:
    return int.from_bytes(hashlib.sha256(_canonical(list(parts))).digest()[:8], "big")


def _require_keys(values: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(values) != expected:
        raise ValueError(f"{label} keys must be exactly {sorted(expected)}")


@dataclass(frozen=True, slots=True)
class StageSchedule:
    """One declared simulation horizon and its normalized sampling phases."""

    steps: int
    checkpoints: tuple[int, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "checkpoints", tuple(self.checkpoints))
        if (
            self.steps < 1
            or len(self.checkpoints) < 5
            or self.checkpoints[0] != 0
            or self.checkpoints[-1] != self.steps
            or self.checkpoints != tuple(sorted(set(self.checkpoints)))
        ):
            raise ValueError(
                "stage checkpoints must be ordered, unique, span 0..steps, and "
                "provide at least five samples"
            )

    @property
    def normalized_phases(self) -> tuple[Fraction, ...]:
        return tuple(Fraction(step, self.steps) for step in self.checkpoints)

    def to_dict(self) -> dict[str, Any]:
        return {"steps": self.steps, "checkpoints": list(self.checkpoints)}

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> StageSchedule:
        _require_keys(values, {"steps", "checkpoints"}, "stage schedule")
        if not isinstance(values["checkpoints"], list):
            raise ValueError("stage checkpoints must be a list")
        return cls(
            int(values["steps"]),
            tuple(int(value) for value in values["checkpoints"]),
        )


@dataclass(frozen=True, slots=True)
class ComplexityExpeditionSpec:
    """Frozen contract for one six-axis, early-rejection expedition."""

    name: str
    reference_case_id: str
    reference_case_sha256: str
    seed: int
    budget: int
    archive_capacity: int
    promotion_budget: int
    parameter_ranges: Mapping[str, NumericRange]
    mutation_groups: Mapping[str, tuple[str, ...]]
    early: StageSchedule
    long: StageSchedule
    differentiation_gain_bin_edges: tuple[float, ...] = (
        0.0,
        0.0005,
        0.001,
        0.002,
        0.005,
        0.01,
        0.02,
    )
    global_restart_interval: int = 7
    mutation_scale: float = 0.10

    def __post_init__(self) -> None:
        ranges = {str(name): value for name, value in self.parameter_ranges.items()}
        groups = {
            str(name): tuple(str(path) for path in paths)
            for name, paths in self.mutation_groups.items()
        }
        object.__setattr__(
            self,
            "differentiation_gain_bin_edges",
            tuple(float(value) for value in self.differentiation_gain_bin_edges),
        )
        if not self.name or not self.reference_case_id:
            raise ValueError("complexity expedition names must be non-empty")
        if not _is_sha256(self.reference_case_sha256):
            raise ValueError("reference_case_sha256 must be lowercase SHA-256")
        if self.seed < 0 or self.budget < 1 or self.archive_capacity < 1:
            raise ValueError("seed must be non-negative and budgets must be positive")
        if not 0 <= self.promotion_budget <= min(self.budget, self.archive_capacity):
            raise ValueError("promotion_budget must fit the bounded archive")
        if not 0 < self.mutation_scale <= 1:
            raise ValueError("mutation_scale must be in (0, 1]")
        if self.global_restart_interval < 2:
            raise ValueError("global_restart_interval must be at least two")
        if (
            len(self.differentiation_gain_bin_edges) != 7
            or self.differentiation_gain_bin_edges
            != tuple(sorted(set(self.differentiation_gain_bin_edges)))
            or self.differentiation_gain_bin_edges[0] != 0.0
            or self.differentiation_gain_bin_edges[-1] >= 1.0
        ):
            raise ValueError(
                "differentiation_gain_bin_edges must contain seven ordered values "
                "from zero to less than one"
            )
        if (
            not ranges
            or any(not name for name in ranges)
            or any(not isinstance(value, NumericRange) for value in ranges.values())
        ):
            raise ValueError("parameter_ranges must be a non-empty range mapping")
        grouped_paths = [path for paths in groups.values() for path in paths]
        if (
            not groups
            or not any(name != "global" for name in groups)
            or any(not name or not paths for name, paths in groups.items())
            or len(grouped_paths) != len(set(grouped_paths))
            or set(grouped_paths) != set(ranges)
        ):
            raise ValueError(
                "mutation_groups must partition every mutable parameter exactly once"
            )
        if self.early.steps >= self.long.steps:
            raise ValueError("the long stage must exceed the early horizon")
        if self.early.normalized_phases != self.long.normalized_phases:
            raise ValueError("early and long stages must use proportional checkpoints")
        if self.early.steps not in self.long.checkpoints:
            raise ValueError("the long schedule must include the shared early horizon")
        object.__setattr__(
            self, "parameter_ranges", MappingProxyType(dict(sorted(ranges.items())))
        )
        object.__setattr__(
            self, "mutation_groups", MappingProxyType(dict(sorted(groups.items())))
        )

    @property
    def expedition_id(self) -> str:
        return _sha256(self.document)

    @property
    def document(self) -> bytes:
        return _canonical(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": COMPLEXITY_EXPEDITION_SCHEMA,
            "name": self.name,
            "reference_case_id": self.reference_case_id,
            "reference_case_sha256": self.reference_case_sha256,
            "seed": self.seed,
            "budget": self.budget,
            "archive_capacity": self.archive_capacity,
            "promotion_budget": self.promotion_budget,
            "parameter_ranges": {
                name: bounds.to_dict() for name, bounds in self.parameter_ranges.items()
            },
            "mutation_groups": {
                name: list(paths) for name, paths in self.mutation_groups.items()
            },
            "early": self.early.to_dict(),
            "long": self.long.to_dict(),
            "differentiation_gain_bin_edges": list(self.differentiation_gain_bin_edges),
            "global_restart_interval": self.global_restart_interval,
            "mutation_scale": self.mutation_scale,
            "proof_boundary": SEARCH_PROOF_BOUNDARY,
        }

    @classmethod
    def from_document(cls, document: bytes) -> ComplexityExpeditionSpec:
        try:
            values = json.loads(document)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("complexity expedition must contain UTF-8 JSON") from error
        if not isinstance(values, dict):
            raise ValueError("complexity expedition must be a JSON object")
        _require_keys(
            values,
            {
                "schema_version",
                "name",
                "reference_case_id",
                "reference_case_sha256",
                "seed",
                "budget",
                "archive_capacity",
                "promotion_budget",
                "parameter_ranges",
                "mutation_groups",
                "early",
                "long",
                "differentiation_gain_bin_edges",
                "global_restart_interval",
                "mutation_scale",
                "proof_boundary",
            },
            "complexity expedition",
        )
        if (
            values["schema_version"] != COMPLEXITY_EXPEDITION_SCHEMA
            or values["proof_boundary"] != SEARCH_PROOF_BOUNDARY
            or not isinstance(values["parameter_ranges"], dict)
            or not isinstance(values["mutation_groups"], dict)
            or not isinstance(values["early"], dict)
            or not isinstance(values["long"], dict)
            or not isinstance(values["differentiation_gain_bin_edges"], list)
        ):
            raise ValueError("unsupported complexity expedition")
        result = cls(
            name=str(values["name"]),
            reference_case_id=str(values["reference_case_id"]),
            reference_case_sha256=str(values["reference_case_sha256"]),
            seed=int(values["seed"]),
            budget=int(values["budget"]),
            archive_capacity=int(values["archive_capacity"]),
            promotion_budget=int(values["promotion_budget"]),
            parameter_ranges={
                name: NumericRange.from_dict(item)
                for name, item in values["parameter_ranges"].items()
            },
            mutation_groups={
                name: tuple(str(path) for path in paths)
                for name, paths in values["mutation_groups"].items()
            },
            early=StageSchedule.from_dict(values["early"]),
            long=StageSchedule.from_dict(values["long"]),
            differentiation_gain_bin_edges=tuple(
                float(value) for value in values["differentiation_gain_bin_edges"]
            ),
            global_restart_interval=int(values["global_restart_interval"]),
            mutation_scale=float(values["mutation_scale"]),
        )
        if result.document != document:
            raise ValueError("complexity expedition is not canonical JSON")
        return result


@dataclass(frozen=True, slots=True)
class LongStageResult:
    case_path: str
    case_sha256: str
    run_path: str
    run_sha256: str
    descriptor: ComplexityDescriptor

    def __post_init__(self) -> None:
        if (
            not self.case_path
            or not self.run_path
            or any(
                not _is_sha256(value) for value in (self.case_sha256, self.run_sha256)
            )
        ):
            raise ValueError("invalid long-stage result")

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_path": self.case_path,
            "case_sha256": self.case_sha256,
            "run_path": self.run_path,
            "run_sha256": self.run_sha256,
            "descriptor": self.descriptor.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class ComplexitySearchRecord:
    candidate_id: str
    parent_ids: tuple[str, ...]
    candidate_index: int
    origin: str
    genotype: CandidateGenotype
    early_case_path: str
    early_case_sha256: str
    early_run_path: str
    early_run_sha256: str
    early_descriptor: ComplexityDescriptor
    initial_channel_differentiation: float
    early_differentiation_gain: float
    search_cell: Mapping[str, Any]
    long_stage: LongStageResult | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "parent_ids", tuple(self.parent_ids))
        object.__setattr__(
            self, "search_cell", MappingProxyType(dict(self.search_cell))
        )
        if not _is_sha256(self.candidate_id) or any(
            not _is_sha256(value) for value in self.parent_ids
        ):
            raise ValueError("search record identities must be lowercase SHA-256")
        if self.candidate_index < 0 or not self.origin:
            raise ValueError("search record index and origin are invalid")
        if (
            not self.early_case_path
            or not self.early_run_path
            or any(
                not _is_sha256(value)
                for value in (self.early_case_sha256, self.early_run_sha256)
            )
        ):
            raise ValueError("search record artifact bindings are invalid")
        if not isinstance(self.search_cell.get("cell_id"), str):
            raise ValueError("search record needs a declared archive cell")
        if (
            not math.isfinite(self.initial_channel_differentiation)
            or not 0.0 <= self.initial_channel_differentiation <= 1.0
            or not math.isfinite(self.early_differentiation_gain)
            or not -1.0 <= self.early_differentiation_gain <= 1.0
        ):
            raise ValueError("search record differentiation measurements are invalid")

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "parent_ids": list(self.parent_ids),
            "candidate_index": self.candidate_index,
            "origin": self.origin,
            "genotype": self.genotype.to_dict(),
            "early_case_path": self.early_case_path,
            "early_case_sha256": self.early_case_sha256,
            "early_run_path": self.early_run_path,
            "early_run_sha256": self.early_run_sha256,
            "early_descriptor": self.early_descriptor.to_dict(),
            "initial_channel_differentiation": self.initial_channel_differentiation,
            "early_differentiation_gain": self.early_differentiation_gain,
            "search_cell": dict(self.search_cell),
            "long_stage": None
            if self.long_stage is None
            else self.long_stage.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class ComplexitySearchArchive:
    expedition_id: str
    strategy: str
    archive_capacity: int
    evaluated_count: int
    champion_candidate_ids: tuple[str, ...]
    records: tuple[ComplexitySearchRecord, ...]

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.records, key=lambda record: record.candidate_index))
        object.__setattr__(self, "records", ordered)
        object.__setattr__(
            self, "champion_candidate_ids", tuple(self.champion_candidate_ids)
        )
        if not _is_sha256(self.expedition_id):
            raise ValueError("archive expedition_id must be lowercase SHA-256")
        if self.strategy not in {"complexity_guided", "random"}:
            raise ValueError("unsupported complexity search strategy")
        if (
            self.archive_capacity < 1
            or self.evaluated_count != len(ordered)
            or len(self.champion_candidate_ids) > self.archive_capacity
            or len(set(self.champion_candidate_ids)) != len(self.champion_candidate_ids)
        ):
            raise ValueError("complexity archive counts are inconsistent")
        record_ids = {record.candidate_id for record in ordered}
        if not set(self.champion_candidate_ids).issubset(record_ids):
            raise ValueError("complexity archive champions must be evaluated records")

    @property
    def champions(self) -> tuple[ComplexitySearchRecord, ...]:
        by_id = {record.candidate_id: record for record in self.records}
        return tuple(
            by_id[candidate_id] for candidate_id in self.champion_candidate_ids
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": COMPLEXITY_ARCHIVE_SCHEMA,
            "expedition_id": self.expedition_id,
            "strategy": self.strategy,
            "archive_capacity": self.archive_capacity,
            "evaluated_count": self.evaluated_count,
            "eligible_early_count": sum(
                record.early_descriptor.eligible for record in self.records
            ),
            "occupied_search_cells": len(
                {record.search_cell["cell_id"] for record in self.records}
            ),
            "champion_candidate_ids": list(self.champion_candidate_ids),
            "promoted_candidate_ids": [
                record.candidate_id
                for record in self.records
                if record.long_stage is not None
            ],
            "proof_boundary": SEARCH_PROOF_BOUNDARY,
            "records": [record.to_dict() for record in self.records],
        }


Evaluator = Callable[[ExperimentSpec, Path, Path], Path]


def load_complexity_expedition_spec(
    path: str | Path,
) -> ComplexityExpeditionSpec:
    return ComplexityExpeditionSpec.from_document(Path(path).read_bytes())


def run_complexity_expedition(
    workspace: str | Path,
    spec: ComplexityExpeditionSpec,
    reference_case: str | Path,
    *,
    strategy: str = "complexity_guided",
    max_candidates: int | None = None,
    evaluator: Evaluator | None = None,
) -> ComplexitySearchArchive:
    """Run or resume early search, then grant long horizons to earned champions."""

    if strategy not in {"complexity_guided", "random"}:
        raise ValueError("strategy must be complexity_guided or random")
    if max_candidates is not None and max_candidates < 0:
        raise ValueError("max_candidates must be non-negative")
    root = Path(workspace)
    root.mkdir(parents=True, exist_ok=True)
    reference_document = Path(reference_case).read_bytes()
    if _sha256(reference_document) != spec.reference_case_sha256:
        raise ValueError("reference case hash does not match complexity expedition")
    reference_values = _load_reference(reference_document, spec)
    _initialize_workspace(root, spec)
    archive = _load_archive(root, spec, strategy)
    target = (
        spec.budget
        if max_candidates is None
        else min(spec.budget, archive.evaluated_count + max_candidates)
    )
    for index in range(archive.evaluated_count, target):
        genotype, parent_ids, origin = _next_genotype(spec, archive, index, strategy)
        candidate_id = complexity_candidate_identity(spec, genotype)
        case_document = _generate_case(
            reference_values, spec, genotype, candidate_id, "early"
        )
        case_path = root / "early" / "cases" / f"{candidate_id}.json"
        run_path = root / "early" / "runs" / f"{candidate_id}.agrun"
        _write_immutable(case_path, case_document)
        artifact = _evaluate(
            case_document, genotype, candidate_id, case_path, run_path, evaluator
        )
        descriptor = descriptor_from_artifact(artifact)
        initial_differentiation = regional_channel_differentiation(artifact.states[0])
        differentiation_gain = (
            descriptor.components["regional_channel_differentiation"]
            - initial_differentiation
        )
        record = ComplexitySearchRecord(
            candidate_id=candidate_id,
            parent_ids=parent_ids,
            candidate_index=index,
            origin=origin,
            genotype=genotype,
            early_case_path=str(case_path.relative_to(root)),
            early_case_sha256=_sha256(case_document),
            early_run_path=str(run_path.relative_to(root)),
            early_run_sha256=artifact_sha256(run_path),
            early_descriptor=descriptor,
            initial_channel_differentiation=initial_differentiation,
            early_differentiation_gain=differentiation_gain,
            search_cell=_search_cell(descriptor, differentiation_gain, spec),
        )
        records = (*archive.records, record)
        archive = ComplexitySearchArchive(
            spec.expedition_id,
            strategy,
            spec.archive_capacity,
            len(records),
            _select_champions(records, spec.archive_capacity),
            records,
        )
        _atomic_write(root / "archive.json", _canonical(archive.to_dict()))
    if archive.evaluated_count == spec.budget and spec.promotion_budget:
        archive = _run_long_stage(root, spec, reference_values, archive, evaluator)
    return archive


def complexity_candidate_identity(
    spec: ComplexityExpeditionSpec, genotype: CandidateGenotype
) -> str:
    return _sha256(
        _canonical(
            {"expedition_id": spec.expedition_id, "genotype": genotype.to_dict()}
        )
    )


def benchmark_complexity_expedition(
    output: str | Path,
    spec: ComplexityExpeditionSpec,
    reference_case: str | Path,
    *,
    max_candidates: int | None = None,
    evaluator: Evaluator | None = None,
) -> Path:
    """Run paired equal-budget guided/random lanes and publish deterministic facts."""

    root = Path(output)
    guided = run_complexity_expedition(
        root / "guided",
        spec,
        reference_case,
        strategy="complexity_guided",
        max_candidates=0,
        evaluator=evaluator,
    )
    random = run_complexity_expedition(
        root / "random",
        spec,
        reference_case,
        strategy="random",
        max_candidates=0,
        evaluator=evaluator,
    )
    requested_target = (
        spec.budget if max_candidates is None else min(spec.budget, max_candidates)
    )
    target = max(
        requested_target,
        guided.evaluated_count,
        random.evaluated_count,
    )
    guided = run_complexity_expedition(
        root / "guided",
        spec,
        reference_case,
        strategy="complexity_guided",
        max_candidates=target - guided.evaluated_count,
        evaluator=evaluator,
    )
    random = run_complexity_expedition(
        root / "random",
        spec,
        reference_case,
        strategy="random",
        max_candidates=target - random.evaluated_count,
        evaluator=evaluator,
    )
    if guided.evaluated_count != random.evaluated_count:
        raise ValueError("complexity benchmark lanes must use equal evaluation budgets")
    report = {
        "schema_version": COMPLEXITY_BENCHMARK_SCHEMA,
        "expedition_id": spec.expedition_id,
        "evaluation_budget_per_lane": guided.evaluated_count,
        "stage_steps": {"early": spec.early.steps, "long": spec.long.steps},
        "guided": _archive_summary(guided, spec),
        "random": _archive_summary(random, spec),
        "proof_boundary": SEARCH_PROOF_BOUNDARY,
    }
    filename = (
        "benchmark.json"
        if guided.evaluated_count == spec.budget
        else f"benchmark-{guided.evaluated_count:04d}.json"
    )
    path = root / filename
    _write_immutable(path, _canonical(report))
    return path


def _load_reference(document: bytes, spec: ComplexityExpeditionSpec) -> dict[str, Any]:
    try:
        values = json.loads(document)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("reference case must contain UTF-8 JSON") from error
    if not isinstance(values, dict) or values.get("case_id") != spec.reference_case_id:
        raise ValueError("reference case id does not match complexity expedition")
    return values


def _initialize_workspace(root: Path, spec: ComplexityExpeditionSpec) -> None:
    expedition_path = root / "expedition.json"
    _write_immutable(expedition_path, spec.document)
    for stage in ("early", "long"):
        (root / stage / "cases").mkdir(parents=True, exist_ok=True)
        (root / stage / "runs").mkdir(parents=True, exist_ok=True)


def _load_archive(
    root: Path, spec: ComplexityExpeditionSpec, strategy: str
) -> ComplexitySearchArchive:
    path = root / "archive.json"
    if not path.exists():
        return ComplexitySearchArchive(
            spec.expedition_id, strategy, spec.archive_capacity, 0, (), ()
        )
    values = json.loads(path.read_bytes())
    if not isinstance(values, dict):
        raise ValueError("complexity archive must be a JSON object")
    if (
        values.get("schema_version") != COMPLEXITY_ARCHIVE_SCHEMA
        or values.get("expedition_id") != spec.expedition_id
        or values.get("strategy") != strategy
        or int(values.get("archive_capacity", -1)) != spec.archive_capacity
        or not isinstance(values.get("records"), list)
        or not isinstance(values.get("champion_candidate_ids"), list)
    ):
        raise ValueError("complexity archive does not match its expedition")
    records = tuple(_record_from_dict(item) for item in values["records"])
    archive = ComplexitySearchArchive(
        spec.expedition_id,
        strategy,
        spec.archive_capacity,
        int(values["evaluated_count"]),
        tuple(str(value) for value in values["champion_candidate_ids"]),
        records,
    )
    if archive.to_dict() != values:
        raise ValueError("complexity archive is not canonical or internally consistent")
    _verify_record_artifacts(root, archive, spec)
    if archive.champion_candidate_ids != _select_champions(
        archive.records, archive.archive_capacity
    ):
        raise ValueError("complexity archive champions do not match saved descriptors")
    return archive


def _descriptor_from_dict(values: Mapping[str, Any]) -> ComplexityDescriptor:
    descriptor = ComplexityDescriptor(
        source_run_id=str(values["source_run_id"]),
        final_state_sha256=str(values["final_state_sha256"]),
        checkpoint_steps=tuple(int(value) for value in values["checkpoint_steps"]),
        phase_schedule_sha256=str(values["phase_schedule_sha256"]),
        components={
            name: float(values["components"][name]) for name in COMPLEXITY_COMPONENTS
        },
        measurements={
            name: float(value) for name, value in values["measurements"].items()
        },
        gates={name: bool(values["gates"][name]) for name in COMPLEXITY_GATES},
    )
    if descriptor.to_dict() != values:
        raise ValueError("serialized complexity descriptor is inconsistent")
    return descriptor


def _record_from_dict(values: Mapping[str, Any]) -> ComplexitySearchRecord:
    long_values = values["long_stage"]
    long_stage = None
    if long_values is not None:
        long_stage = LongStageResult(
            str(long_values["case_path"]),
            str(long_values["case_sha256"]),
            str(long_values["run_path"]),
            str(long_values["run_sha256"]),
            _descriptor_from_dict(long_values["descriptor"]),
        )
    return ComplexitySearchRecord(
        candidate_id=str(values["candidate_id"]),
        parent_ids=tuple(str(value) for value in values["parent_ids"]),
        candidate_index=int(values["candidate_index"]),
        origin=str(values["origin"]),
        genotype=CandidateGenotype.from_dict(values["genotype"]),
        early_case_path=str(values["early_case_path"]),
        early_case_sha256=str(values["early_case_sha256"]),
        early_run_path=str(values["early_run_path"]),
        early_run_sha256=str(values["early_run_sha256"]),
        early_descriptor=_descriptor_from_dict(values["early_descriptor"]),
        initial_channel_differentiation=float(
            values["initial_channel_differentiation"]
        ),
        early_differentiation_gain=float(values["early_differentiation_gain"]),
        search_cell=values["search_cell"],
        long_stage=long_stage,
    )


def _verify_record_artifacts(
    root: Path,
    archive: ComplexitySearchArchive,
    spec: ComplexityExpeditionSpec,
) -> None:
    for record in archive.records:
        if complexity_candidate_identity(spec, record.genotype) != record.candidate_id:
            raise ValueError("complexity archive candidate identity is inconsistent")
        bindings = [
            (record.early_case_path, record.early_case_sha256),
            (record.early_run_path, record.early_run_sha256),
        ]
        if record.long_stage is not None:
            bindings.extend(
                [
                    (record.long_stage.case_path, record.long_stage.case_sha256),
                    (record.long_stage.run_path, record.long_stage.run_sha256),
                ]
            )
        for relative, expected in bindings:
            path = (root / relative).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                raise ValueError(
                    f"complexity archive artifact is unavailable: {relative}"
                )
            if artifact_sha256(path) != expected:
                raise ValueError(
                    f"complexity archive artifact hash mismatch: {relative}"
                )
        early_artifact = read_run_artifact(root / record.early_run_path)
        if early_artifact.spec.case_sha256 != record.early_case_sha256:
            raise ValueError("complexity archive early run does not bind its case")
        early_descriptor = descriptor_from_artifact(early_artifact)
        initial_differentiation = regional_channel_differentiation(
            early_artifact.states[0]
        )
        differentiation_gain = (
            early_descriptor.components["regional_channel_differentiation"]
            - initial_differentiation
        )
        if early_descriptor.document != record.early_descriptor.document:
            raise ValueError(
                "complexity archive early descriptor does not match its run"
            )
        if not math.isclose(
            initial_differentiation,
            record.initial_channel_differentiation,
            rel_tol=0.0,
            abs_tol=1e-15,
        ) or not math.isclose(
            differentiation_gain,
            record.early_differentiation_gain,
            rel_tol=0.0,
            abs_tol=1e-15,
        ):
            raise ValueError(
                "complexity archive differentiation gain does not match its run"
            )
        if dict(record.search_cell) != _search_cell(
            early_descriptor, differentiation_gain, spec
        ):
            raise ValueError("complexity archive search cell does not match its run")
        if record.long_stage is not None:
            long_artifact = read_run_artifact(root / record.long_stage.run_path)
            if long_artifact.spec.case_sha256 != record.long_stage.case_sha256:
                raise ValueError("complexity archive long run does not bind its case")
            long_descriptor = descriptor_from_artifact(long_artifact)
            if long_descriptor.document != record.long_stage.descriptor.document:
                raise ValueError(
                    "complexity archive long descriptor does not match its run"
                )


def _random_genotype(
    spec: ComplexityExpeditionSpec, index: int, stream: str
) -> CandidateGenotype:
    rng = np.random.default_rng(_seed(spec.expedition_id, stream, index))
    return CandidateGenotype(
        {name: bounds.sample(rng) for name, bounds in spec.parameter_ranges.items()},
        spec.seed,
    )


def _mutate_genotype(
    spec: ComplexityExpeditionSpec,
    parent: CandidateGenotype,
    index: int,
) -> CandidateGenotype:
    """Mutate one kernel relationship as a block plus one global control."""

    rng = np.random.default_rng(
        _seed(spec.expedition_id, "relational-mutation", parent.to_dict(), index)
    )
    role_groups = [name for name in spec.mutation_groups if name != "global"]
    selected = set(spec.mutation_groups[str(rng.choice(role_groups))])
    if "global" in spec.mutation_groups:
        selected.add(str(rng.choice(spec.mutation_groups["global"])))
    values = dict(parent.parameters)
    for name in selected:
        bounds = spec.parameter_ranges[name]
        spread = max(bounds.maximum - bounds.minimum, 1e-12)
        values[name] = bounds.clamp(
            values[name] + float(rng.normal(0.0, spread * spec.mutation_scale))
        )
    return CandidateGenotype(
        values,
        spec.seed,
    )


def _next_genotype(
    spec: ComplexityExpeditionSpec,
    archive: ComplexitySearchArchive,
    index: int,
    strategy: str,
) -> tuple[CandidateGenotype, tuple[str, ...], str]:
    if strategy == "random" or not archive.champions:
        return _random_genotype(spec, index, strategy), (), strategy
    if index % spec.global_restart_interval == 0:
        return (
            _random_genotype(spec, index, "complexity_global"),
            (),
            "complexity_global",
        )
    champions = archive.champions
    ordered = sorted(
        champions, key=lambda record: _parent_priority(record, champions), reverse=True
    )
    parent = ordered[index % len(ordered)]
    proposals: list[tuple[CandidateGenotype, tuple[str, ...], str]] = [
        (
            _mutate_genotype(spec, parent.genotype, index * 16 + proposal),
            (parent.candidate_id,),
            "complexity_archive_relational_mutation",
        )
        for proposal in range(12)
    ]
    return max(
        proposals,
        key=lambda proposal: (
            _genotype_novelty(spec, proposal[0], archive.records),
            complexity_candidate_identity(spec, proposal[0]),
        ),
    )


def _genotype_novelty(
    spec: ComplexityExpeditionSpec,
    genotype: CandidateGenotype,
    records: Sequence[ComplexitySearchRecord],
) -> float:
    if not records:
        return 1.0
    return min(
        math.sqrt(
            sum(
                (
                    (genotype.parameters[name] - record.genotype.parameters[name])
                    / max(
                        spec.parameter_ranges[name].maximum
                        - spec.parameter_ranges[name].minimum,
                        1e-12,
                    )
                )
                ** 2
                for name in spec.parameter_ranges
            )
            / len(spec.parameter_ranges)
        )
        for record in records
    )


def _parent_priority(
    record: ComplexitySearchRecord,
    records: Sequence[ComplexitySearchRecord],
) -> tuple[float | str, ...]:
    others = [item for item in records if item.candidate_id != record.candidate_id]
    novelty = min(
        (
            complexity_distance(record.early_descriptor, item.early_descriptor)
            for item in others
        ),
        default=1.0,
    )
    return (
        float(record.early_descriptor.eligible),
        novelty,
        record.early_differentiation_gain,
        record.early_descriptor.components["regional_channel_differentiation"],
        record.early_descriptor.large_coordinated_interest,
        record.candidate_id,
    )


def _search_cell(
    descriptor: ComplexityDescriptor,
    differentiation_gain: float,
    spec: ComplexityExpeditionSpec,
) -> dict[str, Any]:
    cell = complexity_archive_cell(descriptor)
    differentiation_gain_bin = sum(
        differentiation_gain >= edge for edge in spec.differentiation_gain_bin_edges
    )
    sustainment = min(7, int(descriptor.components["temporal_sustainment"] / 0.125))
    return {
        "extent_bin": cell["extent_bin"],
        "structure_bin": cell["structure_bin"],
        "dynamics_bin": cell["dynamics_bin"],
        "differentiation_gain_bin": differentiation_gain_bin,
        "sustainment_bin": sustainment,
        "cell_id": (
            f"{cell['cell_id']}-differentiation-gain-{differentiation_gain_bin:02d}-"
            f"sustainment-{sustainment:02d}"
        ),
    }


def _record_rank(record: ComplexitySearchRecord) -> tuple[float | str, ...]:
    descriptor = record.early_descriptor
    return (
        float(descriptor.eligible),
        record.early_differentiation_gain,
        descriptor.components["regional_channel_differentiation"],
        descriptor.large_coordinated_interest,
        descriptor.components["temporal_sustainment"],
        record.candidate_id,
    )


def _select_champions(
    records: Sequence[ComplexitySearchRecord], capacity: int
) -> tuple[str, ...]:
    by_cell: dict[str, ComplexitySearchRecord] = {}
    for record in records:
        cell_id = str(record.search_cell["cell_id"])
        incumbent = by_cell.get(cell_id)
        if incumbent is None or _record_rank(record) > _record_rank(incumbent):
            by_cell[cell_id] = record
    candidates = list(by_cell.values())
    if len(candidates) <= capacity:
        return tuple(sorted(record.candidate_id for record in candidates))
    selected = [max(candidates, key=_record_rank)]
    remaining = [record for record in candidates if record != selected[0]]
    while remaining and len(selected) < capacity:
        choice = max(
            remaining,
            key=lambda record: (
                float(record.early_descriptor.eligible),
                min(
                    complexity_distance(record.early_descriptor, kept.early_descriptor)
                    for kept in selected
                ),
                _record_rank(record),
            ),
        )
        selected.append(choice)
        remaining.remove(choice)
    return tuple(sorted(record.candidate_id for record in selected))


def _generate_case(
    reference: Mapping[str, Any],
    spec: ComplexityExpeditionSpec,
    genotype: CandidateGenotype,
    candidate_id: str,
    stage: str,
) -> bytes:
    if set(genotype.parameters) != set(spec.parameter_ranges):
        raise ValueError("genotype does not match complexity expedition ranges")
    schedule = spec.early if stage == "early" else spec.long
    generated = copy.deepcopy(reference)
    for path, value in genotype.parameters.items():
        _set_path(generated, path, spec.parameter_ranges[path].clamp(value))
    generated["case_id"] = f"complexity_{stage}_{candidate_id}"
    generated.setdefault("initial_state", {})["seed"] = genotype.seed
    generated["run"] = {
        "steps": schedule.steps,
        "checkpoints": list(schedule.checkpoints),
        "expected_sha256": {str(step): "0" * 64 for step in schedule.checkpoints},
    }
    generated["generated"] = {
        "schema_version": COMPLEXITY_GENERATED_CASE_SCHEMA,
        "candidate_id": candidate_id,
        "expedition_id": spec.expedition_id,
        "stage": stage,
        "genotype": genotype.to_dict(),
        "expected_sha256_status": "not_claimed_for_generated_candidate",
        "proof_boundary": SEARCH_PROOF_BOUNDARY,
    }
    return _canonical(generated)


def _set_path(values: dict[str, Any], path: str, value: float) -> None:
    parts = path.split(".")
    node: Any = values
    for part in parts[:-1]:
        if isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            raise ValueError(f"parameter path does not exist: {path}")
    final = parts[-1]
    if isinstance(node, list) and final.isdigit() and int(final) < len(node):
        node[int(final)] = value
    elif isinstance(node, dict) and final in node:
        node[final] = value
    else:
        raise ValueError(f"parameter path does not exist: {path}")


def _evaluate(
    case_document: bytes,
    genotype: CandidateGenotype,
    candidate_id: str,
    case_path: Path,
    run_path: Path,
    evaluator: Evaluator | None,
) -> RunArtifact:
    values = json.loads(case_document)
    experiment = ExperimentSpec(
        case_id=str(values["case_id"]),
        case_sha256=_sha256(case_document),
        condition=f"complexity-expedition:{values['generated']['stage']}:{candidate_id}",
        seed=genotype.seed,
        steps=int(values["run"]["steps"]),
        checkpoints=tuple(int(step) for step in values["run"]["checkpoints"]),
    )
    if run_path.exists():
        artifact = read_run_artifact(run_path)
    elif evaluator is None:
        artifact = execute_experiment(experiment, case_path, backend="numpy_optimized")
        write_run_artifact(run_path, artifact)
        artifact = read_run_artifact(run_path)
    else:
        returned = Path(evaluator(experiment, case_path, run_path))
        if returned != run_path or not run_path.exists():
            raise ValueError("evaluator must create and return the requested run path")
        artifact = read_run_artifact(run_path)
    if artifact.spec.run_id != experiment.run_id:
        raise ValueError("run artifact does not match its staged experiment")
    return artifact


def _run_long_stage(
    root: Path,
    spec: ComplexityExpeditionSpec,
    reference: Mapping[str, Any],
    archive: ComplexitySearchArchive,
    evaluator: Evaluator | None,
) -> ComplexitySearchArchive:
    promoted_ids = set(_freeze_promotion_plan(root, spec, archive))
    records = list(archive.records)
    for index, record in enumerate(records):
        if record.candidate_id not in promoted_ids or record.long_stage is not None:
            continue
        case_document = _generate_case(
            reference, spec, record.genotype, record.candidate_id, "long"
        )
        case_path = root / "long" / "cases" / f"{record.candidate_id}.json"
        run_path = root / "long" / "runs" / f"{record.candidate_id}.agrun"
        _write_immutable(case_path, case_document)
        artifact = _evaluate(
            case_document,
            record.genotype,
            record.candidate_id,
            case_path,
            run_path,
            evaluator,
        )
        early_artifact = read_run_artifact(root / record.early_run_path)
        early_states = {state.step: state for state in early_artifact.states}
        long_states = {state.step: state for state in artifact.states}
        shared_checkpoints = sorted(set(early_states) & set(long_states))
        if shared_checkpoints != sorted(
            set(spec.early.checkpoints) & set(spec.long.checkpoints)
        ):
            raise ValueError(
                "staged runs do not contain their declared shared checkpoints"
            )
        for shared_step in shared_checkpoints:
            if (
                shared_step not in early_states
                or shared_step not in long_states
                or early_states[shared_step].state_sha256
                != long_states[shared_step].state_sha256
            ):
                raise ValueError(
                    "long-stage trajectory does not reproduce its shared early state"
                )
        descriptor = descriptor_from_artifact(artifact)
        if (
            descriptor.phase_schedule_sha256
            != record.early_descriptor.phase_schedule_sha256
        ):
            raise ValueError("long-stage descriptor sampling is not comparable")
        records[index] = replace(
            record,
            long_stage=LongStageResult(
                str(case_path.relative_to(root)),
                _sha256(case_document),
                str(run_path.relative_to(root)),
                artifact_sha256(run_path),
                descriptor,
            ),
        )
        archive = ComplexitySearchArchive(
            archive.expedition_id,
            archive.strategy,
            archive.archive_capacity,
            archive.evaluated_count,
            archive.champion_candidate_ids,
            tuple(records),
        )
        _atomic_write(root / "archive.json", _canonical(archive.to_dict()))
    return archive


def _promotion_candidates(
    spec: ComplexityExpeditionSpec, archive: ComplexitySearchArchive
) -> tuple[str, ...]:
    eligible = [
        record for record in archive.champions if record.early_descriptor.eligible
    ]
    promoted = sorted(
        eligible,
        key=lambda record: (
            record.early_differentiation_gain,
            record.early_descriptor.components["regional_channel_differentiation"],
            record.early_descriptor.large_coordinated_interest,
            record.candidate_id,
        ),
        reverse=True,
    )[: spec.promotion_budget]
    return tuple(record.candidate_id for record in promoted)


def _freeze_promotion_plan(
    root: Path,
    spec: ComplexityExpeditionSpec,
    archive: ComplexitySearchArchive,
) -> tuple[str, ...]:
    candidate_ids = _promotion_candidates(spec, archive)
    early_evidence = [
        {
            "candidate_id": record.candidate_id,
            "early_run_sha256": record.early_run_sha256,
            "early_descriptor_sha256": record.early_descriptor.sha256,
            "initial_channel_differentiation": record.initial_channel_differentiation,
            "early_differentiation_gain": record.early_differentiation_gain,
            "search_cell": dict(record.search_cell),
        }
        for record in archive.records
    ]
    document = {
        "schema_version": COMPLEXITY_PROMOTION_PLAN_SCHEMA,
        "expedition_id": spec.expedition_id,
        "early_evidence_sha256": _sha256(_canonical(early_evidence)),
        "policy": {
            "source": "eligible complexity archive champions only",
            "rank": [
                "early_differentiation_gain",
                "regional_channel_differentiation",
                "large_coordinated_interest",
                "candidate_id",
            ],
            "maximum_promotions": spec.promotion_budget,
            "backfill_after_failure": False,
        },
        "candidate_ids": list(candidate_ids),
        "proof_boundary": SEARCH_PROOF_BOUNDARY,
    }
    _write_immutable(root / "promotion-plan.json", _canonical(document))
    return candidate_ids


def _archive_summary(
    archive: ComplexitySearchArchive, spec: ComplexityExpeditionSpec
) -> dict[str, Any]:
    early = [record.early_descriptor for record in archive.records]
    long = [
        record.long_stage.descriptor
        for record in archive.records
        if record.long_stage is not None
    ]
    promoted_records = [
        record for record in archive.records if record.long_stage is not None
    ]

    def components(descriptors: Sequence[ComplexityDescriptor]) -> dict[str, Any]:
        return {
            name: {
                "mean": float(np.mean([item.components[name] for item in descriptors]))
                if descriptors
                else 0.0,
                "maximum": max(
                    (item.components[name] for item in descriptors), default=0.0
                ),
            }
            for name in COMPLEXITY_COMPONENTS
        }

    early_transitions = archive.evaluated_count * spec.early.steps
    long_transitions = len(long) * spec.long.steps
    return {
        "archive_sha256": _sha256(_canonical(archive.to_dict())),
        "evaluated_count": archive.evaluated_count,
        "champion_count": len(archive.champion_candidate_ids),
        "occupied_search_cells": len(
            {record.search_cell["cell_id"] for record in archive.records}
        ),
        "eligible_early_count": sum(item.eligible for item in early),
        "promoted_count": len(long),
        "eligible_long_count": sum(item.eligible for item in long),
        "initial_channel_differentiation": {
            "minimum": min(
                (record.initial_channel_differentiation for record in archive.records),
                default=0.0,
            ),
            "maximum": max(
                (record.initial_channel_differentiation for record in archive.records),
                default=0.0,
            ),
        },
        "early_differentiation_gain": {
            "mean": float(
                np.mean(
                    [record.early_differentiation_gain for record in archive.records]
                )
            )
            if archive.records
            else 0.0,
            "maximum": max(
                (record.early_differentiation_gain for record in archive.records),
                default=0.0,
            ),
        },
        "long_differentiation_gain": {
            "mean": float(
                np.mean(
                    [
                        record.long_stage.descriptor.components[
                            "regional_channel_differentiation"
                        ]
                        - record.initial_channel_differentiation
                        for record in promoted_records
                        if record.long_stage is not None
                    ]
                )
            )
            if promoted_records
            else 0.0,
            "maximum": max(
                (
                    record.long_stage.descriptor.components[
                        "regional_channel_differentiation"
                    ]
                    - record.initial_channel_differentiation
                    for record in promoted_records
                    if record.long_stage is not None
                ),
                default=0.0,
            ),
        },
        "executed_transitions": {
            "early": early_transitions,
            "long": long_transitions,
            "total": early_transitions + long_transitions,
        },
        "early_components": components(early),
        "long_components": components(long),
    }


def _write_immutable(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f"refusing to overwrite mismatched artifact: {path}")
        return
    with path.open("xb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
