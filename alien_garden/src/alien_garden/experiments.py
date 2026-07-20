"""Versioned deterministic specifications for Alien Garden experiments."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Mapping

import numpy as np

from .ecology import EcologySpec

EXPERIMENT_SPEC_SCHEMA = "alien-garden-experiment-spec-v0.2"
RNG_SCHEMA = "alien-garden-named-rng-v0.1"
_DEFAULT_RNG_STREAMS = ("initialization", "interventions")


class InterventionKind(StrEnum):
    """Supported deterministic ledger events."""

    NOOP = "noop"
    RESOURCE_INPUT = "resource_input"
    RESOURCE_REGENERATION = "resource_regeneration"
    RESOURCE_CONSUME = "resource_consume"
    RESOURCE_LOSS = "resource_loss"


@dataclass(frozen=True, slots=True)
class InterventionSpec:
    """One deterministic intervention scheduled at an exact simulation step."""

    step: int
    kind: InterventionKind
    resource: str = "energy"
    amount: float = 0.0

    def __post_init__(self) -> None:
        if self.step < 0:
            raise ValueError("intervention step must be non-negative")
        if not self.resource or not self.resource.isidentifier():
            raise ValueError("intervention resource must be a non-empty identifier")
        if not math.isfinite(self.amount) or self.amount < 0:
            raise ValueError("intervention amount must be finite and non-negative")
        if self.kind is InterventionKind.NOOP and self.amount != 0:
            raise ValueError("noop intervention amount must be zero")
        if self.kind is not InterventionKind.NOOP and self.amount <= 0:
            raise ValueError("resource intervention amount must be positive")

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "kind": self.kind.value,
            "resource": self.resource,
            "amount": self.amount,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> InterventionSpec:
        _require_keys(values, {"step", "kind", "resource", "amount"}, "intervention")
        return cls(
            step=int(values["step"]),
            kind=InterventionKind(values["kind"]),
            resource=str(values["resource"]),
            amount=float(values["amount"]),
        )


@dataclass(frozen=True, slots=True)
class NamedRngStreams:
    """Independent deterministic NumPy generators derived from one master seed."""

    master_seed: int
    names: tuple[str, ...] = _DEFAULT_RNG_STREAMS

    def __post_init__(self) -> None:
        if self.master_seed < 0:
            raise ValueError("RNG master seed must be non-negative")
        if not self.names or len(set(self.names)) != len(self.names):
            raise ValueError("RNG stream names must be non-empty and unique")
        if any(not name or not name.isidentifier() for name in self.names):
            raise ValueError("RNG stream names must be identifiers")

    @property
    def seeds(self) -> Mapping[str, int]:
        return MappingProxyType({name: self.seed_for(name) for name in self.names})

    def seed_for(self, name: str) -> int:
        if name not in self.names:
            raise KeyError(f"undeclared RNG stream: {name}")
        payload = _canonical_json(
            {
                "schema_version": RNG_SCHEMA,
                "master_seed": self.master_seed,
                "name": name,
            }
        )
        return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")

    def generator(self, name: str) -> np.random.Generator:
        return np.random.default_rng(self.seed_for(name))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": RNG_SCHEMA,
            "master_seed": self.master_seed,
            "streams": [
                {"name": name, "seed": self.seed_for(name)} for name in self.names
            ],
        }


@dataclass(frozen=True, slots=True)
class ExperimentSpec:
    """Complete identity-bearing specification for one scientific run."""

    case_id: str
    case_sha256: str
    condition: str
    seed: int
    steps: int
    checkpoints: tuple[int, ...]
    interventions: tuple[InterventionSpec, ...] = ()
    ecology: EcologySpec = field(default_factory=EcologySpec.disabled)
    rng_streams: tuple[str, ...] = _DEFAULT_RNG_STREAMS

    def __post_init__(self) -> None:
        object.__setattr__(self, "interventions", tuple(self.interventions))
        if not self.case_id or not self.condition:
            raise ValueError("case_id and condition must be non-empty")
        if not _is_sha256(self.case_sha256):
            raise ValueError("case_sha256 must be a lowercase SHA-256 value")
        if self.seed < 0 or self.steps < 0:
            raise ValueError("seed and steps must be non-negative")
        if (
            not self.checkpoints
            or self.checkpoints[0] != 0
            or self.checkpoints != tuple(sorted(set(self.checkpoints)))
            or self.checkpoints[-1] > self.steps
        ):
            raise ValueError(
                "checkpoints must be unique, ordered, start at 0, and fit the run"
            )
        if tuple(item.step for item in self.interventions) != tuple(
            sorted(item.step for item in self.interventions)
        ):
            raise ValueError("interventions must be ordered by step")
        if any(item.step > self.steps for item in self.interventions):
            raise ValueError("interventions must fit inside the run")
        if any(item.step > self.steps for item in self.ecology.input_schedule):
            raise ValueError("resource inputs must fit inside the run")
        if (
            self.ecology.coupling_activation_step is not None
            and self.ecology.coupling_activation_step > self.steps
        ):
            raise ValueError("coupling activation step must fit inside the run")
        NamedRngStreams(self.seed, self.rng_streams)

    @property
    def run_id(self) -> str:
        return hashlib.sha256(self.canonical_document).hexdigest()

    @property
    def canonical_document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def named_rng(self) -> NamedRngStreams:
        return NamedRngStreams(self.seed, self.rng_streams)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": EXPERIMENT_SPEC_SCHEMA,
            "case_id": self.case_id,
            "case_sha256": self.case_sha256,
            "condition": self.condition,
            "seed": self.seed,
            "steps": self.steps,
            "checkpoints": list(self.checkpoints),
            "interventions": [item.to_dict() for item in self.interventions],
            "ecology": self.ecology.to_dict(),
            "rng": self.named_rng.to_dict(),
        }

    @classmethod
    def from_document(cls, document: bytes) -> ExperimentSpec:
        try:
            values = json.loads(document)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(
                "experiment specification must contain UTF-8 JSON"
            ) from error
        if not isinstance(values, dict):
            raise ValueError("experiment specification must be a JSON object")
        _require_keys(
            values,
            {
                "schema_version",
                "case_id",
                "case_sha256",
                "condition",
                "seed",
                "steps",
                "checkpoints",
                "interventions",
                "ecology",
                "rng",
            },
            "experiment specification",
        )
        if values["schema_version"] != EXPERIMENT_SPEC_SCHEMA:
            raise ValueError("unsupported experiment specification schema_version")
        rng = values["rng"]
        if not isinstance(rng, dict):
            raise ValueError("rng must be an object")
        _require_keys(rng, {"schema_version", "master_seed", "streams"}, "rng")
        if rng["schema_version"] != RNG_SCHEMA:
            raise ValueError("unsupported named RNG schema_version")
        names = tuple(str(stream["name"]) for stream in rng["streams"])
        result = cls(
            case_id=str(values["case_id"]),
            case_sha256=str(values["case_sha256"]),
            condition=str(values["condition"]),
            seed=int(values["seed"]),
            steps=int(values["steps"]),
            checkpoints=tuple(int(step) for step in values["checkpoints"]),
            interventions=tuple(
                InterventionSpec.from_dict(item) for item in values["interventions"]
            ),
            ecology=EcologySpec.from_dict(values["ecology"]),
            rng_streams=names,
        )
        if int(rng["master_seed"]) != result.seed:
            raise ValueError("RNG master seed must match the experiment seed")
        declared_seeds = {
            str(item["name"]): int(item["seed"]) for item in rng["streams"]
        }
        if declared_seeds != dict(result.named_rng.seeds):
            raise ValueError("declared RNG stream seeds do not match their derivation")
        if result.canonical_document != document:
            raise ValueError("experiment specification is not canonical JSON")
        return result


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and all(
        character in "0123456789abcdef" for character in value
    )


def _require_keys(values: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(values) != expected:
        raise ValueError(f"{label} keys must be exactly {sorted(expected)}")
