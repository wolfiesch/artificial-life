"""Auditable dominant-match identity tracking for heredity v0.2.

The v0.1 tracker conservatively keeps every edge that clears fixed thresholds.
That is useful for detecting possible ancestry, but it can label two clearly
separate continuations as a many-to-many tangle when each child also has a much
weaker cross-match.  This version records every candidate and rejects a weaker
parent only when the best shifted overlap wins by a declared minimum margin.
Close alternatives remain explicit merge or complex evidence.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .identity import (
    IdentityEdge,
    IdentityTransition,
    PersistentComponentIdentity,
    _composition_similarity,
    _edge_relation,
    _identity_hash,
)
from .lineage import SegmentedComponent

DOMINANT_IDENTITY_SPEC_SCHEMA = "alien-garden-identity-tracking-spec-v0.2"
DOMINANT_IDENTITY_AUDIT_SCHEMA = "alien-garden-identity-transition-audit-v0.2"


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class DominantIdentityTrackingSpec:
    """Declared thresholds plus the evidence margin for choosing one parent."""

    maximum_shift_cells: int = 8
    minimum_shifted_overlap: float = 0.5
    minimum_composition_similarity: float = 0.9
    minimum_edge_mass_ratio: float = 0.05
    maximum_edge_mass_ratio: float = 20.0
    minimum_dominant_overlap_margin: float = 0.2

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
        if (
            not math.isfinite(self.minimum_dominant_overlap_margin)
            or not 0 < self.minimum_dominant_overlap_margin <= 1
        ):
            raise ValueError("dominant overlap margin must be in (0, 1]")

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": DOMINANT_IDENTITY_SPEC_SCHEMA,
            "maximum_shift_cells": self.maximum_shift_cells,
            "minimum_shifted_overlap": self.minimum_shifted_overlap,
            "minimum_composition_similarity": self.minimum_composition_similarity,
            "minimum_edge_mass_ratio": self.minimum_edge_mass_ratio,
            "maximum_edge_mass_ratio": self.maximum_edge_mass_ratio,
            "minimum_dominant_overlap_margin": self.minimum_dominant_overlap_margin,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> DominantIdentityTrackingSpec:
        expected = {
            "schema_version",
            "maximum_shift_cells",
            "minimum_shifted_overlap",
            "minimum_composition_similarity",
            "minimum_edge_mass_ratio",
            "maximum_edge_mass_ratio",
            "minimum_dominant_overlap_margin",
        }
        if (
            set(values) != expected
            or values["schema_version"] != DOMINANT_IDENTITY_SPEC_SCHEMA
        ):
            raise ValueError("dominant identity specification is unsupported")
        return cls(
            maximum_shift_cells=int(values["maximum_shift_cells"]),
            minimum_shifted_overlap=float(values["minimum_shifted_overlap"]),
            minimum_composition_similarity=float(
                values["minimum_composition_similarity"]
            ),
            minimum_edge_mass_ratio=float(values["minimum_edge_mass_ratio"]),
            maximum_edge_mass_ratio=float(values["maximum_edge_mass_ratio"]),
            minimum_dominant_overlap_margin=float(
                values["minimum_dominant_overlap_margin"]
            ),
        )


@dataclass(frozen=True, slots=True)
class IdentityCandidateEdge:
    """One threshold-clearing edge before dominant-parent resolution."""

    parent_component_id: str
    child_component_id: str
    shift_y: int
    shift_x: int
    shifted_overlap: float
    composition_similarity: float
    child_parent_mass_ratio: float

    def __post_init__(self) -> None:
        if len(self.parent_component_id) != 64 or len(self.child_component_id) != 64:
            raise ValueError("candidate identity endpoints must be SHA-256 values")
        if not 0 <= self.shifted_overlap <= 1 or not (
            0 <= self.composition_similarity <= 1
        ):
            raise ValueError("candidate identity scores must be in [0, 1]")
        if (
            not math.isfinite(self.child_parent_mass_ratio)
            or self.child_parent_mass_ratio <= 0
        ):
            raise ValueError("candidate mass ratio must be finite and positive")

    def to_dict(self) -> dict[str, Any]:
        return {
            "parent_component_id": self.parent_component_id,
            "child_component_id": self.child_component_id,
            "shift_y": self.shift_y,
            "shift_x": self.shift_x,
            "shifted_overlap": self.shifted_overlap,
            "composition_similarity": self.composition_similarity,
            "child_parent_mass_ratio": self.child_parent_mass_ratio,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> IdentityCandidateEdge:
        expected = {
            "parent_component_id",
            "child_component_id",
            "shift_y",
            "shift_x",
            "shifted_overlap",
            "composition_similarity",
            "child_parent_mass_ratio",
        }
        if set(values) != expected:
            raise ValueError("identity candidate has unexpected or missing keys")
        return cls(
            parent_component_id=str(values["parent_component_id"]),
            child_component_id=str(values["child_component_id"]),
            shift_y=int(values["shift_y"]),
            shift_x=int(values["shift_x"]),
            shifted_overlap=float(values["shifted_overlap"]),
            composition_similarity=float(values["composition_similarity"]),
            child_parent_mass_ratio=float(values["child_parent_mass_ratio"]),
        )


@dataclass(frozen=True, slots=True)
class ParentResolutionDecision:
    """Why candidate parents for one child were kept or rejected."""

    child_component_id: str
    resolution: str
    candidate_parent_component_ids: tuple[str, ...]
    accepted_parent_component_ids: tuple[str, ...]
    rejected_parent_component_ids: tuple[str, ...]
    best_overlap: float
    runner_up_overlap: float | None
    observed_overlap_margin: float | None

    def __post_init__(self) -> None:
        for name in (
            "candidate_parent_component_ids",
            "accepted_parent_component_ids",
            "rejected_parent_component_ids",
        ):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        if len(self.child_component_id) != 64 or any(
            len(value) != 64
            for value in (
                self.candidate_parent_component_ids
                + self.accepted_parent_component_ids
                + self.rejected_parent_component_ids
            )
        ):
            raise ValueError("parent resolution identities must be SHA-256 values")
        if self.resolution not in {
            "single_parent",
            "dominant_parent",
            "ambiguous_parents",
        }:
            raise ValueError("parent resolution is unsupported")
        if not 0 <= self.best_overlap <= 1:
            raise ValueError("best overlap must be in [0, 1]")
        optional = (self.runner_up_overlap, self.observed_overlap_margin)
        if any(value is not None and not 0 <= value <= 1 for value in optional):
            raise ValueError("optional overlap values must be in [0, 1]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "child_component_id": self.child_component_id,
            "resolution": self.resolution,
            "candidate_parent_component_ids": list(self.candidate_parent_component_ids),
            "accepted_parent_component_ids": list(self.accepted_parent_component_ids),
            "rejected_parent_component_ids": list(self.rejected_parent_component_ids),
            "best_overlap": self.best_overlap,
            "runner_up_overlap": self.runner_up_overlap,
            "observed_overlap_margin": self.observed_overlap_margin,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ParentResolutionDecision:
        expected = {
            "child_component_id",
            "resolution",
            "candidate_parent_component_ids",
            "accepted_parent_component_ids",
            "rejected_parent_component_ids",
            "best_overlap",
            "runner_up_overlap",
            "observed_overlap_margin",
        }
        if set(values) != expected:
            raise ValueError("parent resolution has unexpected or missing keys")
        runner_up = values["runner_up_overlap"]
        margin = values["observed_overlap_margin"]
        return cls(
            child_component_id=str(values["child_component_id"]),
            resolution=str(values["resolution"]),
            candidate_parent_component_ids=tuple(
                str(item) for item in values["candidate_parent_component_ids"]
            ),
            accepted_parent_component_ids=tuple(
                str(item) for item in values["accepted_parent_component_ids"]
            ),
            rejected_parent_component_ids=tuple(
                str(item) for item in values["rejected_parent_component_ids"]
            ),
            best_overlap=float(values["best_overlap"]),
            runner_up_overlap=None if runner_up is None else float(runner_up),
            observed_overlap_margin=None if margin is None else float(margin),
        )


@dataclass(frozen=True, slots=True)
class AuditedIdentityTransition:
    """Accepted ancestry plus every candidate and rejection decision."""

    transition: IdentityTransition
    candidate_edges: tuple[IdentityCandidateEdge, ...]
    rejected_edges: tuple[IdentityCandidateEdge, ...]
    decisions: tuple[ParentResolutionDecision, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidate_edges", tuple(self.candidate_edges))
        object.__setattr__(self, "rejected_edges", tuple(self.rejected_edges))
        object.__setattr__(self, "decisions", tuple(self.decisions))
        candidate_keys = {
            (item.parent_component_id, item.child_component_id)
            for item in self.candidate_edges
        }
        rejected_keys = {
            (item.parent_component_id, item.child_component_id)
            for item in self.rejected_edges
        }
        accepted_keys = {
            (item.parent_component_id, item.child_component_id)
            for item in self.transition.edges
        }
        if (
            rejected_keys & accepted_keys
            or candidate_keys != rejected_keys | accepted_keys
            or len(candidate_keys) != len(self.candidate_edges)
        ):
            raise ValueError("identity audit candidates do not match its decisions")
        decisions_by_child = {item.child_component_id: item for item in self.decisions}
        candidate_children = {child for _, child in candidate_keys}
        if set(decisions_by_child) != candidate_children or len(
            decisions_by_child
        ) != len(self.decisions):
            raise ValueError("identity audit needs one decision per candidate child")
        for child_id, decision in decisions_by_child.items():
            if (
                set(decision.candidate_parent_component_ids)
                != {parent for parent, child in candidate_keys if child == child_id}
                or set(decision.accepted_parent_component_ids)
                != {parent for parent, child in accepted_keys if child == child_id}
                or set(decision.rejected_parent_component_ids)
                != {parent for parent, child in rejected_keys if child == child_id}
            ):
                raise ValueError("identity audit decision does not match its edges")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": DOMINANT_IDENTITY_AUDIT_SCHEMA,
            "transition": self.transition.to_dict(),
            "candidate_edges": [item.to_dict() for item in self.candidate_edges],
            "rejected_edges": [item.to_dict() for item in self.rejected_edges],
            "decisions": [item.to_dict() for item in self.decisions],
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> AuditedIdentityTransition:
        expected = {
            "schema_version",
            "transition",
            "candidate_edges",
            "rejected_edges",
            "decisions",
        }
        if (
            set(values) != expected
            or values["schema_version"] != DOMINANT_IDENTITY_AUDIT_SCHEMA
        ):
            raise ValueError("dominant identity audit is unsupported")
        return cls(
            transition=IdentityTransition.from_dict(values["transition"]),
            candidate_edges=tuple(
                IdentityCandidateEdge.from_dict(item)
                for item in values["candidate_edges"]
            ),
            rejected_edges=tuple(
                IdentityCandidateEdge.from_dict(item)
                for item in values["rejected_edges"]
            ),
            decisions=tuple(
                ParentResolutionDecision.from_dict(item) for item in values["decisions"]
            ),
        )


def load_dominant_identity_tracking_spec(
    path: str | Path,
) -> DominantIdentityTrackingSpec:
    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "dominant identity specification must contain UTF-8 JSON"
        ) from error
    if not isinstance(values, dict):
        raise ValueError("dominant identity specification must be a JSON object")
    return DominantIdentityTrackingSpec.from_dict(values)


def track_dominant_identity_transition(
    parents: tuple[SegmentedComponent, ...],
    children: tuple[SegmentedComponent, ...],
    parent_identities: tuple[PersistentComponentIdentity, ...],
    specification: DominantIdentityTrackingSpec,
) -> AuditedIdentityTransition:
    """Resolve clearly dominant parents while retaining close ambiguity."""

    if not parents or not children:
        raise ValueError("dominant identity transition requires components")
    parent_steps = {item.observation.step for item in parents}
    child_steps = {item.observation.step for item in children}
    if len(parent_steps) != 1 or len(child_steps) != 1:
        raise ValueError("identity components must each share one step")
    parent_step = parent_steps.pop()
    child_step = child_steps.pop()
    if child_step <= parent_step:
        raise ValueError("identity transition steps must be ordered")
    parent_identity_by_component = {
        item.component_id: item.persistent_id for item in parent_identities
    }
    if set(parent_identity_by_component) != {
        item.observation.component_id for item in parents
    }:
        raise ValueError("parent identities do not match parent components")

    candidates = _candidate_edges(parents, children, specification)
    accepted: list[IdentityCandidateEdge] = []
    rejected: list[IdentityCandidateEdge] = []
    decisions = []
    for child in sorted(children, key=lambda item: item.observation.component_id):
        child_candidates = sorted(
            (
                edge
                for edge in candidates
                if edge.child_component_id == child.observation.component_id
            ),
            key=lambda edge: (
                -edge.shifted_overlap,
                -edge.composition_similarity,
                abs(math.log(edge.child_parent_mass_ratio)),
                edge.parent_component_id,
            ),
        )
        if not child_candidates:
            continue
        runner_up = (
            child_candidates[1].shifted_overlap if len(child_candidates) > 1 else None
        )
        margin = (
            child_candidates[0].shifted_overlap - runner_up
            if runner_up is not None
            else None
        )
        if len(child_candidates) == 1:
            kept = child_candidates
            removed: list[IdentityCandidateEdge] = []
            resolution = "single_parent"
        elif margin is not None and (
            margin >= specification.minimum_dominant_overlap_margin
        ):
            kept = child_candidates[:1]
            removed = child_candidates[1:]
            resolution = "dominant_parent"
        else:
            kept = child_candidates
            removed = []
            resolution = "ambiguous_parents"
        accepted.extend(kept)
        rejected.extend(removed)
        decisions.append(
            ParentResolutionDecision(
                child_component_id=child.observation.component_id,
                resolution=resolution,
                candidate_parent_component_ids=tuple(
                    sorted(edge.parent_component_id for edge in child_candidates)
                ),
                accepted_parent_component_ids=tuple(
                    sorted(edge.parent_component_id for edge in kept)
                ),
                rejected_parent_component_ids=tuple(
                    sorted(edge.parent_component_id for edge in removed)
                ),
                best_overlap=child_candidates[0].shifted_overlap,
                runner_up_overlap=runner_up,
                observed_overlap_margin=margin,
            )
        )

    accepted = sorted(
        accepted, key=lambda edge: (edge.parent_component_id, edge.child_component_id)
    )
    parent_degree = {
        parent.observation.component_id: sum(
            edge.parent_component_id == parent.observation.component_id
            for edge in accepted
        )
        for parent in parents
    }
    child_degree = {
        child.observation.component_id: sum(
            edge.child_component_id == child.observation.component_id
            for edge in accepted
        )
        for child in children
    }
    edges = tuple(
        IdentityEdge(
            parent_component_id=edge.parent_component_id,
            child_component_id=edge.child_component_id,
            shift_y=edge.shift_y,
            shift_x=edge.shift_x,
            shifted_overlap=edge.shifted_overlap,
            composition_similarity=edge.composition_similarity,
            child_parent_mass_ratio=edge.child_parent_mass_ratio,
            relation=_edge_relation(
                parent_degree[edge.parent_component_id],
                child_degree[edge.child_component_id],
            ),
        )
        for edge in accepted
    )
    child_identities = _child_identities(
        children, edges, parent_identity_by_component, child_step
    )
    return AuditedIdentityTransition(
        transition=IdentityTransition(
            parent_step=parent_step,
            child_step=child_step,
            edges=edges,
            child_identities=child_identities,
        ),
        candidate_edges=candidates,
        rejected_edges=tuple(
            sorted(
                rejected,
                key=lambda edge: (
                    edge.parent_component_id,
                    edge.child_component_id,
                ),
            )
        ),
        decisions=tuple(decisions),
    )


def _candidate_edges(
    parents: tuple[SegmentedComponent, ...],
    children: tuple[SegmentedComponent, ...],
    specification: DominantIdentityTrackingSpec,
) -> tuple[IdentityCandidateEdge, ...]:
    result = []
    for parent in parents:
        matches = _best_periodic_shifts_for_children(
            parent.mask,
            tuple(child.mask for child in children),
            specification.maximum_shift_cells,
        )
        for child, (shift_y, shift_x, overlap) in zip(children, matches, strict=True):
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
                result.append(
                    IdentityCandidateEdge(
                        parent_component_id=parent.observation.component_id,
                        child_component_id=child.observation.component_id,
                        shift_y=shift_y,
                        shift_x=shift_x,
                        shifted_overlap=overlap,
                        composition_similarity=similarity,
                        child_parent_mass_ratio=mass_ratio,
                    )
                )
    return tuple(
        sorted(
            result,
            key=lambda edge: (edge.parent_component_id, edge.child_component_id),
        )
    )


def _best_periodic_shifts_for_children(
    parent: np.ndarray,
    children: tuple[np.ndarray, ...],
    maximum_shift: int,
) -> tuple[tuple[int, int, float], ...]:
    """Match one parent to many children while reusing each shifted mask."""

    parent_mask = np.asarray(parent, dtype=np.bool_)
    child_masks = tuple(np.asarray(child, dtype=np.bool_) for child in children)
    if parent_mask.ndim != 2 or any(
        child.shape != parent_mask.shape for child in child_masks
    ):
        raise ValueError("identity masks must be two-dimensional and equally shaped")
    parent_cells = int(parent_mask.sum())
    denominators = tuple(min(parent_cells, int(child.sum())) for child in child_masks)
    offsets = sorted(
        (
            (dy, dx)
            for dy in range(-maximum_shift, maximum_shift + 1)
            for dx in range(-maximum_shift, maximum_shift + 1)
        ),
        key=lambda item: (item[0] ** 2 + item[1] ** 2, item[0], item[1]),
    )
    best = [(0, 0, -1.0) for _ in child_masks]
    for shift_y, shift_x in offsets:
        shifted = np.roll(parent_mask, (shift_y, shift_x), axis=(0, 1))
        for index, (child_mask, denominator) in enumerate(
            zip(child_masks, denominators, strict=True)
        ):
            overlap = (
                0.0
                if denominator == 0
                else float(np.logical_and(shifted, child_mask).sum() / denominator)
            )
            if overlap > best[index][2]:
                best[index] = (shift_y, shift_x, overlap)
    return tuple(best)


def _child_identities(
    children: tuple[SegmentedComponent, ...],
    edges: tuple[IdentityEdge, ...],
    parent_identity_by_component: Mapping[str, str],
    child_step: int,
) -> tuple[PersistentComponentIdentity, ...]:
    result = []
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
        result.append(
            PersistentComponentIdentity(
                component_id=child.observation.component_id,
                persistent_id=persistent_id,
                step=child_step,
                relation=relation,
                parent_persistent_ids=parent_ids,
            )
        )
    return tuple(result)
