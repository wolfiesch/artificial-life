"""Matter-bound passive trait packets and conservative identity evidence.

The packet implemented here is deliberately passive: it travels through the
same numerical transport as matter and can copy with bounded variation at a
qualified checkpoint split, but it does not change Flow-Lenia behavior.  This
establishes a mechanical inheritance test without claiming biological heredity.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import tempfile
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from ._version import __version__
from .contracts import WorldState
from .ecology import ResourceDynamics
from .flow_lenia import OptimizedNumpyFlowLenia, ReferenceFlowLenia, seeded_patch_state
from .identity import (
    IdentityTrackingSpec,
    PersistentComponentIdentity,
    root_identities,
    track_identity_transition,
)
from .lineage import (
    LineageObservation,
    LineageObservationSpec,
    SegmentedComponent,
    SplitCandidateObservation,
    observe_lineage_states,
    segment_components,
)
from .reference_case import parse_reference_case
from .run_artifact import RunArtifact, read_run_artifact
from .trajectory import artifact_sha256

TRAIT_PACKET_SPEC_SCHEMA = "alien-garden-trait-packet-spec-v0.1"
HERITAGE_ARTIFACT_SCHEMA = "alien-garden-heritage-artifact-v0.1"
HERITAGE_SUFFIX = ".agheritage"
PROOF_BOUNDARY = (
    "passive matter-bound marker transport, conservative checkpoint identity, "
    "and bounded split-copy evidence only; not organism identity, reproduction, "
    "functional heredity, fitness, adaptation, evolution, or open-endedness evidence"
)
_EXPECTED_MEMBERS = frozenset(
    {
        "manifest.json",
        "trait_spec.json",
        "identity_spec.json",
        "lineage_observation.json",
        "trait_fields.npy",
        "observations.json",
    }
)
_COMPONENT_MEMBERS = _EXPECTED_MEMBERS - {"manifest.json"}
_IDENTITY_TRANSITIONS = frozenset(
    {"origin", "continued", "split_child", "unresolved_merge", "unresolved"}
)


@dataclass(frozen=True, slots=True)
class TraitPacketSpec:
    """Declared passive marker bounds and deterministic mutation settings."""

    name: str = "matter_marker"
    initial_value: float = 0.5
    minimum_value: float = 0.0
    maximum_value: float = 1.0
    mutation_scale: float = 0.05
    copy_tolerance: float = 1e-4
    mutation_seed: int = 0

    def __post_init__(self) -> None:
        if not self.name or not self.name.isidentifier():
            raise ValueError("trait packet name must be an identifier")
        numeric = (
            self.initial_value,
            self.minimum_value,
            self.maximum_value,
            self.mutation_scale,
            self.copy_tolerance,
        )
        if any(not math.isfinite(value) for value in numeric):
            raise ValueError("trait packet values must be finite")
        if self.minimum_value >= self.maximum_value:
            raise ValueError("trait packet minimum must be below maximum")
        if not self.minimum_value <= self.initial_value <= self.maximum_value:
            raise ValueError("initial trait value must fit declared bounds")
        if self.mutation_scale < 0 or self.copy_tolerance < 0:
            raise ValueError("trait mutation and copy tolerance cannot be negative")
        if self.mutation_scale > self.maximum_value - self.minimum_value:
            raise ValueError("trait mutation scale cannot exceed the value range")
        if self.mutation_seed < 0:
            raise ValueError("trait mutation seed must be non-negative")

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": TRAIT_PACKET_SPEC_SCHEMA,
            "name": self.name,
            "initial_value": self.initial_value,
            "minimum_value": self.minimum_value,
            "maximum_value": self.maximum_value,
            "mutation_scale": self.mutation_scale,
            "copy_tolerance": self.copy_tolerance,
            "mutation_seed": self.mutation_seed,
            "passive": True,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> TraitPacketSpec:
        expected = {
            "schema_version",
            "name",
            "initial_value",
            "minimum_value",
            "maximum_value",
            "mutation_scale",
            "copy_tolerance",
            "mutation_seed",
            "passive",
        }
        _require_keys(values, expected, "trait packet specification")
        if values["schema_version"] != TRAIT_PACKET_SPEC_SCHEMA:
            raise ValueError("unsupported trait packet specification")
        if values["passive"] is not True:
            raise ValueError("v0.1 trait packets must be passive")
        return cls(
            name=str(values["name"]),
            initial_value=float(values["initial_value"]),
            minimum_value=float(values["minimum_value"]),
            maximum_value=float(values["maximum_value"]),
            mutation_scale=float(values["mutation_scale"]),
            copy_tolerance=float(values["copy_tolerance"]),
            mutation_seed=int(values["mutation_seed"]),
        )


@dataclass(frozen=True, slots=True)
class TraitFieldState:
    """One immutable extensive marker-cargo field bound to a matter state."""

    step: int
    matter_state_sha256: str
    cargo: np.ndarray

    def __post_init__(self) -> None:
        cargo = np.ascontiguousarray(self.cargo, dtype=np.float32)
        if self.step < 0 or not _is_sha256(self.matter_state_sha256):
            raise ValueError("trait state requires a valid step and matter hash")
        if cargo.ndim != 3 or min(cargo.shape) < 1:
            raise ValueError("trait cargo must have [channels, height, width] shape")
        if not np.isfinite(cargo).all() or np.any(cargo < 0):
            raise ValueError("trait cargo must be finite and non-negative")
        cargo.setflags(write=False)
        object.__setattr__(self, "cargo", cargo)

    @property
    def state_sha256(self) -> str:
        digest = hashlib.sha256()
        digest.update(str(self.step).encode("ascii"))
        digest.update(self.matter_state_sha256.encode("ascii"))
        digest.update(self.cargo.dtype.str.encode("ascii"))
        digest.update(_canonical_json({"shape": list(self.cargo.shape)}))
        digest.update(self.cargo.tobytes(order="C"))
        return digest.hexdigest()

    @property
    def total_cargo(self) -> float:
        return float(self.cargo.sum(dtype=np.float64))


@dataclass(frozen=True, slots=True)
class ComponentIdentity:
    """A conservative persistent label for one checkpoint component."""

    component_id: str
    step: int
    lineage_id: str
    transition: str
    previous_lineage_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "previous_lineage_ids", tuple(self.previous_lineage_ids)
        )
        if not _is_sha256(self.component_id) or not _is_sha256(self.lineage_id):
            raise ValueError("component identity values must be SHA-256 hashes")
        if self.step < 0 or self.transition not in _IDENTITY_TRANSITIONS:
            raise ValueError("component identity transition is invalid")
        if any(not _is_sha256(value) for value in self.previous_lineage_ids):
            raise ValueError("previous lineage identifiers must be SHA-256 hashes")
        if self.transition == "origin" and self.previous_lineage_ids:
            raise ValueError("origin identities cannot declare previous lineages")
        if self.transition != "origin" and not self.previous_lineage_ids:
            raise ValueError("non-origin identities require previous lineages")

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "step": self.step,
            "lineage_id": self.lineage_id,
            "transition": self.transition,
            "previous_lineage_ids": list(self.previous_lineage_ids),
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ComponentIdentity:
        _require_keys(
            values,
            {
                "component_id",
                "step",
                "lineage_id",
                "transition",
                "previous_lineage_ids",
            },
            "component identity",
        )
        return cls(
            component_id=str(values["component_id"]),
            step=int(values["step"]),
            lineage_id=str(values["lineage_id"]),
            transition=str(values["transition"]),
            previous_lineage_ids=tuple(
                str(value) for value in values["previous_lineage_ids"]
            ),
        )


@dataclass(frozen=True, slots=True)
class TraitInheritanceEvent:
    """One qualified split with pre-copy and bounded post-mutation marker values."""

    split_id: str
    parent_component_id: str
    child_component_ids: tuple[str, ...]
    parent_value: float
    child_values_before: tuple[float, ...]
    mutation_deltas: tuple[float, ...]
    child_values_after: tuple[float, ...]
    copy_tolerance: float
    mutation_scale: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "child_component_ids", tuple(self.child_component_ids))
        object.__setattr__(self, "child_values_before", tuple(self.child_values_before))
        object.__setattr__(self, "mutation_deltas", tuple(self.mutation_deltas))
        object.__setattr__(self, "child_values_after", tuple(self.child_values_after))
        count = len(self.child_component_ids)
        if not _is_sha256(self.split_id) or not _is_sha256(self.parent_component_id):
            raise ValueError("inheritance event identities must be SHA-256 hashes")
        if count < 2 or any(
            not _is_sha256(value) for value in self.child_component_ids
        ):
            raise ValueError("inheritance event requires at least two children")
        if not all(
            len(values) == count
            for values in (
                self.child_values_before,
                self.mutation_deltas,
                self.child_values_after,
            )
        ):
            raise ValueError("inheritance event child values must align")
        numeric = (
            self.parent_value,
            *self.child_values_before,
            *self.mutation_deltas,
            *self.child_values_after,
            self.copy_tolerance,
            self.mutation_scale,
        )
        if any(not math.isfinite(value) for value in numeric):
            raise ValueError("inheritance event values must be finite")
        if self.copy_tolerance < 0 or self.mutation_scale < 0:
            raise ValueError("inheritance tolerances cannot be negative")
        if any(
            not math.isclose(
                after,
                self.parent_value + delta,
                rel_tol=0.0,
                abs_tol=1e-6,
            )
            for after, delta in zip(
                self.child_values_after, self.mutation_deltas, strict=True
            )
        ):
            raise ValueError("child trait values must equal parent plus mutation")

    @property
    def copy_errors(self) -> tuple[float, ...]:
        return tuple(
            abs(value - self.parent_value) for value in self.child_values_before
        )

    @property
    def marker_copy_observed(self) -> bool:
        return assess_marker_copy(
            self.parent_value,
            self.child_values_before,
            packets_present=(True,) * len(self.child_values_before),
            tolerance=self.copy_tolerance,
        )

    @property
    def bounded_variation_observed(self) -> bool:
        return all(abs(value) <= self.mutation_scale for value in self.mutation_deltas)

    def to_dict(self) -> dict[str, Any]:
        return {
            "split_id": self.split_id,
            "parent_component_id": self.parent_component_id,
            "child_component_ids": list(self.child_component_ids),
            "parent_value": self.parent_value,
            "child_values_before": list(self.child_values_before),
            "copy_errors": list(self.copy_errors),
            "copy_tolerance": self.copy_tolerance,
            "marker_copy_observed": self.marker_copy_observed,
            "mutation_deltas": list(self.mutation_deltas),
            "mutation_scale": self.mutation_scale,
            "child_values_after": list(self.child_values_after),
            "bounded_variation_observed": self.bounded_variation_observed,
            "functional_trait": False,
            "supports_functional_heredity": False,
            "reason": (
                "the passive marker was copied with bounded variation, but it does "
                "not alter behavior and the components are not validated organisms"
            ),
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> TraitInheritanceEvent:
        expected = {
            "split_id",
            "parent_component_id",
            "child_component_ids",
            "parent_value",
            "child_values_before",
            "copy_errors",
            "copy_tolerance",
            "marker_copy_observed",
            "mutation_deltas",
            "mutation_scale",
            "child_values_after",
            "bounded_variation_observed",
            "functional_trait",
            "supports_functional_heredity",
            "reason",
        }
        _require_keys(values, expected, "trait inheritance event")
        if (
            values["functional_trait"] is not False
            or values["supports_functional_heredity"] is not False
        ):
            raise ValueError("v0.1 heritage cannot support functional heredity")
        result = cls(
            split_id=str(values["split_id"]),
            parent_component_id=str(values["parent_component_id"]),
            child_component_ids=tuple(
                str(value) for value in values["child_component_ids"]
            ),
            parent_value=float(values["parent_value"]),
            child_values_before=tuple(
                float(value) for value in values["child_values_before"]
            ),
            mutation_deltas=tuple(float(value) for value in values["mutation_deltas"]),
            child_values_after=tuple(
                float(value) for value in values["child_values_after"]
            ),
            copy_tolerance=float(values["copy_tolerance"]),
            mutation_scale=float(values["mutation_scale"]),
        )
        derived = {
            "copy_errors": list(result.copy_errors),
            "marker_copy_observed": result.marker_copy_observed,
            "bounded_variation_observed": result.bounded_variation_observed,
        }
        if any(
            values[name] != expected_value for name, expected_value in derived.items()
        ):
            raise ValueError("trait inheritance derived values do not match")
        return result


@dataclass(frozen=True, slots=True)
class HeritageArtifact:
    """Strict source-bound passive-trait and conservative-identity evidence."""

    source_run_id: str
    source_artifact_sha256: str
    trait_specification: TraitPacketSpec
    identity_specification: IdentityTrackingSpec
    lineage_observation: LineageObservation
    trait_states: tuple[TraitFieldState, ...]
    identities: tuple[ComponentIdentity, ...]
    inheritance_events: tuple[TraitInheritanceEvent, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "trait_states", tuple(self.trait_states))
        object.__setattr__(self, "identities", tuple(self.identities))
        object.__setattr__(self, "inheritance_events", tuple(self.inheritance_events))
        if not _is_sha256(self.source_run_id) or not _is_sha256(
            self.source_artifact_sha256
        ):
            raise ValueError("heritage source identities must be SHA-256 hashes")
        if (
            self.lineage_observation.run_id != self.source_run_id
            or self.lineage_observation.source_artifact_sha256
            != self.source_artifact_sha256
        ):
            raise ValueError("heritage source does not match its lineage observation")
        steps = tuple(state.step for state in self.trait_states)
        if steps != self.lineage_observation.checkpoint_steps:
            raise ValueError("trait states must match lineage checkpoints")
        component_ids = {
            component.component_id for component in self.lineage_observation.components
        }
        identity_ids = {identity.component_id for identity in self.identities}
        if component_ids != identity_ids or len(identity_ids) != len(self.identities):
            raise ValueError("every component must have one identity record")
        split_ids = {
            split.split_id for split in self.lineage_observation.split_candidates
        }
        event_ids = {event.split_id for event in self.inheritance_events}
        if not event_ids.issubset(split_ids) or len(event_ids) != len(
            self.inheritance_events
        ):
            raise ValueError(
                "inheritance events must reference unique candidate splits"
            )

    @property
    def observations(self) -> dict[str, Any]:
        marker_count = sum(
            event.marker_copy_observed for event in self.inheritance_events
        )
        bounded_count = sum(
            event.bounded_variation_observed for event in self.inheritance_events
        )
        return {
            "schema_version": HERITAGE_ARTIFACT_SCHEMA,
            "identities": [item.to_dict() for item in self.identities],
            "inheritance_events": [item.to_dict() for item in self.inheritance_events],
            "summary": {
                "identity_count": len(self.identities),
                "component_split_candidate_count": len(
                    self.lineage_observation.split_candidates
                ),
                "qualified_split_count": len(self.inheritance_events),
                "mechanical_marker_copy_count": marker_count,
                "bounded_variation_count": bounded_count,
                "functional_heredity_supported_count": 0,
            },
            "proof_boundary": PROOF_BOUNDARY,
        }


def assess_marker_copy(
    parent_value: float,
    child_values: tuple[float, ...],
    *,
    packets_present: tuple[bool, ...],
    tolerance: float,
) -> bool:
    """Require explicit packets as well as numeric parent-child resemblance."""

    if (
        not math.isfinite(parent_value)
        or not child_values
        or len(child_values) != len(packets_present)
        or not math.isfinite(tolerance)
        or tolerance < 0
        or any(not math.isfinite(value) for value in child_values)
    ):
        raise ValueError("marker-copy assessment inputs are invalid")
    return all(packets_present) and all(
        abs(value - parent_value) <= tolerance for value in child_values
    )


def load_trait_packet_spec(path: str | Path) -> TraitPacketSpec:
    """Load one strict passive-trait declaration."""

    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "trait packet specification must contain UTF-8 JSON"
        ) from error
    if not isinstance(values, dict):
        raise ValueError("trait packet specification must be a JSON object")
    return TraitPacketSpec.from_dict(values)


def generate_heritage_artifact(
    source_artifact_path: str | Path,
    trait_specification: TraitPacketSpec,
    lineage_specification: LineageObservationSpec,
    identity_specification: IdentityTrackingSpec,
) -> HeritageArtifact:
    """Replay one validated run and carry a passive marker through its exact flow."""

    source_path = Path(source_artifact_path)
    source_sha256 = artifact_sha256(source_path)
    run = read_run_artifact(source_path)
    case = parse_reference_case(run.case_document)
    config = replace(case.config, seed=run.spec.named_rng.seed_for("initialization"))
    engines = {
        "numpy_reference": ReferenceFlowLenia,
        "numpy_optimized": OptimizedNumpyFlowLenia,
    }
    if run.provenance.backend not in engines:
        raise ValueError("heritage replay requires a supported NumPy backend")
    engine = engines[run.provenance.backend](config, case.rule)
    state = seeded_patch_state(
        config, patch_size=case.patch_size, amplitude=case.initial_amplitude
    )
    dynamics = ResourceDynamics(run.spec.ecology, (config.height, config.width))
    resource = dynamics.initial_state()
    lineage = observe_lineage_states(
        run.states,
        run_id=run.spec.run_id,
        source_artifact_sha256=source_sha256,
        specification=lineage_specification,
    )
    regions = {
        checkpoint.step: {
            item.observation.component_id: item
            for item in segment_components(
                checkpoint, run.spec.run_id, lineage_specification
            )
        }
        for checkpoint in run.states
    }
    identities = _track_identities(
        run.states,
        regions,
        identity_specification,
    )
    source_by_step = {item.step: item for item in run.states}
    resource_by_step = {item.step: item for item in run.resource_states}
    if state.state_sha256 != source_by_step[0].state_sha256:
        raise ValueError("heritage initial matter does not match the source run")
    trait = TraitFieldState(
        step=0,
        matter_state_sha256=state.state_sha256,
        cargo=state.fields * np.float32(trait_specification.initial_value),
    )
    trait_checkpoints: dict[int, TraitFieldState] = {0: trait}
    identity_by_component = {item.component_id: item for item in identities}
    splits_by_child_step = {
        split.child_step: split
        for split in lineage.split_candidates
        if all(
            identity_by_component[component_id].transition == "split_child"
            for component_id in split.child_component_ids
        )
    }
    events: list[TraitInheritanceEvent] = []
    for step in range(1, run.spec.steps + 1):
        resource, _, consumption = dynamics.advance(resource, state)
        previous = state
        previous_trait = trait
        transported, velocity = engine.advance(previous)
        state, growth, metabolic_cost = dynamics.coupled_matter_fields(
            previous, transported, consumption
        )
        trait = _advance_trait(
            previous_trait,
            previous,
            transported,
            state,
            growth,
            metabolic_cost,
            velocity,
            engine,
            trait_specification,
        )
        if step not in source_by_step:
            continue
        if state.state_sha256 != source_by_step[step].state_sha256:
            raise ValueError(
                f"heritage matter replay diverged from source at step {step}"
            )
        if resource.state_sha256 != resource_by_step[step].state_sha256:
            raise ValueError(
                f"heritage resource replay diverged from source at step {step}"
            )
        split = splits_by_child_step.get(step)
        if split is not None:
            trait, event = _copy_split_packet(
                split,
                state,
                trait,
                trait_checkpoints[split.parent_step],
                source_by_step[split.parent_step],
                regions[split.parent_step],
                regions[split.child_step],
                trait_specification,
            )
            events.append(event)
        trait_checkpoints[step] = trait
    artifact = HeritageArtifact(
        source_run_id=run.spec.run_id,
        source_artifact_sha256=source_sha256,
        trait_specification=trait_specification,
        identity_specification=identity_specification,
        lineage_observation=lineage,
        trait_states=tuple(
            trait_checkpoints[step] for step in lineage.checkpoint_steps
        ),
        identities=identities,
        inheritance_events=tuple(events),
    )
    _validate_trait_bounds(artifact, run)
    return artifact


def write_heritage_artifact(path: str | Path, artifact: HeritageArtifact) -> Path:
    """Atomically create a deterministic no-clobber heritage artifact."""

    destination = Path(path)
    if not destination.name.endswith(HERITAGE_SUFFIX):
        raise ValueError(f"heritage artifacts must use the {HERITAGE_SUFFIX} suffix")
    components = _component_payloads(artifact)
    component_hashes = {
        name: hashlib.sha256(payload).hexdigest()
        for name, payload in components.items()
    }
    payloads = {
        "manifest.json": _canonical_json(_manifest(artifact, component_hashes)),
        **components,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        with zipfile.ZipFile(temporary_path, "w") as archive:
            for name in sorted(payloads):
                _write_member(archive, name, payloads[name])
        with temporary_path.open("rb") as handle:
            os.fsync(handle.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite heritage artifact: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def read_heritage_artifact(
    path: str | Path, source_artifact_path: str | Path | None = None
) -> HeritageArtifact:
    """Read, rederive, and optionally verify source binding for one artifact."""

    source = Path(path)
    if not source.name.endswith(HERITAGE_SUFFIX):
        raise ValueError(f"heritage artifacts must use the {HERITAGE_SUFFIX} suffix")
    with zipfile.ZipFile(source, "r") as archive:
        names = archive.namelist()
        if (
            len(names) != len(_EXPECTED_MEMBERS)
            or frozenset(names) != _EXPECTED_MEMBERS
        ):
            raise ValueError("heritage artifact has unexpected or missing members")
        payloads = {name: archive.read(name) for name in _EXPECTED_MEMBERS}
    manifest = _load_object(payloads["manifest.json"], "heritage manifest")
    for name in _COMPONENT_MEMBERS:
        if hashlib.sha256(payloads[name]).hexdigest() != manifest.get(
            "components", {}
        ).get(name):
            raise ValueError(f"heritage {name} hash does not match the manifest")
    specification = TraitPacketSpec.from_dict(
        _load_object(payloads["trait_spec.json"], "trait specification")
    )
    identity_specification = IdentityTrackingSpec.from_dict(
        _load_object(payloads["identity_spec.json"], "identity specification")
    )
    lineage = LineageObservation.from_dict(
        _load_object(payloads["lineage_observation.json"], "lineage observation")
    )
    observations = _load_object(payloads["observations.json"], "heritage observations")
    if set(observations) != {
        "schema_version",
        "identities",
        "inheritance_events",
        "summary",
        "proof_boundary",
    }:
        raise ValueError("heritage observations have unexpected or missing keys")
    trait_fields = np.load(io.BytesIO(payloads["trait_fields.npy"]), allow_pickle=False)
    frames = manifest.get("frames", ())
    if (
        trait_fields.dtype != np.float32
        or trait_fields.ndim != 4
        or len(frames) != len(trait_fields)
    ):
        raise ValueError("heritage trait fields do not match their manifest")
    trait_states = tuple(
        TraitFieldState(
            step=int(frame["step"]),
            matter_state_sha256=str(frame["matter_state_sha256"]),
            cargo=trait_fields[index],
        )
        for index, frame in enumerate(frames)
    )
    artifact = HeritageArtifact(
        source_run_id=str(manifest.get("source_run_id", "")),
        source_artifact_sha256=str(manifest.get("source_artifact_sha256", "")),
        trait_specification=specification,
        identity_specification=identity_specification,
        lineage_observation=lineage,
        trait_states=trait_states,
        identities=tuple(
            ComponentIdentity.from_dict(item) for item in observations["identities"]
        ),
        inheritance_events=tuple(
            TraitInheritanceEvent.from_dict(item)
            for item in observations["inheritance_events"]
        ),
    )
    component_hashes = {
        name: hashlib.sha256(payloads[name]).hexdigest() for name in _COMPONENT_MEMBERS
    }
    if manifest != _manifest(artifact, component_hashes):
        raise ValueError("heritage manifest does not match derived evidence")
    if observations != artifact.observations:
        raise ValueError("heritage observations do not match derived evidence")
    if source_artifact_path is not None:
        run_path = Path(source_artifact_path)
        if artifact_sha256(run_path) != artifact.source_artifact_sha256:
            raise ValueError("heritage source artifact hash does not match")
        run = read_run_artifact(run_path)
        if run.spec.run_id != artifact.source_run_id:
            raise ValueError("heritage source run_id does not match")
        _validate_trait_bounds(artifact, run)
    return artifact


def _advance_trait(
    previous_trait: TraitFieldState,
    previous_matter: WorldState,
    transported_matter: WorldState,
    next_matter: WorldState,
    growth: np.ndarray,
    metabolic_cost: np.ndarray,
    velocity: np.ndarray,
    engine,
    specification: TraitPacketSpec,
) -> TraitFieldState:
    transported_cargo = engine.transport(previous_trait.cargo, velocity)
    cost_fraction = np.divide(
        metabolic_cost,
        transported_matter.fields,
        out=np.zeros_like(metabolic_cost),
        where=transported_matter.fields > 0,
    )
    previous_values = np.divide(
        previous_trait.cargo,
        previous_matter.fields,
        out=np.full_like(previous_trait.cargo, specification.initial_value),
        where=previous_matter.fields > 0,
    )
    cargo = transported_cargo * (np.float32(1.0) - cost_fraction)
    cargo += previous_values * growth
    result = TraitFieldState(
        step=next_matter.step,
        matter_state_sha256=next_matter.state_sha256,
        cargo=cargo,
    )
    _validate_one_trait_state(result, next_matter, specification)
    return result


def _copy_split_packet(
    split: SplitCandidateObservation,
    child_matter: WorldState,
    child_trait: TraitFieldState,
    parent_trait: TraitFieldState,
    parent_matter: WorldState,
    parent_regions: Mapping[str, SegmentedComponent],
    child_regions: Mapping[str, SegmentedComponent],
    specification: TraitPacketSpec,
) -> tuple[TraitFieldState, TraitInheritanceEvent]:
    parent_region = parent_regions[split.parent_component_id]
    children = tuple(child_regions[value] for value in split.child_component_ids)
    parent_value = _component_trait_value(
        parent_trait, parent_matter, parent_region.mask
    )
    before = tuple(
        _component_trait_value(child_trait, child_matter, child.mask)
        for child in children
    )
    deltas = tuple(
        _mutation_delta(specification, split.split_id, child.observation.component_id)
        for child in children
    )
    targets = tuple(
        min(
            specification.maximum_value,
            max(specification.minimum_value, parent_value + delta),
        )
        for delta in deltas
    )
    actual_deltas = tuple(target - parent_value for target in targets)
    cargo = np.array(child_trait.cargo, copy=True)
    for child, target in zip(children, targets, strict=True):
        cargo[:, child.mask] = child_matter.fields[:, child.mask] * np.float32(target)
    result = TraitFieldState(
        step=child_trait.step,
        matter_state_sha256=child_trait.matter_state_sha256,
        cargo=cargo,
    )
    after = tuple(
        _component_trait_value(result, child_matter, child.mask) for child in children
    )
    event = TraitInheritanceEvent(
        split_id=split.split_id,
        parent_component_id=split.parent_component_id,
        child_component_ids=split.child_component_ids,
        parent_value=parent_value,
        child_values_before=before,
        mutation_deltas=actual_deltas,
        child_values_after=after,
        copy_tolerance=specification.copy_tolerance,
        mutation_scale=specification.mutation_scale,
    )
    _validate_one_trait_state(result, child_matter, specification)
    return result, event


def _track_identities(
    states: tuple[WorldState, ...],
    regions: Mapping[int, Mapping[str, SegmentedComponent]],
    specification: IdentityTrackingSpec,
) -> tuple[ComponentIdentity, ...]:
    records: list[ComponentIdentity] = []
    previous_components: tuple[SegmentedComponent, ...] = ()
    previous_identities: tuple[PersistentComponentIdentity, ...] = ()
    for state in states:
        current_components = tuple(regions[state.step].values())
        if not current_components:
            previous_components = ()
            previous_identities = ()
            continue
        if not previous_components:
            current_identities = root_identities(current_components)
        else:
            current_identities = track_identity_transition(
                previous_components,
                current_components,
                previous_identities,
                specification,
            ).child_identities
        for identity in current_identities:
            transition = {
                "root": "origin",
                "new": "origin",
                "continuation": "continued",
                "split_child": "split_child",
                "merge_child": "unresolved_merge",
                "complex_child": "unresolved",
            }[identity.relation]
            records.append(
                ComponentIdentity(
                    component_id=identity.component_id,
                    step=identity.step,
                    lineage_id=identity.persistent_id,
                    transition=transition,
                    previous_lineage_ids=(
                        () if transition == "origin" else identity.parent_persistent_ids
                    ),
                )
            )
        previous_components = current_components
        previous_identities = current_identities
    return tuple(records)


def _component_trait_value(
    trait: TraitFieldState, matter: WorldState, mask: np.ndarray
) -> float:
    mass = float(matter.fields[:, mask].sum(dtype=np.float64))
    if mass <= 0:
        raise ValueError("component trait value requires positive matter")
    return float(trait.cargo[:, mask].sum(dtype=np.float64) / mass)


def _mutation_delta(
    specification: TraitPacketSpec, split_id: str, child_component_id: str
) -> float:
    payload = _canonical_json(
        {
            "specification_sha256": specification.sha256,
            "mutation_seed": specification.mutation_seed,
            "split_id": split_id,
            "child_component_id": child_component_id,
        }
    )
    unit = int.from_bytes(hashlib.sha256(payload).digest()[:8], "big") / (2**64 - 1)
    return (2.0 * unit - 1.0) * specification.mutation_scale


def _validate_trait_bounds(artifact: HeritageArtifact, run: RunArtifact) -> None:
    matter_by_step = {state.step: state for state in run.states}
    for trait in artifact.trait_states:
        matter = matter_by_step.get(trait.step)
        if matter is None or matter.state_sha256 != trait.matter_state_sha256:
            raise ValueError("heritage trait state does not match source matter")
        _validate_one_trait_state(trait, matter, artifact.trait_specification)


def _validate_one_trait_state(
    trait: TraitFieldState, matter: WorldState, specification: TraitPacketSpec
) -> None:
    if trait.step != matter.step or trait.cargo.shape != matter.fields.shape:
        raise ValueError("trait cargo must align with its matter state")
    tolerance = 2e-5
    lower = matter.fields * np.float32(specification.minimum_value)
    upper = matter.fields * np.float32(specification.maximum_value)
    if np.any(trait.cargo < lower - tolerance) or np.any(
        trait.cargo > upper + tolerance
    ):
        raise ValueError("trait cargo falls outside declared matter-bound values")


def _component_payloads(artifact: HeritageArtifact) -> dict[str, bytes]:
    fields_buffer = io.BytesIO()
    np.save(
        fields_buffer,
        np.stack([state.cargo for state in artifact.trait_states]).astype(
            np.float32, copy=False
        ),
        allow_pickle=False,
    )
    return {
        "trait_spec.json": artifact.trait_specification.document,
        "identity_spec.json": artifact.identity_specification.document,
        "lineage_observation.json": artifact.lineage_observation.document,
        "trait_fields.npy": fields_buffer.getvalue(),
        "observations.json": _canonical_json(artifact.observations),
    }


def _manifest(
    artifact: HeritageArtifact, components: Mapping[str, str]
) -> dict[str, Any]:
    observations = artifact.observations["summary"]
    return {
        "schema_version": HERITAGE_ARTIFACT_SCHEMA,
        "implementation": {
            "alien_garden_version": __version__,
            "heritage_source_sha256": _file_sha256(Path(__file__)),
            "lineage_source_sha256": _file_sha256(
                Path(__file__).with_name("lineage.py")
            ),
            "ecology_source_sha256": _file_sha256(
                Path(__file__).with_name("ecology.py")
            ),
            "reference_engine_source_sha256": _file_sha256(
                Path(__file__).with_name("flow_lenia") / "reference.py"
            ),
            "optimized_engine_source_sha256": _file_sha256(
                Path(__file__).with_name("flow_lenia") / "optimized.py"
            ),
            "identity_source_sha256": _file_sha256(
                Path(__file__).with_name("identity.py")
            ),
        },
        "source_run_id": artifact.source_run_id,
        "source_artifact_sha256": artifact.source_artifact_sha256,
        "trait_specification_sha256": artifact.trait_specification.sha256,
        "identity_specification_sha256": artifact.identity_specification.sha256,
        "lineage_observation_sha256": artifact.lineage_observation.sha256,
        "frames": [
            {
                "array_index": index,
                "step": state.step,
                "matter_state_sha256": state.matter_state_sha256,
                "trait_state_sha256": state.state_sha256,
                "total_cargo": state.total_cargo,
            }
            for index, state in enumerate(artifact.trait_states)
        ],
        "identity_count": observations["identity_count"],
        "component_split_candidate_count": observations[
            "component_split_candidate_count"
        ],
        "qualified_split_count": observations["qualified_split_count"],
        "mechanical_marker_copy_count": observations["mechanical_marker_copy_count"],
        "functional_heredity_supported": False,
        "proof_boundary": PROOF_BOUNDARY,
        "components": dict(sorted(components.items())),
    }


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _load_object(payload: bytes, label: str) -> dict[str, Any]:
    try:
        values = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be a JSON object")
    return values


def _require_keys(values: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(values) != expected:
        raise ValueError(f"{label} keys must be exactly {sorted(expected)}")


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and all(
        character in "0123456789abcdef" for character in value
    )


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_member(archive: zipfile.ZipFile, name: str, payload: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, payload)
