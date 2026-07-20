"""Conservative split and heredity observations from validated run artifacts.

The detector operates only on saved scientific checkpoints.  A change from one
qualified connected component to several qualified components is recorded as a
candidate split.  It is not automatically called reproduction, and phenotypic
resemblance under one globally shared rule set is never promoted to heredity.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .contracts import WorldState
from .run_artifact import read_run_artifact
from .trajectory import artifact_sha256

LINEAGE_SPEC_SCHEMA = "alien-garden-lineage-observation-spec-v0.1"
LINEAGE_OBSERVATION_SCHEMA = "alien-garden-lineage-observation-v0.1"
LINEAGE_SUFFIX = ".aglineage.json"
PROOF_BOUNDARY = (
    "checkpoint-level component split evidence only; not organism identity, "
    "reproduction, heredity, adaptation, evolution, or open-endedness evidence"
)


@dataclass(frozen=True, slots=True)
class LineageObservationSpec:
    """Declared thresholds for checkpoint component and split observations."""

    threshold_fraction: float = 0.2
    minimum_component_cells: int = 8
    minimum_component_mass_fraction: float = 0.02
    minimum_child_mass_fraction: float = 0.1
    minimum_collective_mass_ratio: float = 0.5
    maximum_collective_mass_ratio: float = 1.5
    maximum_children: int = 8
    phenotype_similarity_threshold: float = 0.9
    connectivity: str = "periodic_moore"

    def __post_init__(self) -> None:
        unit_values = (
            self.threshold_fraction,
            self.minimum_component_mass_fraction,
            self.minimum_child_mass_fraction,
            self.phenotype_similarity_threshold,
        )
        if any(not math.isfinite(value) or not 0 < value <= 1 for value in unit_values):
            raise ValueError("lineage fractions and similarity must be in (0, 1]")
        if self.minimum_component_cells < 1:
            raise ValueError("minimum component cells must be positive")
        if not 2 <= self.maximum_children <= 64:
            raise ValueError("maximum children must be in [2, 64]")
        ratios = (
            self.minimum_collective_mass_ratio,
            self.maximum_collective_mass_ratio,
        )
        if any(not math.isfinite(value) or value <= 0 for value in ratios):
            raise ValueError("collective mass ratios must be finite and positive")
        if self.minimum_collective_mass_ratio > self.maximum_collective_mass_ratio:
            raise ValueError("minimum collective mass ratio cannot exceed maximum")
        if self.connectivity != "periodic_moore":
            raise ValueError(
                "only periodic Moore-neighborhood connectivity is supported"
            )

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": LINEAGE_SPEC_SCHEMA,
            "threshold_fraction": self.threshold_fraction,
            "minimum_component_cells": self.minimum_component_cells,
            "minimum_component_mass_fraction": self.minimum_component_mass_fraction,
            "minimum_child_mass_fraction": self.minimum_child_mass_fraction,
            "minimum_collective_mass_ratio": self.minimum_collective_mass_ratio,
            "maximum_collective_mass_ratio": self.maximum_collective_mass_ratio,
            "maximum_children": self.maximum_children,
            "phenotype_similarity_threshold": self.phenotype_similarity_threshold,
            "connectivity": self.connectivity,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> LineageObservationSpec:
        expected = {
            "schema_version",
            "threshold_fraction",
            "minimum_component_cells",
            "minimum_component_mass_fraction",
            "minimum_child_mass_fraction",
            "minimum_collective_mass_ratio",
            "maximum_collective_mass_ratio",
            "maximum_children",
            "phenotype_similarity_threshold",
            "connectivity",
        }
        _require_keys(values, expected, "lineage observation specification")
        if values["schema_version"] != LINEAGE_SPEC_SCHEMA:
            raise ValueError("unsupported lineage observation specification")
        return cls(
            threshold_fraction=float(values["threshold_fraction"]),
            minimum_component_cells=int(values["minimum_component_cells"]),
            minimum_component_mass_fraction=float(
                values["minimum_component_mass_fraction"]
            ),
            minimum_child_mass_fraction=float(values["minimum_child_mass_fraction"]),
            minimum_collective_mass_ratio=float(
                values["minimum_collective_mass_ratio"]
            ),
            maximum_collective_mass_ratio=float(
                values["maximum_collective_mass_ratio"]
            ),
            maximum_children=int(values["maximum_children"]),
            phenotype_similarity_threshold=float(
                values["phenotype_similarity_threshold"]
            ),
            connectivity=str(values["connectivity"]),
        )


@dataclass(frozen=True, slots=True)
class ComponentObservation:
    """One thresholded connected component at a saved checkpoint."""

    component_id: str
    step: int
    rank: int
    area_cells: int
    mass: float
    mass_fraction: float
    center_x: float
    center_y: float
    channel_fractions: tuple[float, ...]
    mask_sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "channel_fractions", tuple(self.channel_fractions))
        if len(self.component_id) != 64 or len(self.mask_sha256) != 64:
            raise ValueError("component identifiers must be SHA-256 values")
        if self.step < 0 or self.rank < 0 or self.area_cells < 1:
            raise ValueError("component step, rank, and area must be non-negative")
        if not math.isfinite(self.mass) or self.mass <= 0:
            raise ValueError("component mass must be finite and positive")
        if not 0 < self.mass_fraction <= 1:
            raise ValueError("component mass fraction must be in (0, 1]")
        if not 0 <= self.center_x < 1 or not 0 <= self.center_y < 1:
            raise ValueError("component centers must be normalized to [0, 1)")
        if not self.channel_fractions or any(
            not math.isfinite(value) or not 0 <= value <= 1
            for value in self.channel_fractions
        ):
            raise ValueError("component channel fractions must be normalized")
        if not math.isclose(
            sum(self.channel_fractions), 1.0, rel_tol=0.0, abs_tol=1e-6
        ):
            raise ValueError("component channel fractions must sum to one")

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "step": self.step,
            "rank": self.rank,
            "area_cells": self.area_cells,
            "mass": self.mass,
            "mass_fraction": self.mass_fraction,
            "center_x": self.center_x,
            "center_y": self.center_y,
            "channel_fractions": list(self.channel_fractions),
            "mask_sha256": self.mask_sha256,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ComponentObservation:
        expected = {
            "component_id",
            "step",
            "rank",
            "area_cells",
            "mass",
            "mass_fraction",
            "center_x",
            "center_y",
            "channel_fractions",
            "mask_sha256",
        }
        _require_keys(values, expected, "component observation")
        return cls(
            component_id=str(values["component_id"]),
            step=int(values["step"]),
            rank=int(values["rank"]),
            area_cells=int(values["area_cells"]),
            mass=float(values["mass"]),
            mass_fraction=float(values["mass_fraction"]),
            center_x=float(values["center_x"]),
            center_y=float(values["center_y"]),
            channel_fractions=tuple(
                float(value) for value in values["channel_fractions"]
            ),
            mask_sha256=str(values["mask_sha256"]),
        )


@dataclass(frozen=True, slots=True)
class SegmentedComponent:
    """One component observation plus its in-memory checkpoint mask."""

    observation: ComponentObservation
    mask: np.ndarray

    def __post_init__(self) -> None:
        mask = np.ascontiguousarray(self.mask, dtype=np.bool_)
        if mask.ndim != 2 or int(mask.sum()) != self.observation.area_cells:
            raise ValueError("component mask must match its observed area")
        if hashlib.sha256(mask.tobytes(order="C")).hexdigest() != (
            self.observation.mask_sha256
        ):
            raise ValueError("component mask hash does not match its observation")
        mask.setflags(write=False)
        object.__setattr__(self, "mask", mask)


@dataclass(frozen=True, slots=True)
class SplitCandidateObservation:
    """A conservative one-component to many-components checkpoint transition."""

    split_id: str
    parent_step: int
    child_step: int
    parent_component_id: str
    child_component_ids: tuple[str, ...]
    collective_mass_ratio: float
    minimum_child_mass_fraction: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "child_component_ids", tuple(self.child_component_ids))
        if len(self.split_id) != 64 or len(self.parent_component_id) != 64:
            raise ValueError("split and parent identifiers must be SHA-256 values")
        if len(self.child_component_ids) < 2 or any(
            len(identifier) != 64 for identifier in self.child_component_ids
        ):
            raise ValueError(
                "a split candidate requires at least two child identifiers"
            )
        if self.parent_step < 0 or self.child_step <= self.parent_step:
            raise ValueError("split checkpoint steps must be ordered")
        if (
            not math.isfinite(self.collective_mass_ratio)
            or self.collective_mass_ratio <= 0
        ):
            raise ValueError("collective mass ratio must be finite and positive")
        if not 0 < self.minimum_child_mass_fraction <= 1:
            raise ValueError("minimum child mass fraction must be in (0, 1]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "split_id": self.split_id,
            "parent_step": self.parent_step,
            "child_step": self.child_step,
            "parent_component_id": self.parent_component_id,
            "child_component_ids": list(self.child_component_ids),
            "collective_mass_ratio": self.collective_mass_ratio,
            "minimum_child_mass_fraction": self.minimum_child_mass_fraction,
            "candidate_reproduction_event": True,
            "supports_reproduction": False,
            "reason": (
                "a component split is observable, but organism identity and "
                "independent offspring persistence are not established"
            ),
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> SplitCandidateObservation:
        expected = {
            "split_id",
            "parent_step",
            "child_step",
            "parent_component_id",
            "child_component_ids",
            "collective_mass_ratio",
            "minimum_child_mass_fraction",
            "candidate_reproduction_event",
            "supports_reproduction",
            "reason",
        }
        _require_keys(values, expected, "split candidate observation")
        if values["candidate_reproduction_event"] is not True:
            raise ValueError("split observation must identify a candidate event")
        if values["supports_reproduction"] is not False:
            raise ValueError("v0.1 split observations cannot support reproduction")
        return cls(
            split_id=str(values["split_id"]),
            parent_step=int(values["parent_step"]),
            child_step=int(values["child_step"]),
            parent_component_id=str(values["parent_component_id"]),
            child_component_ids=tuple(
                str(value) for value in values["child_component_ids"]
            ),
            collective_mass_ratio=float(values["collective_mass_ratio"]),
            minimum_child_mass_fraction=float(values["minimum_child_mass_fraction"]),
        )


@dataclass(frozen=True, slots=True)
class HeredityAssessment:
    """Phenotypic resemblance measurement with an explicit heredity rejection."""

    split_id: str
    child_similarity: tuple[float, ...]
    phenotype_similarity_threshold: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "child_similarity", tuple(self.child_similarity))
        if len(self.split_id) != 64 or len(self.child_similarity) < 2:
            raise ValueError("heredity assessment requires one split and two children")
        if any(
            not math.isfinite(value) or not 0 <= value <= 1
            for value in self.child_similarity
        ):
            raise ValueError("phenotype similarity values must be in [0, 1]")
        if not 0 < self.phenotype_similarity_threshold <= 1:
            raise ValueError("phenotype similarity threshold must be in (0, 1]")

    @property
    def minimum_similarity(self) -> float:
        return min(self.child_similarity)

    @property
    def mean_similarity(self) -> float:
        return sum(self.child_similarity) / len(self.child_similarity)

    @property
    def phenotypic_resemblance_observed(self) -> bool:
        return self.minimum_similarity >= self.phenotype_similarity_threshold

    def to_dict(self) -> dict[str, Any]:
        return {
            "split_id": self.split_id,
            "child_similarity": list(self.child_similarity),
            "minimum_similarity": self.minimum_similarity,
            "mean_similarity": self.mean_similarity,
            "phenotype_similarity_threshold": self.phenotype_similarity_threshold,
            "phenotypic_resemblance_observed": self.phenotypic_resemblance_observed,
            "localized_inherited_parameters_observed": False,
            "supports_heredity": False,
            "reason": (
                "all matter uses one globally shared rule set; channel-composition "
                "resemblance is not evidence of localized inherited information"
            ),
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> HeredityAssessment:
        expected = {
            "split_id",
            "child_similarity",
            "minimum_similarity",
            "mean_similarity",
            "phenotype_similarity_threshold",
            "phenotypic_resemblance_observed",
            "localized_inherited_parameters_observed",
            "supports_heredity",
            "reason",
        }
        _require_keys(values, expected, "heredity assessment")
        if values["localized_inherited_parameters_observed"] is not False:
            raise ValueError("v0.1 lineage cannot observe localized inheritance")
        if values["supports_heredity"] is not False:
            raise ValueError("v0.1 lineage cannot support heredity")
        result = cls(
            split_id=str(values["split_id"]),
            child_similarity=tuple(
                float(value) for value in values["child_similarity"]
            ),
            phenotype_similarity_threshold=float(
                values["phenotype_similarity_threshold"]
            ),
        )
        expected_derived = {
            "minimum_similarity": result.minimum_similarity,
            "mean_similarity": result.mean_similarity,
            "phenotypic_resemblance_observed": result.phenotypic_resemblance_observed,
        }
        if any(values[name] != expected for name, expected in expected_derived.items()):
            raise ValueError("heredity assessment derived values do not match")
        return result


@dataclass(frozen=True, slots=True)
class LineageObservation:
    """One source-bound, versioned lineage observation document."""

    run_id: str
    source_artifact_sha256: str
    specification: LineageObservationSpec
    checkpoint_steps: tuple[int, ...]
    components: tuple[ComponentObservation, ...]
    split_candidates: tuple[SplitCandidateObservation, ...]
    heredity_assessments: tuple[HeredityAssessment, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "checkpoint_steps", tuple(self.checkpoint_steps))
        object.__setattr__(self, "components", tuple(self.components))
        object.__setattr__(self, "split_candidates", tuple(self.split_candidates))
        object.__setattr__(
            self, "heredity_assessments", tuple(self.heredity_assessments)
        )
        if len(self.run_id) != 64 or len(self.source_artifact_sha256) != 64:
            raise ValueError("lineage source identities must be SHA-256 values")
        if not self.checkpoint_steps or self.checkpoint_steps != tuple(
            sorted(set(self.checkpoint_steps))
        ):
            raise ValueError("lineage checkpoint steps must be unique and ordered")
        if any(
            component.step not in self.checkpoint_steps for component in self.components
        ):
            raise ValueError("component step is not a declared checkpoint")
        component_ids = {component.component_id for component in self.components}
        split_ids = {split.split_id for split in self.split_candidates}
        if len(component_ids) != len(self.components) or len(split_ids) != len(
            self.split_candidates
        ):
            raise ValueError("lineage component and split identifiers must be unique")
        for split in self.split_candidates:
            if split.parent_component_id not in component_ids or not set(
                split.child_component_ids
            ).issubset(component_ids):
                raise ValueError("split references unknown components")
        if {item.split_id for item in self.heredity_assessments} != split_ids:
            raise ValueError("every split must have exactly one heredity assessment")

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        grouped = [
            {
                "step": step,
                "components": [
                    item.to_dict() for item in self.components if item.step == step
                ],
            }
            for step in self.checkpoint_steps
        ]
        return {
            "schema_version": LINEAGE_OBSERVATION_SCHEMA,
            "run_id": self.run_id,
            "source_artifact_sha256": self.source_artifact_sha256,
            "specification": self.specification.to_dict(),
            "specification_sha256": self.specification.sha256,
            "checkpoints": grouped,
            "split_candidates": [item.to_dict() for item in self.split_candidates],
            "heredity_assessments": [
                item.to_dict() for item in self.heredity_assessments
            ],
            "summary": {
                "checkpoint_count": len(self.checkpoint_steps),
                "component_count": len(self.components),
                "split_candidate_count": len(self.split_candidates),
                "phenotypic_resemblance_count": sum(
                    item.phenotypic_resemblance_observed
                    for item in self.heredity_assessments
                ),
                "reproduction_supported_count": 0,
                "heredity_supported_count": 0,
            },
            "proof_boundary": PROOF_BOUNDARY,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> LineageObservation:
        expected = {
            "schema_version",
            "run_id",
            "source_artifact_sha256",
            "specification",
            "specification_sha256",
            "checkpoints",
            "split_candidates",
            "heredity_assessments",
            "summary",
            "proof_boundary",
        }
        _require_keys(values, expected, "lineage observation")
        if values["schema_version"] != LINEAGE_OBSERVATION_SCHEMA:
            raise ValueError("unsupported lineage observation schema_version")
        if values["proof_boundary"] != PROOF_BOUNDARY:
            raise ValueError("lineage observation proof boundary is unsupported")
        specification = LineageObservationSpec.from_dict(values["specification"])
        if values["specification_sha256"] != specification.sha256:
            raise ValueError("lineage specification hash does not match")
        checkpoints = values["checkpoints"]
        if not isinstance(checkpoints, list) or any(
            set(item) != {"step", "components"} for item in checkpoints
        ):
            raise ValueError("lineage checkpoints are malformed")
        result = cls(
            run_id=str(values["run_id"]),
            source_artifact_sha256=str(values["source_artifact_sha256"]),
            specification=specification,
            checkpoint_steps=tuple(int(item["step"]) for item in checkpoints),
            components=tuple(
                ComponentObservation.from_dict(component)
                for checkpoint in checkpoints
                for component in checkpoint["components"]
            ),
            split_candidates=tuple(
                SplitCandidateObservation.from_dict(item)
                for item in values["split_candidates"]
            ),
            heredity_assessments=tuple(
                HeredityAssessment.from_dict(item)
                for item in values["heredity_assessments"]
            ),
        )
        if dict(values) != result.to_dict():
            raise ValueError("lineage observation does not match its derived records")
        return result


def load_lineage_spec(path: str | Path) -> LineageObservationSpec:
    """Load one strict, versioned lineage observation declaration."""

    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("lineage specification must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError("lineage specification must be a JSON object")
    return LineageObservationSpec.from_dict(values)


def observe_run_lineage(
    artifact_path: str | Path,
    specification: LineageObservationSpec,
) -> LineageObservation:
    """Measure components and candidate splits in one validated run artifact."""

    source = Path(artifact_path)
    run = read_run_artifact(source)
    return observe_lineage_states(
        run.states,
        run_id=run.spec.run_id,
        source_artifact_sha256=artifact_sha256(source),
        specification=specification,
    )


def observe_lineage_states(
    states: tuple[WorldState, ...],
    *,
    run_id: str,
    source_artifact_sha256: str,
    specification: LineageObservationSpec,
) -> LineageObservation:
    """Pure checkpoint-level observation used by the artifact path and tests."""

    if len(states) < 2:
        raise ValueError("lineage observation requires at least two checkpoints")
    steps = tuple(state.step for state in states)
    if steps != tuple(sorted(set(steps))):
        raise ValueError("lineage checkpoints must be unique and ordered")
    if len({state.fields.shape for state in states}) != 1:
        raise ValueError("lineage checkpoints must share one world shape")
    by_step = {
        state.step: _observe_components(state, run_id, specification)
        for state in states
    }
    splits: list[SplitCandidateObservation] = []
    assessments: list[HeredityAssessment] = []
    for previous, current in zip(states[:-1], states[1:], strict=True):
        parents = by_step[previous.step]
        children = by_step[current.step]
        if (
            len(parents) != 1
            or not 2 <= len(children) <= specification.maximum_children
        ):
            continue
        parent = parents[0]
        child_fractions = tuple(child.mass / parent.mass for child in children)
        collective_ratio = sum(child.mass for child in children) / parent.mass
        if min(child_fractions) < specification.minimum_child_mass_fraction:
            continue
        if not (
            specification.minimum_collective_mass_ratio
            <= collective_ratio
            <= specification.maximum_collective_mass_ratio
        ):
            continue
        split_payload = {
            "run_id": run_id,
            "parent_step": parent.step,
            "child_step": current.step,
            "parent_component_id": parent.component_id,
            "child_component_ids": [child.component_id for child in children],
        }
        split = SplitCandidateObservation(
            split_id=hashlib.sha256(_canonical_json(split_payload)).hexdigest(),
            parent_step=parent.step,
            child_step=current.step,
            parent_component_id=parent.component_id,
            child_component_ids=tuple(child.component_id for child in children),
            collective_mass_ratio=collective_ratio,
            minimum_child_mass_fraction=min(child_fractions),
        )
        similarities = tuple(
            _composition_similarity(parent.channel_fractions, child.channel_fractions)
            for child in children
        )
        splits.append(split)
        assessments.append(
            HeredityAssessment(
                split_id=split.split_id,
                child_similarity=similarities,
                phenotype_similarity_threshold=(
                    specification.phenotype_similarity_threshold
                ),
            )
        )
    components = tuple(component for step in steps for component in by_step[step])
    return LineageObservation(
        run_id=run_id,
        source_artifact_sha256=source_artifact_sha256,
        specification=specification,
        checkpoint_steps=steps,
        components=components,
        split_candidates=tuple(splits),
        heredity_assessments=tuple(assessments),
    )


def write_lineage_observation(
    path: str | Path, observation: LineageObservation
) -> Path:
    """Atomically create a source-bound observation without replacing evidence."""

    destination = Path(path)
    if not destination.name.endswith(LINEAGE_SUFFIX):
        raise ValueError(f"lineage observations must use the {LINEAGE_SUFFIX} suffix")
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
            temporary.write(observation.document)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite lineage observation: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def read_lineage_observation(path: str | Path) -> LineageObservation:
    """Read and revalidate one lineage observation document."""

    source = Path(path)
    if not source.name.endswith(LINEAGE_SUFFIX):
        raise ValueError(f"lineage observations must use the {LINEAGE_SUFFIX} suffix")
    try:
        values = json.loads(source.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("lineage observation must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError("lineage observation must be a JSON object")
    return LineageObservation.from_dict(values)


def _observe_components(
    state: WorldState,
    run_id: str,
    specification: LineageObservationSpec,
) -> tuple[ComponentObservation, ...]:
    return tuple(
        item.observation for item in segment_components(state, run_id, specification)
    )


def segment_components(
    state: WorldState,
    run_id: str,
    specification: LineageObservationSpec,
) -> tuple[SegmentedComponent, ...]:
    """Return qualified periodic components and immutable masks for one checkpoint."""

    if len(run_id) != 64:
        raise ValueError("component segmentation requires a SHA-256 run_id")
    density = state.fields.sum(axis=0, dtype=np.float64)
    total_mass = float(density.sum(dtype=np.float64))
    peak = float(density.max(initial=0.0))
    if total_mass <= 0 or peak <= 0:
        return ()
    active = density >= peak * specification.threshold_fraction
    raw: list[tuple[float, str, np.ndarray]] = []
    for cells in _periodic_components(active):
        if len(cells) < specification.minimum_component_cells:
            continue
        mask = np.zeros(active.shape, dtype=np.bool_)
        mask[cells[:, 0], cells[:, 1]] = True
        mass = float(density[mask].sum(dtype=np.float64))
        if mass / total_mass < specification.minimum_component_mass_fraction:
            continue
        mask_sha256 = hashlib.sha256(mask.tobytes(order="C")).hexdigest()
        raw.append((mass, mask_sha256, mask))
    raw.sort(key=lambda item: (-item[0], item[1]))
    observations = []
    for rank, (mass, mask_sha256, mask) in enumerate(raw):
        channel_mass = state.fields[:, mask].sum(axis=1, dtype=np.float64)
        fractions = tuple(float(value / mass) for value in channel_mass)
        center_y, center_x = _periodic_center(mask, density)
        identity = hashlib.sha256(
            f"{run_id}:{state.step}:{mask_sha256}".encode("ascii")
        ).hexdigest()
        observation = ComponentObservation(
            component_id=identity,
            step=state.step,
            rank=rank,
            area_cells=int(mask.sum()),
            mass=mass,
            mass_fraction=mass / total_mass,
            center_x=center_x,
            center_y=center_y,
            channel_fractions=fractions,
            mask_sha256=mask_sha256,
        )
        observations.append(SegmentedComponent(observation=observation, mask=mask))
    return tuple(observations)


def _periodic_components(mask: np.ndarray) -> tuple[np.ndarray, ...]:
    height, width = mask.shape
    visited = np.zeros_like(mask, dtype=np.bool_)
    offsets = tuple(
        (dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)
    )
    components: list[np.ndarray] = []
    for y, x in np.argwhere(mask):
        if visited[y, x]:
            continue
        visited[y, x] = True
        pending = [(int(y), int(x))]
        cells: list[tuple[int, int]] = []
        while pending:
            current_y, current_x = pending.pop()
            cells.append((current_y, current_x))
            for delta_y, delta_x in offsets:
                neighbor_y = (current_y + delta_y) % height
                neighbor_x = (current_x + delta_x) % width
                if mask[neighbor_y, neighbor_x] and not visited[neighbor_y, neighbor_x]:
                    visited[neighbor_y, neighbor_x] = True
                    pending.append((neighbor_y, neighbor_x))
        components.append(np.asarray(cells, dtype=np.int64))
    return tuple(components)


def _periodic_center(mask: np.ndarray, density: np.ndarray) -> tuple[float, float]:
    y, x = np.nonzero(mask)
    weights = density[mask]
    return (
        _circular_coordinate(y, weights, mask.shape[0]),
        _circular_coordinate(x, weights, mask.shape[1]),
    )


def _circular_coordinate(indices: np.ndarray, weights: np.ndarray, size: int) -> float:
    angles = 2.0 * np.pi * (indices.astype(np.float64) + 0.5) / size
    vector = np.sum(weights * np.exp(1j * angles))
    if abs(vector) <= 1e-12:
        return float(np.average(indices + 0.5, weights=weights) / size) % 1.0
    return float((np.angle(vector) % (2.0 * np.pi)) / (2.0 * np.pi)) % 1.0


def _composition_similarity(
    parent: tuple[float, ...], child: tuple[float, ...]
) -> float:
    if len(parent) != len(child):
        raise ValueError("parent and child channel compositions must have equal length")
    distance = 0.5 * sum(
        abs(left - right) for left, right in zip(parent, child, strict=True)
    )
    return min(1.0, max(0.0, 1.0 - distance))


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _require_keys(values: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(values) != expected:
        raise ValueError(f"{label} keys must be exactly {sorted(expected)}")
