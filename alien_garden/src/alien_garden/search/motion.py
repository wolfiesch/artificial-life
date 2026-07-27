"""Motion measurement that can actually see a moving creature.

The existing descriptor records `center_displacement` as the distance between
the first and last checkpoint only (`exploration.py:960`). That is net
displacement. A creature that orbits, or that laps the periodic world, scores
zero. Re-scoring the retained archive with the path measure below found maximum
travel of 0.3 cells over 512 steps, which confirmed the stillness was real
rather than a blind metric, but the metric still needs replacing before a search
can select for motion.

Travel here is the unwrapped centroid path over dense samples. Sampling has to
be frequent enough that the centroid moves less than half the world between
samples, otherwise the shortest-path step aliases.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.lineage import LineageObservationSpec, segment_components


def periodic_centroid(density: np.ndarray) -> tuple[float, float]:
    """Return the circular-mean centroid in normalized torus coordinates."""

    total = float(density.sum())
    if total <= 0.0:
        return 0.0, 0.0
    weights = density / total
    rows = weights.sum(axis=1)
    columns = weights.sum(axis=0)
    row_phase = np.exp(2j * np.pi * np.arange(density.shape[0]) / density.shape[0])
    column_phase = np.exp(2j * np.pi * np.arange(density.shape[1]) / density.shape[1])
    return (
        float(np.angle(np.sum(rows * row_phase)) / (2.0 * np.pi) % 1.0),
        float(np.angle(np.sum(columns * column_phase)) / (2.0 * np.pi) % 1.0),
    )


def torus_distance(start: tuple[float, float], end: tuple[float, float]) -> float:
    """Return shortest-path distance between two normalized torus positions."""

    offsets = [
        min(abs(a - b), 1.0 - abs(a - b)) for a, b in zip(start, end, strict=True)
    ]
    return math.hypot(*offsets)


@dataclass(frozen=True, slots=True)
class MotionDescriptor:
    """Bounded travel, shape, and survival measurements for one candidate."""

    path_cells: float
    net_cells: float
    straightness: float
    occupied_fraction: float
    density_contrast: float
    mass_ratio: float
    component_count: int
    coherent: bool
    alive: bool

    @property
    def vector(self) -> tuple[float, ...]:
        return (
            self.path_cells,
            self.net_cells,
            self.straightness,
            self.occupied_fraction,
            self.density_contrast,
            float(self.component_count),
        )


def describe_motion(
    states: tuple[WorldState, ...],
    *,
    run_id: str,
    spec: LineageObservationSpec | None = None,
    minimum_occupied: float = 0.002,
    maximum_occupied: float = 0.30,
) -> MotionDescriptor:
    """Measure travel and survival across a sampled trajectory.

    `states` must be sampled densely enough that the centroid moves less than
    half the world between consecutive entries.
    """

    if len(states) < 2:
        raise ValueError("motion needs at least two sampled states")

    height = states[0].fields.shape[1]
    densities = [
        state.fields.astype(np.float64, copy=False).sum(axis=0) for state in states
    ]
    track = [periodic_centroid(density) for density in densities]
    path = sum(
        torus_distance(a, b) for a, b in zip(track[:-1], track[1:], strict=True)
    )
    net = torus_distance(track[0], track[-1])

    final = densities[-1]
    peak = float(final.max(initial=0.0))
    occupied = float(np.mean(final > 0.05 * peak)) if peak > 0.0 else 0.0
    mean_density = float(final.mean())
    coefficient = float(final.std()) / mean_density if mean_density > 0.0 else 0.0

    initial_mass = float(densities[0].sum())
    final_mass = float(final.sum())
    mass_ratio = final_mass / initial_mass if initial_mass > 0.0 else 0.0

    alive = (
        peak > 1e-4
        and minimum_occupied <= occupied <= maximum_occupied
        and math.isfinite(mass_ratio)
    )

    components = (
        segment_components(states[-1], run_id, spec or LineageObservationSpec())
        if alive
        else ()
    )

    return MotionDescriptor(
        path_cells=path * height,
        net_cells=net * height,
        straightness=net / path if path > 1e-9 else 0.0,
        occupied_fraction=occupied,
        density_contrast=coefficient / (1.0 + coefficient),
        mass_ratio=mass_ratio,
        component_count=len(components),
        coherent=1 <= len(components) <= 6,
        alive=alive,
    )


def motion_score(descriptor: MotionDescriptor, *, target_cells: float = 12.0) -> float:
    """Score travel, gated on survival rather than multiplied by stability.

    The old objective multiplied every term by `pattern_stability`
    (`exploration.py:1053`), so anything that reorganized while moving scored
    near zero. Survival is a gate here: fail it and the score is zero, pass it
    and only motion and legibility are rewarded.
    """

    if not descriptor.alive or not descriptor.coherent:
        return 0.0
    travel = min(1.0, descriptor.path_cells / target_cells)
    directed = 0.35 + 0.65 * descriptor.straightness
    legible = descriptor.density_contrast
    return travel * directed * (0.55 + 0.45 * legible)


__all__ = [
    "MotionDescriptor",
    "describe_motion",
    "motion_score",
    "periodic_centroid",
    "torus_distance",
]
