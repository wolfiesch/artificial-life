"""Deterministic, resumable Flow-Lenia expedition search.

The explorer deliberately stores only bounded archive metadata in memory.  Cases
and run artifacts are immutable evidence on disk; checkpoints and the archive
index are atomically replaced after each completed candidate.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from .experiment_runner import execute_experiment
from .experiments import ExperimentSpec
from .run_artifact import RunArtifact, read_run_artifact, write_run_artifact

EXPEDITION_SCHEMA = "alien-garden-expedition-v0.2"
CHECKPOINT_SCHEMA = "alien-garden-expedition-checkpoint-v0.2"
ARCHIVE_SCHEMA = "alien-garden-expedition-archive-v0.2"
DESCRIPTOR_SCHEMA = "alien-garden-candidate-descriptor-v0.1"
DESCRIPTOR_COMPONENTS = (
    "pattern_stability",
    "occupied_fraction",
    "spatial_compactness",
    "temporal_activity",
    "center_displacement",
    "density_contrast",
    "channel_balance",
)
GENOTYPE_SCHEMA = "alien-garden-candidate-genotype-v0.1"
GENERATED_CASE_SCHEMA = "alien-garden-generated-flow-lenia-case-v0.1"
BRANCH_REQUEST_SCHEMA = "alien-garden-branch-request-v0.1"
REMIX_REQUEST_SCHEMA = "alien-garden-remix-request-v0.1"


def _canonical(values: Any) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _require_keys(values: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(values) != expected:
        raise ValueError(f"{label} keys must be exactly {sorted(expected)}")


def _finite(value: float, label: str) -> float:
    if not math.isfinite(value):
        raise ValueError(f"{label} must be finite")
    return value


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _seed(*parts: object) -> int:
    return int.from_bytes(hashlib.sha256(_canonical(list(parts))).digest()[:8], "big")


@dataclass(frozen=True, slots=True)
class NumericRange:
    """One closed, bounded parameter range."""

    minimum: float
    maximum: float
    integral: bool = False

    def __post_init__(self) -> None:
        minimum = _finite(float(self.minimum), "range minimum")
        maximum = _finite(float(self.maximum), "range maximum")
        if not isinstance(self.integral, bool):
            raise ValueError("range integral flag must be boolean")
        if minimum > maximum:
            raise ValueError("range minimum must not exceed maximum")
        if self.integral and (not minimum.is_integer() or not maximum.is_integer()):
            raise ValueError("integral ranges need integral bounds")
        object.__setattr__(self, "minimum", minimum)
        object.__setattr__(self, "maximum", maximum)

    def clamp(self, value: float) -> float:
        result = min(
            self.maximum, max(self.minimum, _finite(float(value), "parameter value"))
        )
        return float(round(result)) if self.integral else result

    def sample(self, rng: np.random.Generator) -> float:
        if self.integral:
            return float(rng.integers(int(self.minimum), int(self.maximum) + 1))
        return float(rng.uniform(self.minimum, self.maximum))

    def to_dict(self) -> dict[str, Any]:
        return {
            "minimum": self.minimum,
            "maximum": self.maximum,
            "integral": self.integral,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> NumericRange:
        _require_keys(values, {"minimum", "maximum", "integral"}, "numeric range")
        if not isinstance(values["integral"], bool):
            raise ValueError("numeric range integral flag must be boolean")
        return cls(
            float(values["minimum"]), float(values["maximum"]), values["integral"]
        )


@dataclass(frozen=True, slots=True)
class SteeringWeights:
    """Non-negative weights used in the archive composite score."""

    novelty: float = 1.0
    diversity: float = 1.0
    stability: float = 1.0
    surprise: float = 1.0
    visual_interest: float = 1.0

    def __post_init__(self) -> None:
        values = (
            self.novelty,
            self.diversity,
            self.stability,
            self.surprise,
            self.visual_interest,
        )
        if any(not math.isfinite(value) or value < 0 for value in values) or not any(
            values
        ):
            raise ValueError(
                "steering weights must be finite, non-negative, and not all zero"
            )

    def to_dict(self) -> dict[str, float]:
        return {
            "novelty": self.novelty,
            "diversity": self.diversity,
            "stability": self.stability,
            "surprise": self.surprise,
            "visual_interest": self.visual_interest,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> SteeringWeights:
        _require_keys(
            values,
            {"novelty", "diversity", "stability", "surprise", "visual_interest"},
            "steering weights",
        )
        return cls(**{name: float(values[name]) for name in values})


@dataclass(frozen=True, slots=True)
class CandidateGenotype:
    """Normalized numeric genotype.  Lineage is recorded separately from identity."""

    parameters: Mapping[str, float]
    seed: int

    def __post_init__(self) -> None:
        if self.seed < 0:
            raise ValueError("candidate seed must be non-negative")
        normalized = {
            str(name): _finite(float(value), f"parameter {name}")
            for name, value in self.parameters.items()
        }
        if not normalized or any(not name for name in normalized):
            raise ValueError("candidate parameters must be a non-empty named mapping")
        object.__setattr__(
            self, "parameters", MappingProxyType(dict(sorted(normalized.items())))
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": GENOTYPE_SCHEMA,
            "parameters": dict(self.parameters),
            "seed": self.seed,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> CandidateGenotype:
        _require_keys(
            values, {"schema_version", "parameters", "seed"}, "candidate genotype"
        )
        if values["schema_version"] != GENOTYPE_SCHEMA or not isinstance(
            values["parameters"], dict
        ):
            raise ValueError("unsupported candidate genotype document")
        return cls(values["parameters"], int(values["seed"]))


@dataclass(frozen=True, slots=True)
class ExpeditionSpec:
    """Immutable normalized search contract for one expedition."""

    name: str
    reference_case_id: str
    reference_case_sha256: str
    seed: int
    budget: int
    archive_capacity: int
    parameter_ranges: Mapping[str, NumericRange]
    steering: SteeringWeights = field(default_factory=SteeringWeights)
    mutation_scale: float = 0.15

    def __post_init__(self) -> None:
        if not self.name or not self.reference_case_id:
            raise ValueError("expedition name and reference_case_id must be non-empty")
        if not _is_sha256(self.reference_case_sha256):
            raise ValueError("reference_case_sha256 must be lowercase SHA-256")
        if self.seed < 0 or self.budget < 1 or self.archive_capacity < 1:
            raise ValueError("seed must be non-negative and budgets must be positive")
        if not 0 < self.mutation_scale <= 1:
            raise ValueError("mutation_scale must be in (0, 1]")
        ranges = {str(name): value for name, value in self.parameter_ranges.items()}
        if (
            not ranges
            or any(not name for name in ranges)
            or any(not isinstance(value, NumericRange) for value in ranges.values())
        ):
            raise ValueError(
                "parameter_ranges must be a non-empty mapping of numeric ranges"
            )
        object.__setattr__(
            self, "parameter_ranges", MappingProxyType(dict(sorted(ranges.items())))
        )

    @property
    def expedition_id(self) -> str:
        return _sha256(self.document)

    @property
    def document(self) -> bytes:
        return _canonical(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": EXPEDITION_SCHEMA,
            "name": self.name,
            "reference_case_id": self.reference_case_id,
            "reference_case_sha256": self.reference_case_sha256,
            "seed": self.seed,
            "budget": self.budget,
            "archive_capacity": self.archive_capacity,
            "parameter_ranges": {
                name: value.to_dict() for name, value in self.parameter_ranges.items()
            },
            "steering": self.steering.to_dict(),
            "mutation_scale": self.mutation_scale,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ExpeditionSpec:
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
                "parameter_ranges",
                "steering",
                "mutation_scale",
            },
            "expedition specification",
        )
        if (
            values["schema_version"] != EXPEDITION_SCHEMA
            or not isinstance(values["parameter_ranges"], dict)
            or not isinstance(values["steering"], dict)
        ):
            raise ValueError("unsupported expedition specification")
        return cls(
            name=str(values["name"]),
            reference_case_id=str(values["reference_case_id"]),
            reference_case_sha256=str(values["reference_case_sha256"]),
            seed=int(values["seed"]),
            budget=int(values["budget"]),
            archive_capacity=int(values["archive_capacity"]),
            parameter_ranges={
                name: NumericRange.from_dict(item)
                for name, item in values["parameter_ranges"].items()
            },
            steering=SteeringWeights.from_dict(values["steering"]),
            mutation_scale=float(values["mutation_scale"]),
        )

    @classmethod
    def from_document(cls, document: bytes) -> ExpeditionSpec:
        try:
            values = json.loads(document)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(
                "expedition specification must contain UTF-8 JSON"
            ) from error
        if not isinstance(values, dict):
            raise ValueError("expedition specification must be a JSON object")
        result = cls.from_dict(values)
        if result.document != document:
            raise ValueError("expedition specification is not canonical JSON")
        return result


@dataclass(frozen=True, slots=True)
class BranchRequest:
    candidate_id: str
    parameter_overrides: Mapping[str, float] = field(default_factory=dict)
    seed: int | None = None

    def __post_init__(self) -> None:
        if not _is_sha256(self.candidate_id):
            raise ValueError("branch candidate_id must be lowercase SHA-256")
        if self.seed is not None and self.seed < 0:
            raise ValueError("branch seed must be non-negative")
        overrides = {
            str(name): _finite(float(value), f"branch parameter {name}")
            for name, value in self.parameter_overrides.items()
        }
        if any(not name for name in overrides):
            raise ValueError("branch parameter names must be non-empty")
        object.__setattr__(
            self,
            "parameter_overrides",
            MappingProxyType(dict(sorted(overrides.items()))),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": BRANCH_REQUEST_SCHEMA,
            "candidate_id": self.candidate_id,
            "parameter_overrides": dict(self.parameter_overrides),
            "seed": self.seed,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> BranchRequest:
        _require_keys(
            values,
            {"schema_version", "candidate_id", "parameter_overrides", "seed"},
            "branch request",
        )
        if values["schema_version"] != BRANCH_REQUEST_SCHEMA or not isinstance(
            values["parameter_overrides"], dict
        ):
            raise ValueError("unsupported branch request")
        return cls(
            str(values["candidate_id"]),
            values["parameter_overrides"],
            None if values["seed"] is None else int(values["seed"]),
        )


@dataclass(frozen=True, slots=True)
class RemixRequest:
    candidate_ids: tuple[str, ...]
    seed: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidate_ids", tuple(self.candidate_ids))
        if len(self.candidate_ids) < 2 or len(set(self.candidate_ids)) != len(
            self.candidate_ids
        ):
            raise ValueError("remix requires at least two distinct candidate ids")
        if any(not _is_sha256(value) for value in self.candidate_ids):
            raise ValueError("remix candidate ids must be lowercase SHA-256")
        if self.seed is not None and self.seed < 0:
            raise ValueError("remix seed must be non-negative")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": REMIX_REQUEST_SCHEMA,
            "candidate_ids": list(self.candidate_ids),
            "seed": self.seed,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> RemixRequest:
        _require_keys(
            values, {"schema_version", "candidate_ids", "seed"}, "remix request"
        )
        if values["schema_version"] != REMIX_REQUEST_SCHEMA or not isinstance(
            values["candidate_ids"], list
        ):
            raise ValueError("unsupported remix request")
        return cls(
            tuple(str(value) for value in values["candidate_ids"]),
            None if values["seed"] is None else int(values["seed"]),
        )


@dataclass(frozen=True, slots=True)
class Descriptor:
    """Named, normalized measurements used to compare candidate patterns."""

    components: Mapping[str, float]
    mass_persistence_ratio: float
    state_sha256: str

    def __post_init__(self) -> None:
        components = {
            str(name): float(value) for name, value in self.components.items()
        }
        if tuple(components) != DESCRIPTOR_COMPONENTS:
            raise ValueError("descriptor components must use the declared order")
        if any(
            not math.isfinite(value) or not 0.0 <= value <= 1.0
            for value in components.values()
        ):
            raise ValueError("descriptor components must be finite values in [0, 1]")
        if (
            not math.isfinite(self.mass_persistence_ratio)
            or self.mass_persistence_ratio < 0
        ):
            raise ValueError("descriptor ratio must be finite and non-negative")
        if not _is_sha256(self.state_sha256):
            raise ValueError("descriptor state_sha256 must be lowercase SHA-256")
        object.__setattr__(self, "components", MappingProxyType(components))

    @property
    def vector(self) -> tuple[float, ...]:
        return tuple(self.components[name] for name in DESCRIPTOR_COMPONENTS)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": DESCRIPTOR_SCHEMA,
            "components": dict(self.components),
            "mass_persistence_ratio": self.mass_persistence_ratio,
            "state_sha256": self.state_sha256,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> Descriptor:
        _require_keys(
            values,
            {
                "schema_version",
                "components",
                "mass_persistence_ratio",
                "state_sha256",
            },
            "descriptor",
        )
        if values["schema_version"] != DESCRIPTOR_SCHEMA or not isinstance(
            values["components"], dict
        ):
            raise ValueError("unsupported candidate descriptor")
        return cls(
            {name: float(values["components"][name]) for name in DESCRIPTOR_COMPONENTS},
            float(values["mass_persistence_ratio"]),
            str(values["state_sha256"]),
        )


@dataclass(frozen=True, slots=True)
class Scores:
    novelty: float
    diversity: float
    stability: float
    surprise: float
    visual_interest: float
    composite: float

    def __post_init__(self) -> None:
        if any(not math.isfinite(value) for value in self.to_dict().values()):
            raise ValueError("scores must be finite")

    def to_dict(self) -> dict[str, float]:
        return {
            "novelty": self.novelty,
            "diversity": self.diversity,
            "stability": self.stability,
            "surprise": self.surprise,
            "visual_interest": self.visual_interest,
            "composite": self.composite,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> Scores:
        _require_keys(
            values,
            {
                "novelty",
                "diversity",
                "stability",
                "surprise",
                "visual_interest",
                "composite",
            },
            "scores",
        )
        return cls(**{name: float(values[name]) for name in values})


@dataclass(frozen=True, slots=True)
class ArchiveRecord:
    candidate_id: str
    parent_ids: tuple[str, ...]
    generation: int
    seed: int
    parameters: Mapping[str, float]
    case_path: str
    case_sha256: str
    run_path: str
    run_sha256: str
    descriptor: Descriptor
    scores: Scores
    cluster: str
    bin_label: str
    retained: bool
    bookmarked: bool
    provenance: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "parent_ids", tuple(self.parent_ids))
        parameters = {
            str(name): _finite(float(value), f"archive parameter {name}")
            for name, value in self.parameters.items()
        }
        if not parameters or any(not name for name in parameters):
            raise ValueError("archive parameters must be a non-empty named mapping")
        object.__setattr__(
            self, "parameters", MappingProxyType(dict(sorted(parameters.items())))
        )
        object.__setattr__(self, "provenance", MappingProxyType(dict(self.provenance)))
        if not _is_sha256(self.candidate_id) or any(
            not _is_sha256(value) for value in self.parent_ids
        ):
            raise ValueError("archive candidate identities must be lowercase SHA-256")
        if (
            self.generation < 0
            or self.seed < 0
            or not self.case_path
            or not self.run_path
        ):
            raise ValueError("archive record identity fields are invalid")
        if any(not _is_sha256(value) for value in (self.case_sha256, self.run_sha256)):
            raise ValueError("archive record hashes must be lowercase SHA-256")

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "parent_ids": list(self.parent_ids),
            "generation": self.generation,
            "seed": self.seed,
            "parameters": dict(self.parameters),
            "case_path": self.case_path,
            "case_sha256": self.case_sha256,
            "run_path": self.run_path,
            "run_sha256": self.run_sha256,
            "descriptor": self.descriptor.to_dict(),
            "scores": self.scores.to_dict(),
            "cluster": self.cluster,
            "bin_label": self.bin_label,
            "retained": self.retained,
            "bookmarked": self.bookmarked,
            "provenance": dict(self.provenance),
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ArchiveRecord:
        expected = {
            "candidate_id",
            "parent_ids",
            "generation",
            "seed",
            "parameters",
            "case_path",
            "case_sha256",
            "run_path",
            "run_sha256",
            "descriptor",
            "scores",
            "cluster",
            "bin_label",
            "retained",
            "bookmarked",
            "provenance",
        }
        _require_keys(values, expected, "archive record")
        if not all(
            isinstance(values[key], dict)
            for key in ("parameters", "descriptor", "scores", "provenance")
        ) or not isinstance(values["parent_ids"], list):
            raise ValueError("archive record has malformed nested values")
        if not isinstance(values["retained"], bool) or not isinstance(
            values["bookmarked"], bool
        ):
            raise ValueError("archive record retention flags must be boolean")
        return cls(
            str(values["candidate_id"]),
            tuple(str(value) for value in values["parent_ids"]),
            int(values["generation"]),
            int(values["seed"]),
            values["parameters"],
            str(values["case_path"]),
            str(values["case_sha256"]),
            str(values["run_path"]),
            str(values["run_sha256"]),
            Descriptor.from_dict(values["descriptor"]),
            Scores.from_dict(values["scores"]),
            str(values["cluster"]),
            str(values["bin_label"]),
            values["retained"],
            values["bookmarked"],
            values["provenance"],
        )


@dataclass(frozen=True, slots=True)
class CheckpointRecord:
    expedition_id: str
    completed: int
    archive_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "archive_ids", tuple(self.archive_ids))
        if (
            not _is_sha256(self.expedition_id)
            or any(not _is_sha256(value) for value in self.archive_ids)
            or self.completed < 0
            or len(set(self.archive_ids)) != len(self.archive_ids)
        ):
            raise ValueError("invalid checkpoint")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": CHECKPOINT_SCHEMA,
            "expedition_id": self.expedition_id,
            "completed": self.completed,
            "archive_ids": list(self.archive_ids),
        }

    @classmethod
    def from_document(cls, document: bytes) -> CheckpointRecord:
        try:
            values = json.loads(document)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("checkpoint must contain UTF-8 JSON") from error
        if not isinstance(values, dict):
            raise ValueError("checkpoint must be an object")
        _require_keys(
            values,
            {"schema_version", "expedition_id", "completed", "archive_ids"},
            "checkpoint",
        )
        if values["schema_version"] != CHECKPOINT_SCHEMA or not isinstance(
            values["archive_ids"], list
        ):
            raise ValueError("unsupported checkpoint")
        result = cls(
            str(values["expedition_id"]),
            int(values["completed"]),
            tuple(str(value) for value in values["archive_ids"]),
        )
        if _canonical(result.to_dict()) != document:
            raise ValueError("checkpoint is not canonical JSON")
        return result


@dataclass(frozen=True, slots=True)
class Archive:
    """Bounded retained evidence plus objective summary of every evaluation."""

    expedition_id: str
    capacity: int
    strategy: str
    evaluated_count: int
    records: tuple[ArchiveRecord, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "records",
            tuple(sorted(self.records, key=lambda record: record.candidate_id)),
        )
        if not _is_sha256(self.expedition_id):
            raise ValueError("archive expedition_id must be lowercase SHA-256")
        if self.strategy not in {
            "archive_guided",
            "random",
        } or self.evaluated_count < len(self.records):
            raise ValueError("archive strategy or evaluated count is invalid")
        if (
            self.capacity < 1
            or len(self.records) > self.capacity
            or len({record.candidate_id for record in self.records})
            != len(self.records)
        ):
            raise ValueError("archive capacity or identities are invalid")

    def to_dict(self) -> dict[str, Any]:
        score_names = (
            "novelty",
            "diversity",
            "stability",
            "surprise",
            "visual_interest",
            "composite",
        )
        score_ranges = {
            name: {
                "minimum": min(
                    (getattr(record.scores, name) for record in self.records),
                    default=0.0,
                ),
                "maximum": max(
                    (getattr(record.scores, name) for record in self.records),
                    default=0.0,
                ),
            }
            for name in score_names
        }
        clusters: dict[str, int] = {}
        for record in self.records:
            clusters[record.cluster] = clusters.get(record.cluster, 0) + 1
        return {
            "schema_version": ARCHIVE_SCHEMA,
            "expedition_id": self.expedition_id,
            "capacity": self.capacity,
            "strategy": self.strategy,
            "evaluated_count": self.evaluated_count,
            "retained_count": len(self.records),
            "score_ranges": score_ranges,
            "clusters": dict(sorted(clusters.items())),
            "records": [record.to_dict() for record in self.records],
        }

    @classmethod
    def from_document(cls, document: bytes) -> Archive:
        try:
            values = json.loads(document)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("archive must contain UTF-8 JSON") from error
        if not isinstance(values, dict):
            raise ValueError("archive must be an object")
        expected = {
            "schema_version",
            "expedition_id",
            "capacity",
            "strategy",
            "evaluated_count",
            "retained_count",
            "score_ranges",
            "clusters",
            "records",
        }
        _require_keys(values, expected, "archive")
        if values["schema_version"] != ARCHIVE_SCHEMA or not isinstance(
            values["records"], list
        ):
            raise ValueError("unsupported archive")
        result = cls(
            str(values["expedition_id"]),
            int(values["capacity"]),
            str(values["strategy"]),
            int(values["evaluated_count"]),
            tuple(ArchiveRecord.from_dict(value) for value in values["records"]),
        )
        if _canonical(result.to_dict()) != document:
            raise ValueError("archive is not canonical JSON")
        return result


@dataclass(frozen=True, slots=True)
class ExpeditionBenchmark:
    """Paired, equal-budget guided and random expedition evidence."""

    guided: Archive
    random: Archive

    def __post_init__(self) -> None:
        if self.guided.strategy != "archive_guided" or self.random.strategy != "random":
            raise ValueError(
                "benchmark archives must be guided and random respectively"
            )
        if (
            self.guided.expedition_id != self.random.expedition_id
            or self.guided.evaluated_count != self.random.evaluated_count
        ):
            raise ValueError(
                "benchmark archives must share expedition identity and evaluation budget"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "expedition_id": self.guided.expedition_id,
            "evaluated_count": self.guided.evaluated_count,
            "guided": self.guided.to_dict(),
            "random": self.random.to_dict(),
        }


def load_expedition_spec(path: str | Path) -> ExpeditionSpec:
    return ExpeditionSpec.from_document(Path(path).read_bytes())


def load_archive(path: str | Path) -> Archive:
    """Load a canonical expedition archive after strict schema validation."""

    return Archive.from_document(Path(path).read_bytes())


def candidate_identity(spec: ExpeditionSpec, genotype: CandidateGenotype) -> str:
    """Hash only normalized experiment identity and genotype, never mutable lineage."""
    return _sha256(
        _canonical(
            {"expedition_id": spec.expedition_id, "genotype": genotype.to_dict()}
        )
    )


def random_genotype(
    spec: ExpeditionSpec, index: int, *, stream: str = "random"
) -> CandidateGenotype:
    if index < 0:
        raise ValueError("candidate index must be non-negative")
    rng = np.random.default_rng(_seed(spec.expedition_id, stream, index))
    return CandidateGenotype(
        {name: bounds.sample(rng) for name, bounds in spec.parameter_ranges.items()},
        _seed(spec.seed, "candidate", stream, index),
    )


def mutate_genotype(
    spec: ExpeditionSpec, parent: CandidateGenotype, index: int
) -> CandidateGenotype:
    if set(parent.parameters) != set(spec.parameter_ranges):
        raise ValueError("parent genotype does not match expedition parameter ranges")
    rng = np.random.default_rng(
        _seed(spec.expedition_id, "mutation", parent.to_dict(), index)
    )
    values = {}
    for name, bounds in spec.parameter_ranges.items():
        spread = max(bounds.maximum - bounds.minimum, 1.0 if bounds.integral else 1e-12)
        values[name] = bounds.clamp(
            parent.parameters[name]
            + float(rng.normal(0.0, spread * spec.mutation_scale))
        )
    return CandidateGenotype(
        values, _seed(spec.seed, "candidate", "mutation", index, parent.to_dict())
    )


def generate_candidate_case(
    reference_document: bytes, spec: ExpeditionSpec, genotype: CandidateGenotype
) -> tuple[str, bytes]:
    """Generate an immutable compatible case document and candidate identity.

    The document retains the existing reference-case surface for current runners,
    and declares generated metadata for a future strict generated-case loader.
    Its inherited expected hashes are expressly marked as non-claims.
    """
    if _sha256(reference_document) != spec.reference_case_sha256:
        raise ValueError(
            "reference case document hash does not match expedition specification"
        )
    try:
        values = json.loads(reference_document)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("reference case must contain UTF-8 JSON") from error
    if not isinstance(values, dict) or values.get("case_id") != spec.reference_case_id:
        raise ValueError("reference case id does not match expedition specification")
    if set(genotype.parameters) != set(spec.parameter_ranges):
        raise ValueError(
            "candidate genotype does not match expedition parameter ranges"
        )
    candidate_id = candidate_identity(spec, genotype)
    generated = copy.deepcopy(values)
    for path, value in genotype.parameters.items():
        _set_path(generated, path, spec.parameter_ranges[path].clamp(value))
    generated["case_id"] = f"generated_{candidate_id}"
    generated.setdefault("initial_state", {})["seed"] = genotype.seed
    generated["generated"] = {
        "schema_version": GENERATED_CASE_SCHEMA,
        "candidate_id": candidate_id,
        "expedition_id": spec.expedition_id,
        "reference_case_sha256": spec.reference_case_sha256,
        "genotype": genotype.to_dict(),
        "expected_sha256_status": "inherited_reference_values_not_claimed_for_generated_candidate",
    }
    return candidate_id, _canonical(generated)


def _set_path(values: dict[str, Any], path: str, value: float) -> None:
    parts = path.split(".")
    node: Any = values
    for part in parts[:-1]:
        if isinstance(node, list):
            if not part.isdigit() or int(part) >= len(node):
                raise ValueError(f"parameter path does not exist: {path}")
            node = node[int(part)]
        elif isinstance(node, dict) and part in node:
            node = node[part]
        else:
            raise ValueError(f"parameter path does not exist: {path}")
    final = parts[-1]
    if isinstance(node, list):
        if not final.isdigit() or int(final) >= len(node):
            raise ValueError(f"parameter path does not exist: {path}")
        node[int(final)] = value
    elif isinstance(node, dict) and final in node:
        node[final] = value
    else:
        raise ValueError(f"parameter path does not exist: {path}")


def descriptor_from_artifact(artifact: RunArtifact) -> Descriptor:
    """Extract bounded shape and motion measurements from validated checkpoints."""

    densities = tuple(
        state.fields.astype(np.float64, copy=False).sum(axis=0)
        for state in artifact.states
    )
    final = artifact.states[-1]
    masses = np.asarray(final.channel_mass, dtype=np.float64)
    ratio = artifact.metrics.mass_persistence_ratio
    final_density = densities[-1]
    peak = float(final_density.max(initial=0.0))
    occupied_fraction = (
        float(np.count_nonzero(final_density > peak * 0.01)) / final_density.size
        if peak > 0.0
        else 0.0
    )
    spatial_compactness, final_center = _spatial_summary(final_density)
    initial_density = densities[0]
    initial_peak = float(initial_density.max(initial=0.0))
    initial_occupied = (
        float(np.count_nonzero(initial_density > initial_peak * 0.01))
        / initial_density.size
        if initial_peak > 0.0
        else 0.0
    )
    initial_compactness, initial_center = _spatial_summary(initial_density)
    pattern_stability = 1.0 - 0.5 * (
        abs(spatial_compactness - initial_compactness)
        + abs(occupied_fraction - initial_occupied)
    )
    center_displacement = _periodic_center_distance(initial_center, final_center)
    normalized = tuple(_normalized_density(density) for density in densities)
    temporal_activity = (
        float(
            np.mean(
                [
                    0.5 * np.abs(current - previous).sum()
                    for previous, current in zip(
                        normalized[:-1], normalized[1:], strict=True
                    )
                ]
            )
        )
        if len(normalized) > 1
        else 0.0
    )
    mean_density = float(final_density.mean())
    coefficient = (
        float(final_density.std()) / mean_density if mean_density > 0.0 else 0.0
    )
    density_contrast = coefficient / (1.0 + coefficient)
    channel_balance = _normalized_channel_entropy(masses)
    components = {
        "pattern_stability": min(1.0, max(0.0, pattern_stability)),
        "occupied_fraction": occupied_fraction,
        "spatial_compactness": spatial_compactness,
        "temporal_activity": temporal_activity,
        "center_displacement": center_displacement,
        "density_contrast": density_contrast,
        "channel_balance": channel_balance,
    }
    return Descriptor(
        components,
        ratio,
        final.state_sha256,
    )


def _normalized_density(density: np.ndarray) -> np.ndarray:
    total = float(density.sum())
    return density / total if total > 0.0 else np.zeros_like(density)


def _spatial_summary(density: np.ndarray) -> tuple[float, tuple[float, float]]:
    weights = _normalized_density(density)
    if not np.any(weights):
        return 0.0, (0.0, 0.0)
    row_weights = weights.sum(axis=1)
    column_weights = weights.sum(axis=0)
    row_phase = np.exp(2j * np.pi * np.arange(density.shape[0]) / density.shape[0])
    column_phase = np.exp(2j * np.pi * np.arange(density.shape[1]) / density.shape[1])
    row_resultant = np.sum(row_weights * row_phase)
    column_resultant = np.sum(column_weights * column_phase)
    compactness = float((abs(row_resultant) + abs(column_resultant)) / 2.0)
    center = (
        float(np.angle(row_resultant) / (2.0 * np.pi) % 1.0),
        float(np.angle(column_resultant) / (2.0 * np.pi) % 1.0),
    )
    return min(1.0, max(0.0, compactness)), center


def _periodic_center_distance(
    start: tuple[float, float], end: tuple[float, float]
) -> float:
    offsets = [
        min(abs(left - right), 1.0 - abs(left - right))
        for left, right in zip(start, end, strict=True)
    ]
    return min(1.0, math.hypot(*offsets) / math.sqrt(0.5))


def _normalized_channel_entropy(masses: np.ndarray) -> float:
    total = float(masses.sum())
    if total <= 0.0 or masses.size <= 1:
        return 0.0
    fractions = masses / total
    positive = fractions[fractions > 0.0]
    entropy = -float(np.sum(positive * np.log(positive)))
    return min(1.0, max(0.0, entropy / math.log(masses.size)))


def score_descriptor(
    descriptor: Descriptor, existing: Sequence[ArchiveRecord], steering: SteeringWeights
) -> Scores:
    distances = [
        _distance(descriptor.vector, record.descriptor.vector) for record in existing
    ]
    novelty = min(distances) if distances else 1.0
    diversity = (sum(distances) / len(distances)) if distances else 1.0
    components = descriptor.components
    stability = components["pattern_stability"]
    surprise = components["temporal_activity"] * components["density_contrast"]
    occupied_interest = min(1.0, components["occupied_fraction"] * 8.0)
    visual_interest = stability * (
        0.35 * components["temporal_activity"]
        + 0.25 * components["spatial_compactness"]
        + 0.20 * components["density_contrast"]
        + 0.20 * occupied_interest
    )
    total = (
        steering.novelty
        + steering.diversity
        + steering.stability
        + steering.surprise
        + steering.visual_interest
    )
    composite = (
        steering.novelty * novelty
        + steering.diversity * diversity
        + steering.stability * stability
        + steering.surprise * surprise
        + steering.visual_interest * visual_interest
    ) / total
    return Scores(novelty, diversity, stability, surprise, visual_interest, composite)


def _distance(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("descriptor dimensions do not match")
    if not left:
        return 0.0
    return math.sqrt(
        sum((a - b) ** 2 for a, b in zip(left, right, strict=True)) / len(left)
    )


def branch_genotype(
    spec: ExpeditionSpec, archive: Archive, request: BranchRequest
) -> CandidateGenotype:
    if archive.expedition_id != spec.expedition_id:
        raise ValueError("branch archive does not match expedition specification")
    parent = _record_by_id(archive, request.candidate_id)
    values = dict(parent.parameters)
    for name, value in request.parameter_overrides.items():
        if name not in spec.parameter_ranges:
            raise ValueError(f"branch override is outside expedition ranges: {name}")
        values[name] = spec.parameter_ranges[name].clamp(value)
    return CandidateGenotype(
        values,
        request.seed
        if request.seed is not None
        else _seed(spec.seed, "branch", request.to_dict()),
    )


def remix_genotype(
    spec: ExpeditionSpec, archive: Archive, request: RemixRequest
) -> CandidateGenotype:
    if archive.expedition_id != spec.expedition_id:
        raise ValueError("remix archive does not match expedition specification")
    parents = tuple(
        _record_by_id(archive, candidate_id) for candidate_id in request.candidate_ids
    )
    rng = np.random.default_rng(_seed(spec.expedition_id, "remix", request.to_dict()))
    values = {
        name: spec.parameter_ranges[name].clamp(
            parents[int(rng.integers(0, len(parents)))].parameters[name]
        )
        for name in spec.parameter_ranges
    }
    return CandidateGenotype(
        values,
        request.seed
        if request.seed is not None
        else _seed(spec.seed, "remix", request.to_dict()),
    )


def _record_by_id(archive: Archive, candidate_id: str) -> ArchiveRecord:
    for record in archive.records:
        if record.candidate_id == candidate_id:
            return record
    raise ValueError(f"candidate is not retained in archive: {candidate_id}")


def run_expedition(
    workspace: str | Path,
    spec: ExpeditionSpec,
    reference_case: str | Path,
    *,
    mode: str = "archive_guided",
    max_candidates: int | None = None,
    evaluator: Callable[[ExperimentSpec, Path, Path], Path] | None = None,
    initial_genotypes: Sequence[CandidateGenotype] = (),
) -> Archive:
    """Run at most one bounded archive expedition, resuming only matching state.

    ``evaluator`` receives the fully declared experiment spec, case path, and
    intended .agrun path and must return that exact path.  Its output is always
    re-read with ``read_run_artifact`` before scoring.
    """
    if mode not in {"archive_guided", "random"}:
        raise ValueError("mode must be archive_guided or random")
    if max_candidates is not None and max_candidates < 0:
        raise ValueError("max_candidates must be non-negative")
    root = Path(workspace)
    root.mkdir(parents=True, exist_ok=True)
    reference_document = Path(reference_case).read_bytes()
    _initialize_workspace(root, spec)
    checkpoint, archive = _load_workspace_state(root, spec, mode)
    if checkpoint.completed > spec.budget or checkpoint.completed < len(
        archive.records
    ):
        raise ValueError("checkpoint is inconsistent with bounded archive state")
    target = (
        min(spec.budget, checkpoint.completed + max_candidates)
        if max_candidates is not None
        else spec.budget
    )
    for index in range(checkpoint.completed, target):
        genotype, parent_ids, origin = _next_genotype(
            spec, archive, index, mode, initial_genotypes
        )
        candidate_id, case_document = generate_candidate_case(
            reference_document, spec, genotype
        )
        case_path = root / "cases" / f"{candidate_id}.json"
        run_path = root / "runs" / f"{candidate_id}.agrun"
        _write_immutable(case_path, case_document)
        experiment = _experiment_spec(case_document, genotype, candidate_id)
        artifact = _evaluate(experiment, case_path, run_path, evaluator)
        descriptor = descriptor_from_artifact(artifact)
        scores = score_descriptor(descriptor, archive.records, spec.steering)
        record = ArchiveRecord(
            candidate_id,
            parent_ids,
            index,
            genotype.seed,
            genotype.parameters,
            str(case_path.relative_to(root)),
            _sha256(case_document),
            str(run_path.relative_to(root)),
            _sha256(run_path.read_bytes()),
            descriptor,
            scores,
            _cluster(descriptor),
            _bin(descriptor),
            True,
            False,
            {
                "expedition_id": spec.expedition_id,
                "reference_case_sha256": spec.reference_case_sha256,
                "origin": origin,
                "candidate_index": index,
                "genotype": genotype.to_dict(),
            },
        )
        archive = _retain(archive, record)
        checkpoint = CheckpointRecord(
            spec.expedition_id,
            index + 1,
            tuple(record.candidate_id for record in archive.records),
        )
        _atomic_write(root / "archive.json", _canonical(archive.to_dict()))
        _atomic_write(root / "checkpoint.json", _canonical(checkpoint.to_dict()))
    return archive


def run_random_baseline(
    workspace: str | Path,
    spec: ExpeditionSpec,
    reference_case: str | Path,
    **kwargs: Any,
) -> Archive:
    """Run an equal-budget independent random baseline."""
    return run_expedition(workspace, spec, reference_case, mode="random", **kwargs)


def benchmark_expedition(
    guided_workspace: str | Path,
    random_workspace: str | Path,
    spec: ExpeditionSpec,
    reference_case: str | Path,
    **kwargs: Any,
) -> ExpeditionBenchmark:
    """Run or resume comparable guided and random searches with one contract."""
    if "mode" in kwargs:
        raise ValueError("benchmark_expedition selects both modes itself")
    guided = run_expedition(
        guided_workspace, spec, reference_case, mode="archive_guided", **kwargs
    )
    random = run_expedition(
        random_workspace, spec, reference_case, mode="random", **kwargs
    )
    return ExpeditionBenchmark(guided, random)


def run_branch_expedition(
    workspace: str | Path,
    spec: ExpeditionSpec,
    reference_case: str | Path,
    source_archive: Archive,
    request: BranchRequest,
    *,
    evaluator: Callable[[ExperimentSpec, Path, Path], Path] | None = None,
) -> Archive:
    """Start or recover a child expedition with explicit parent provenance."""

    genotype = branch_genotype(spec, source_archive, request)
    return _run_steered_expedition(
        workspace,
        spec,
        reference_case,
        genotype,
        parent_ids=(request.candidate_id,),
        origin="branch",
        request=request.to_dict(),
        evaluator=evaluator,
    )


def run_remix_expedition(
    workspace: str | Path,
    spec: ExpeditionSpec,
    reference_case: str | Path,
    source_archive: Archive,
    request: RemixRequest,
    *,
    evaluator: Callable[[ExperimentSpec, Path, Path], Path] | None = None,
) -> Archive:
    """Start or recover an expedition seeded by multiple retained parents."""

    genotype = remix_genotype(spec, source_archive, request)
    return _run_steered_expedition(
        workspace,
        spec,
        reference_case,
        genotype,
        parent_ids=request.candidate_ids,
        origin="remix",
        request=request.to_dict(),
        evaluator=evaluator,
    )


def _run_steered_expedition(
    workspace: str | Path,
    spec: ExpeditionSpec,
    reference_case: str | Path,
    genotype: CandidateGenotype,
    *,
    parent_ids: tuple[str, ...],
    origin: str,
    request: Mapping[str, Any],
    evaluator: Callable[[ExperimentSpec, Path, Path], Path] | None,
) -> Archive:
    root = Path(workspace)
    checkpoint_path = root / "checkpoint.json"
    if checkpoint_path.exists():
        checkpoint, archive = _load_workspace_state(root, spec, "archive_guided")
        if checkpoint.completed != 1:
            raise ValueError(
                "steered workspace must contain exactly its one seeded candidate"
            )
    else:
        archive = run_expedition(
            root,
            spec,
            reference_case,
            max_candidates=1,
            evaluator=evaluator,
            initial_genotypes=(genotype,),
        )
    candidate_id = candidate_identity(spec, genotype)
    record = _record_by_id(archive, candidate_id)
    tagged_provenance = {
        **record.provenance,
        "origin": origin,
        "steering_request": dict(request),
    }
    tagged = replace(
        record,
        parent_ids=parent_ids,
        provenance=tagged_provenance,
    )
    if tagged == record:
        return archive
    records = tuple(
        tagged if item.candidate_id == candidate_id else item
        for item in archive.records
    )
    tagged_archive = Archive(
        archive.expedition_id,
        archive.capacity,
        archive.strategy,
        archive.evaluated_count,
        records,
    )
    _atomic_write(root / "archive.json", _canonical(tagged_archive.to_dict()))
    return tagged_archive


def _initialize_workspace(root: Path, spec: ExpeditionSpec) -> None:
    expedition_path = root / "expedition.json"
    if expedition_path.exists():
        existing = expedition_path.read_bytes()
        if existing != spec.document:
            raise ValueError(
                "refusing to use workspace with a mismatched expedition specification"
            )
    else:
        _write_immutable(expedition_path, spec.document)
    (root / "cases").mkdir(exist_ok=True)
    (root / "runs").mkdir(exist_ok=True)


def _load_workspace_state(
    root: Path, spec: ExpeditionSpec, mode: str
) -> tuple[CheckpointRecord, Archive]:
    checkpoint_path, archive_path = root / "checkpoint.json", root / "archive.json"
    checkpoint = (
        CheckpointRecord.from_document(checkpoint_path.read_bytes())
        if checkpoint_path.exists()
        else CheckpointRecord(spec.expedition_id, 0, ())
    )
    archive = (
        Archive.from_document(archive_path.read_bytes())
        if archive_path.exists()
        else Archive(spec.expedition_id, spec.archive_capacity, mode, 0, ())
    )
    if (
        checkpoint.expedition_id != spec.expedition_id
        or archive.expedition_id != spec.expedition_id
        or archive.capacity != spec.archive_capacity
        or archive.strategy != mode
    ):
        raise ValueError(
            "checkpoint or archive does not match expedition specification"
        )
    archive_ids = tuple(record.candidate_id for record in archive.records)
    if (
        checkpoint.completed == archive.evaluated_count
        and checkpoint.archive_ids == archive_ids
    ):
        return checkpoint, archive
    if archive.evaluated_count == checkpoint.completed + 1:
        _verify_archive_files(root, archive)
        checkpoint = CheckpointRecord(
            spec.expedition_id, archive.evaluated_count, archive_ids
        )
        _atomic_write(checkpoint_path, _canonical(checkpoint.to_dict()))
        return checkpoint, archive
    raise ValueError("checkpoint and archive do not describe a recoverable commit")


def _verify_archive_files(root: Path, archive: Archive) -> None:
    for record in archive.records:
        for relative, expected, label in (
            (record.case_path, record.case_sha256, "case"),
            (record.run_path, record.run_sha256, "run"),
        ):
            path = (root / relative).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                raise ValueError(f"archive {label} path is unavailable: {relative}")
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                raise ValueError(f"archive {label} hash does not match: {relative}")


def _next_genotype(
    spec: ExpeditionSpec,
    archive: Archive,
    index: int,
    mode: str,
    initial: Sequence[CandidateGenotype],
) -> tuple[CandidateGenotype, tuple[str, ...], str]:
    if index < len(initial):
        genotype = initial[index]
        if set(genotype.parameters) != set(spec.parameter_ranges):
            raise ValueError(
                "initial genotype does not match expedition parameter ranges"
            )
        return genotype, (), "initial"
    if mode == "random" or not archive.records:
        return random_genotype(spec, index, stream=mode), (), mode

    parent = max(
        archive.records,
        key=lambda record: (
            record.scores.novelty,
            record.scores.diversity,
            record.scores.composite,
            record.candidate_id,
        ),
    )
    candidates: list[tuple[CandidateGenotype, tuple[str, ...], str]] = [
        (
            mutate_genotype(
                spec,
                CandidateGenotype(parent.parameters, parent.seed),
                index * 32 + proposal,
            ),
            (parent.candidate_id,),
            "archive_mutation",
        )
        for proposal in range(32)
    ]
    candidates.extend(
        (
            random_genotype(
                spec,
                index * 32 + proposal,
                stream="archive_global",
            ),
            (),
            "archive_global",
        )
        for proposal in range(32)
    )
    genotype, parent_ids, origin = max(
        candidates,
        key=lambda candidate: (
            _genotype_novelty(spec, candidate[0], archive.records),
            candidate_identity(spec, candidate[0]),
        ),
    )
    return genotype, parent_ids, origin


def _genotype_novelty(
    spec: ExpeditionSpec, genotype: CandidateGenotype, records: Sequence[ArchiveRecord]
) -> float:
    if not records:
        return 1.0

    def distance(record: ArchiveRecord) -> float:
        return math.sqrt(
            sum(
                (
                    (genotype.parameters[name] - record.parameters[name])
                    / max(
                        spec.parameter_ranges[name].maximum
                        - spec.parameter_ranges[name].minimum,
                        1e-12,
                    )
                )
                ** 2
                for name in spec.parameter_ranges
            )
        )

    return min(distance(record) for record in records)


def _experiment_spec(
    case_document: bytes, genotype: CandidateGenotype, candidate_id: str
) -> ExperimentSpec:
    values = json.loads(case_document)
    checkpoints = tuple(int(step) for step in values["run"]["checkpoints"])
    return ExperimentSpec(
        case_id=str(values["case_id"]),
        case_sha256=_sha256(case_document),
        condition=f"expedition:{candidate_id}",
        seed=genotype.seed,
        steps=int(values["run"]["steps"]),
        checkpoints=checkpoints,
    )


def _evaluate(
    experiment: ExperimentSpec,
    case_path: Path,
    run_path: Path,
    evaluator: Callable[[ExperimentSpec, Path, Path], Path] | None,
) -> RunArtifact:
    if run_path.exists():
        artifact = read_run_artifact(run_path)
        if artifact.spec.run_id != experiment.run_id:
            raise ValueError(
                "existing run artifact does not match candidate experiment"
            )
        return artifact
    if evaluator is None:
        artifact = execute_experiment(
            experiment,
            case_path,
            backend="numpy_optimized",
        )
        write_run_artifact(run_path, artifact)
        return read_run_artifact(run_path)
    returned = Path(evaluator(experiment, case_path, run_path))
    if returned != run_path or not run_path.exists():
        raise ValueError(
            "evaluator must create and return the requested run artifact path"
        )
    artifact = read_run_artifact(run_path)
    if artifact.spec.run_id != experiment.run_id:
        raise ValueError("evaluator artifact does not match candidate experiment")
    return artifact


def _retain(archive: Archive, candidate: ArchiveRecord) -> Archive:
    records = [*archive.records, candidate]
    if len(records) > archive.capacity:
        victim = min(
            records,
            key=lambda record: (
                record.bookmarked,
                record.scores.composite,
                record.scores.novelty,
                record.candidate_id,
            ),
        )
        if victim.bookmarked:
            raise ValueError("archive capacity is exhausted by bookmarked records")
        records.remove(victim)
    retained = {record.candidate_id for record in records}
    if any(record.candidate_id == candidate.candidate_id for record in archive.records):
        return Archive(
            archive.expedition_id,
            archive.capacity,
            archive.strategy,
            archive.evaluated_count + 1,
            archive.records,
        )
    return Archive(
        archive.expedition_id,
        archive.capacity,
        archive.strategy,
        archive.evaluated_count + 1,
        tuple(
            _with_retained(record, record.candidate_id in retained)
            for record in records
        ),
    )


def _with_retained(record: ArchiveRecord, retained: bool) -> ArchiveRecord:
    return ArchiveRecord(
        record.candidate_id,
        record.parent_ids,
        record.generation,
        record.seed,
        record.parameters,
        record.case_path,
        record.case_sha256,
        record.run_path,
        record.run_sha256,
        record.descriptor,
        record.scores,
        record.cluster,
        record.bin_label,
        retained,
        record.bookmarked,
        record.provenance,
    )


def _cluster(descriptor: Descriptor) -> str:
    return (
        f"cluster-{int(descriptor.components['spatial_compactness'] * 4):02d}-"
        f"{int(descriptor.components['temporal_activity'] * 8):02d}"
    )


def _bin(descriptor: Descriptor) -> str:
    return (
        f"motion-{int(descriptor.components['temporal_activity'] * 10):02d}-"
        f"shape-{int(descriptor.components['spatial_compactness'] * 10):02d}"
    )


def _write_immutable(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(
                f"refusing to overwrite mismatched immutable artifact: {path}"
            )
        return
    try:
        with path.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        if path.read_bytes() != payload:
            raise ValueError(
                f"refusing to overwrite mismatched immutable artifact: {path}"
            )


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
