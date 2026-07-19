"""Canonical trajectory and metric-result contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Literal, Mapping

import numpy as np

from .hashing import array_sha256

PropertyStatus = Literal["present", "absent", "unknown", "not_applicable"]
MetricStatus = Literal["ok", "unsupported", "error"]
ScoreDirection = Literal["higher", "lower"]


@dataclass(frozen=True, slots=True)
class Trajectory:
    """One immutable simulation trajectory and its derived review frames."""

    run_id: str
    fixture_id: str
    condition_id: str
    seed: int
    states: np.ndarray
    frames: np.ndarray | None
    sample_steps: tuple[int, ...]
    labels: Mapping[str, PropertyStatus]
    metadata: Mapping[str, Any]
    events: np.ndarray | None = None
    lineage: np.ndarray | None = None

    def __post_init__(self) -> None:
        states = np.ascontiguousarray(self.states)
        if states.ndim < 2:
            raise ValueError("states must have time plus at least one state dimension")
        states.setflags(write=False)
        object.__setattr__(self, "states", states)

        if self.frames is not None:
            frames = np.ascontiguousarray(self.frames)
            if frames.ndim != 4 or frames.shape[-1] != 3:
                raise ValueError("frames must have shape [time, height, width, 3]")
            if len(self.sample_steps) != frames.shape[0]:
                raise ValueError("sample_steps length must equal the number of frames")
            if frames.dtype != np.uint8:
                raise ValueError("frames must use uint8 RGB values")
            frames.setflags(write=False)
            object.__setattr__(self, "frames", frames)

        if any(step < 0 or step >= states.shape[0] for step in self.sample_steps):
            raise ValueError("sample step is outside the state trajectory")

        object.__setattr__(self, "labels", MappingProxyType(dict(self.labels)))
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))

        if self.events is not None:
            events = np.ascontiguousarray(self.events)
            events.setflags(write=False)
            object.__setattr__(self, "events", events)

        if self.lineage is not None:
            lineage = np.ascontiguousarray(self.lineage)
            lineage.setflags(write=False)
            object.__setattr__(self, "lineage", lineage)

    @property
    def state_sha256(self) -> str:
        return array_sha256(self.states)

    @property
    def frame_sha256(self) -> str | None:
        return None if self.frames is None else array_sha256(self.frames)

    @property
    def event_sha256(self) -> str | None:
        return None if self.events is None else array_sha256(self.events)

    @property
    def lineage_sha256(self) -> str | None:
        return None if self.lineage is None else array_sha256(self.lineage)

    @property
    def available_fields(self) -> frozenset[str]:
        fields = {"states"}
        if self.frames is not None:
            fields.add("frames")
        if self.events is not None:
            fields.add("events")
        if self.lineage is not None:
            fields.add("lineage")
        return frozenset(fields)


@dataclass(frozen=True, slots=True)
class MetricResult:
    """One adapter's result for one trajectory."""

    metric_id: str
    metric_version: str
    run_id: str
    status: MetricStatus
    score: float | None
    score_direction: ScoreDirection
    components: Mapping[str, float] = field(default_factory=dict)
    reason: str | None = None
    runtime_seconds: float = 0.0
    input_hashes: Mapping[str, str] = field(default_factory=dict)
    implementation: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status == "ok" and self.score is None:
            raise ValueError("an ok metric result must include a score")
        if self.status != "ok" and self.reason is None:
            raise ValueError("unsupported and error results must include a reason")
        object.__setattr__(self, "components", MappingProxyType(dict(self.components)))
        object.__setattr__(
            self, "input_hashes", MappingProxyType(dict(self.input_hashes))
        )
        object.__setattr__(
            self, "implementation", MappingProxyType(dict(self.implementation))
        )
