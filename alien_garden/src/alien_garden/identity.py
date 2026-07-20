"""Deterministic persistent identity over segmented periodic matter patterns."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np

from .lineage import SegmentedComponent

IDENTITY_TRACKING_SPEC_SCHEMA = "alien-garden-identity-tracking-spec-v0.1"


@dataclass(frozen=True, slots=True)
class IdentityTrackingSpec:
    """Frozen thresholds for matching components between two checkpoints."""

    maximum_shift_cells: int = 8
    minimum_shifted_overlap: float = 0.5
    minimum_composition_similarity: float = 0.9
    minimum_edge_mass_ratio: float = 0.05
    maximum_edge_mass_ratio: float = 20.0

    def __post_init__(self) -> None:
        if not 0 <= self.maximum_shift_cells <= 64:
            raise ValueError("maximum shift must be in [0, 64]")
        for value in (
            self.minimum_shifted_overlap,
            self.minimum_composition_similarity,
        ):
            if not math.isfinite(value) or not 0 < value <= 1:
                raise ValueError("identity thresholds must be in (0, 1]")
        if (
            not math.isfinite(self.minimum_edge_mass_ratio)
            or not math.isfinite(self.maximum_edge_mass_ratio)
            or self.minimum_edge_mass_ratio <= 0
            or self.minimum_edge_mass_ratio > self.maximum_edge_mass_ratio
        ):
            raise ValueError("identity mass-ratio bounds must be finite and ordered")

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": IDENTITY_TRACKING_SPEC_SCHEMA,
            "maximum_shift_cells": self.maximum_shift_cells,
            "minimum_shifted_overlap": self.minimum_shifted_overlap,
            "minimum_composition_similarity": self.minimum_composition_similarity,
            "minimum_edge_mass_ratio": self.minimum_edge_mass_ratio,
            "maximum_edge_mass_ratio": self.maximum_edge_mass_ratio,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> IdentityTrackingSpec:
        expected = {
            "schema_version",
            "maximum_shift_cells",
            "minimum_shifted_overlap",
            "minimum_composition_similarity",
            "minimum_edge_mass_ratio",
            "maximum_edge_mass_ratio",
        }
        if set(values) != expected:
            raise ValueError("identity specification has unexpected or missing keys")
        if values["schema_version"] != IDENTITY_TRACKING_SPEC_SCHEMA:
            raise ValueError("unsupported identity tracking specification")
        return cls(
            maximum_shift_cells=int(values["maximum_shift_cells"]),
            minimum_shifted_overlap=float(values["minimum_shifted_overlap"]),
            minimum_composition_similarity=float(
                values["minimum_composition_similarity"]
            ),
            minimum_edge_mass_ratio=float(values["minimum_edge_mass_ratio"]),
            maximum_edge_mass_ratio=float(values["maximum_edge_mass_ratio"]),
        )


@dataclass(frozen=True, slots=True)
class IdentityEdge:
    """One evidence-bearing possible continuation between two components."""

    parent_component_id: str
    child_component_id: str
    shift_y: int
    shift_x: int
    shifted_overlap: float
    composition_similarity: float
    child_parent_mass_ratio: float
    relation: str

    def __post_init__(self) -> None:
        if len(self.parent_component_id) != 64 or len(self.child_component_id) != 64:
            raise ValueError("identity edge endpoints must be SHA-256 values")
        if self.relation not in {"continuation", "split", "merge", "complex"}:
            raise ValueError("identity edge relation is unsupported")
        if (
            not 0 <= self.shifted_overlap <= 1
            or not 0 <= self.composition_similarity <= 1
        ):
            raise ValueError("identity edge scores must be in [0, 1]")
        if (
            not math.isfinite(self.child_parent_mass_ratio)
            or self.child_parent_mass_ratio <= 0
        ):
            raise ValueError("identity edge mass ratio must be finite and positive")

    def to_dict(self) -> dict[str, Any]:
        return {
            "parent_component_id": self.parent_component_id,
            "child_component_id": self.child_component_id,
            "shift_y": self.shift_y,
            "shift_x": self.shift_x,
            "shifted_overlap": self.shifted_overlap,
            "composition_similarity": self.composition_similarity,
            "child_parent_mass_ratio": self.child_parent_mass_ratio,
            "relation": self.relation,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> IdentityEdge:
        expected = {
            "parent_component_id",
            "child_component_id",
            "shift_y",
            "shift_x",
            "shifted_overlap",
            "composition_similarity",
            "child_parent_mass_ratio",
            "relation",
        }
        if set(values) != expected:
            raise ValueError("identity edge has unexpected or missing keys")
        return cls(
            parent_component_id=str(values["parent_component_id"]),
            child_component_id=str(values["child_component_id"]),
            shift_y=int(values["shift_y"]),
            shift_x=int(values["shift_x"]),
            shifted_overlap=float(values["shifted_overlap"]),
            composition_similarity=float(values["composition_similarity"]),
            child_parent_mass_ratio=float(values["child_parent_mass_ratio"]),
            relation=str(values["relation"]),
        )


@dataclass(frozen=True, slots=True)
class PersistentComponentIdentity:
    """One component's persistent identity and direct ancestry."""

    component_id: str
    persistent_id: str
    step: int
    relation: str
    parent_persistent_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "parent_persistent_ids", tuple(self.parent_persistent_ids)
        )
        if len(self.component_id) != 64 or len(self.persistent_id) != 64:
            raise ValueError("persistent identity values must be SHA-256 values")
        if self.step < 0 or self.relation not in {
            "root",
            "continuation",
            "split_child",
            "merge_child",
            "complex_child",
            "new",
        }:
            raise ValueError("persistent identity relation is unsupported")
        if any(len(value) != 64 for value in self.parent_persistent_ids):
            raise ValueError("parent persistent identities must be SHA-256 values")

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "persistent_id": self.persistent_id,
            "step": self.step,
            "relation": self.relation,
            "parent_persistent_ids": list(self.parent_persistent_ids),
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> PersistentComponentIdentity:
        expected = {
            "component_id",
            "persistent_id",
            "step",
            "relation",
            "parent_persistent_ids",
        }
        if set(values) != expected:
            raise ValueError("persistent identity has unexpected or missing keys")
        return cls(
            component_id=str(values["component_id"]),
            persistent_id=str(values["persistent_id"]),
            step=int(values["step"]),
            relation=str(values["relation"]),
            parent_persistent_ids=tuple(
                str(value) for value in values["parent_persistent_ids"]
            ),
        )


@dataclass(frozen=True, slots=True)
class IdentityTransition:
    """All deterministic identity evidence between two checkpoints."""

    parent_step: int
    child_step: int
    edges: tuple[IdentityEdge, ...]
    child_identities: tuple[PersistentComponentIdentity, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "edges", tuple(self.edges))
        object.__setattr__(self, "child_identities", tuple(self.child_identities))
        if self.parent_step < 0 or self.child_step <= self.parent_step:
            raise ValueError("identity transition steps must be ordered")

    def to_dict(self) -> dict[str, Any]:
        return {
            "parent_step": self.parent_step,
            "child_step": self.child_step,
            "edges": [item.to_dict() for item in self.edges],
            "child_identities": [item.to_dict() for item in self.child_identities],
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> IdentityTransition:
        if set(values) != {
            "parent_step",
            "child_step",
            "edges",
            "child_identities",
        }:
            raise ValueError("identity transition has unexpected or missing keys")
        return cls(
            parent_step=int(values["parent_step"]),
            child_step=int(values["child_step"]),
            edges=tuple(IdentityEdge.from_dict(item) for item in values["edges"]),
            child_identities=tuple(
                PersistentComponentIdentity.from_dict(item)
                for item in values["child_identities"]
            ),
        )


def load_identity_tracking_spec(path: str | Path) -> IdentityTrackingSpec:
    """Load one strict identity-matching declaration."""

    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("identity specification must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError("identity specification must be a JSON object")
    return IdentityTrackingSpec.from_dict(values)


def track_identity_transition(
    parents: tuple[SegmentedComponent, ...],
    children: tuple[SegmentedComponent, ...],
    parent_identities: tuple[PersistentComponentIdentity, ...],
    specification: IdentityTrackingSpec,
) -> IdentityTransition:
    """Match one checkpoint pair and assign deterministic child identities."""

    if not parents or not children:
        raise ValueError("identity transition requires parent and child components")
    parent_steps = {item.observation.step for item in parents}
    child_steps = {item.observation.step for item in children}
    if len(parent_steps) != 1 or len(child_steps) != 1:
        raise ValueError("each identity side must contain one checkpoint")
    parent_step = next(iter(parent_steps))
    child_step = next(iter(child_steps))
    if child_step <= parent_step:
        raise ValueError("identity checkpoints must be ordered")
    if len(parent_identities) != len(parents) or {
        item.component_id for item in parent_identities
    } != {item.observation.component_id for item in parents}:
        raise ValueError("parent identities must cover every parent component")
    if len({item.mask.shape for item in (*parents, *children)}) != 1:
        raise ValueError("identity components must share one world shape")

    raw_edges: list[
        tuple[SegmentedComponent, SegmentedComponent, int, int, float, float, float]
    ] = []
    for parent in parents:
        for child in children:
            shift_y, shift_x, overlap = _best_periodic_shift(
                parent.mask, child.mask, specification.maximum_shift_cells
            )
            similarity = _composition_similarity(
                parent.observation.channel_fractions,
                child.observation.channel_fractions,
            )
            mass_ratio = child.observation.mass / parent.observation.mass
            if (
                overlap >= specification.minimum_shifted_overlap
                and similarity >= specification.minimum_composition_similarity
                and specification.minimum_edge_mass_ratio
                <= mass_ratio
                <= specification.maximum_edge_mass_ratio
            ):
                raw_edges.append(
                    (parent, child, shift_y, shift_x, overlap, similarity, mass_ratio)
                )

    parent_degree = {
        parent.observation.component_id: sum(
            edge[0].observation.component_id == parent.observation.component_id
            for edge in raw_edges
        )
        for parent in parents
    }
    child_degree = {
        child.observation.component_id: sum(
            edge[1].observation.component_id == child.observation.component_id
            for edge in raw_edges
        )
        for child in children
    }
    edges = tuple(
        IdentityEdge(
            parent_component_id=parent.observation.component_id,
            child_component_id=child.observation.component_id,
            shift_y=shift_y,
            shift_x=shift_x,
            shifted_overlap=overlap,
            composition_similarity=similarity,
            child_parent_mass_ratio=mass_ratio,
            relation=_edge_relation(
                parent_degree[parent.observation.component_id],
                child_degree[child.observation.component_id],
            ),
        )
        for parent, child, shift_y, shift_x, overlap, similarity, mass_ratio in sorted(
            raw_edges,
            key=lambda edge: (
                edge[0].observation.component_id,
                edge[1].observation.component_id,
            ),
        )
    )
    parent_identity_by_component = {
        item.component_id: item.persistent_id for item in parent_identities
    }
    child_identities = []
    for child in sorted(children, key=lambda item: item.observation.component_id):
        child_edges = [
            edge
            for edge in edges
            if edge.child_component_id == child.observation.component_id
        ]
        parent_ids = tuple(
            sorted(
                parent_identity_by_component[edge.parent_component_id]
                for edge in child_edges
            )
        )
        if not child_edges:
            relation = "new"
            persistent_id = _identity_hash("new", child.observation.component_id)
        elif len(child_edges) == 1 and child_edges[0].relation == "continuation":
            relation = "continuation"
            persistent_id = parent_ids[0]
        elif len(child_edges) == 1 and child_edges[0].relation == "split":
            relation = "split_child"
            persistent_id = _identity_hash(
                "split", parent_ids[0], child.observation.component_id
            )
        elif all(edge.relation == "merge" for edge in child_edges):
            relation = "merge_child"
            persistent_id = _identity_hash(
                "merge", *parent_ids, child.observation.component_id
            )
        else:
            relation = "complex_child"
            persistent_id = _identity_hash(
                "complex", *parent_ids, child.observation.component_id
            )
        child_identities.append(
            PersistentComponentIdentity(
                component_id=child.observation.component_id,
                persistent_id=persistent_id,
                step=child_step,
                relation=relation,
                parent_persistent_ids=parent_ids,
            )
        )
    return IdentityTransition(
        parent_step=parent_step,
        child_step=child_step,
        edges=edges,
        child_identities=tuple(child_identities),
    )


def root_identities(
    components: Iterable[SegmentedComponent],
) -> tuple[PersistentComponentIdentity, ...]:
    """Assign deterministic root identities to the first checkpoint."""

    result = []
    for component in sorted(components, key=lambda item: item.observation.component_id):
        result.append(
            PersistentComponentIdentity(
                component_id=component.observation.component_id,
                persistent_id=_identity_hash(
                    "root", component.observation.component_id
                ),
                step=component.observation.step,
                relation="root",
                parent_persistent_ids=(),
            )
        )
    return tuple(result)


def _best_periodic_shift(
    parent: np.ndarray, child: np.ndarray, maximum_shift: int
) -> tuple[int, int, float]:
    parent_mask = np.asarray(parent, dtype=np.bool_)
    child_mask = np.asarray(child, dtype=np.bool_)
    if parent_mask.shape != child_mask.shape or parent_mask.ndim != 2:
        raise ValueError("identity masks must be two-dimensional and equally shaped")
    denominator = min(int(parent_mask.sum()), int(child_mask.sum()))
    if denominator == 0:
        return 0, 0, 0.0
    offsets = sorted(
        (
            (dy, dx)
            for dy in range(-maximum_shift, maximum_shift + 1)
            for dx in range(-maximum_shift, maximum_shift + 1)
        ),
        key=lambda item: (item[0] ** 2 + item[1] ** 2, item[0], item[1]),
    )
    best = (0, 0, -1.0)
    for shift_y, shift_x in offsets:
        shifted = np.roll(parent_mask, (shift_y, shift_x), axis=(0, 1))
        overlap = float(np.logical_and(shifted, child_mask).sum() / denominator)
        if overlap > best[2]:
            best = (shift_y, shift_x, overlap)
    return best


def _composition_similarity(
    parent: tuple[float, ...], child: tuple[float, ...]
) -> float:
    if len(parent) != len(child):
        return 0.0
    return max(
        0.0,
        min(
            1.0,
            1.0
            - 0.5
            * sum(abs(left - right) for left, right in zip(parent, child, strict=True)),
        ),
    )


def _edge_relation(parent_degree: int, child_degree: int) -> str:
    if parent_degree == child_degree == 1:
        return "continuation"
    if parent_degree > 1 and child_degree == 1:
        return "split"
    if parent_degree == 1 and child_degree > 1:
        return "merge"
    return "complex"


def _identity_hash(*parts: str) -> str:
    return hashlib.sha256(
        (json.dumps(parts, separators=(",", ":"), ensure_ascii=True) + "\n").encode(
            "utf-8"
        )
    ).hexdigest()


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")
