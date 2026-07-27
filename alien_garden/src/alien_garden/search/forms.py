"""Rotation-invariant morphology, so "a different creature" becomes measurable.

The motion search asks whether a pattern travels. This asks a different
question: given one fixed rule, do different initial conditions settle into
shapes a viewer would call different animals?

That question needs a descriptor with two properties the motion descriptor does
not have.

* **Rotation invariance.** Seed asymmetry is a searched parameter, so two probes
  that differ only in `asymmetry_angle` produce rotated copies of one creature.
  A descriptor that sees those as distinct would report diversity that nobody
  can see. Every feature below is built from rotation-invariant quantities:
  moment-tensor eigenvalue ratios, radial mass fractions, and scalar counts.
* **Torus safety.** A component that straddles the periodic seam has cells at
  both edges of the array. Offsets are therefore wrapped to the shortest
  signed distance from the component's periodic centre before any moment is
  taken, matching `lineage._periodic_center`.

The features are deliberately coarse. The bar is "a viewer would call these
different", not "these are different dynamical systems".
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.lineage import (
    LineageObservationSpec,
    SegmentedComponent,
    segment_components,
)

# A creature whose radius of gyration reaches a quarter of the grid is as large
# as anything the tank should stock, so that is the top of the size scale.
_SIZE_REFERENCE = 0.25
# Perimeter over the perimeter of an equal-area disc. 1.0 is a perfect disc and
# ragged or filamentous shapes run well above it. Measured across the reference
# and motion-searched rules the observed range is 0.86 to 5.73, so the scale
# tops out at 6.0; a lower ceiling clipped several distinct shapes to 1.000 and
# made them indistinguishable.
_COMPACTNESS_REFERENCE = 6.0
# Colonies past eight parts read as debris rather than as a creature.
_MAX_PARTS = 8

_MINIMUM_OCCUPIED = 0.002
_MAXIMUM_OCCUPIED = 0.30
_MINIMUM_PEAK = 1.0e-4
# Matches `tank/world.py`, which caps at the same quantile before quantizing a
# frame so one hot cell cannot crush the display.
_ROBUST_PEAK_QUANTILE = 0.999

# Calibrated against human judgement of rendered outcomes, not against
# synthetic shapes. Eight probes of the motion-searched rule the tank runs today
# were rendered to a contact sheet and read back: the reviewer reported "roughly
# 4-5 kinds", merged the two smallest tiles, and called the rest a continuum.
# Clustering that same run reproduces 5 groups across 0.11 to 0.12 and collapses
# to 3 at 0.13, so 0.11 sits on a plateau rather than a knife edge.
#
# An earlier calibration used synthetic binary masks and landed on 0.06. It was
# wrong, and usefully so: uniform-density masks differ in only two of the seven
# shape features, whereas real Flow-Lenia bodies differ in several at once. The
# synthetic disc-versus-ring pair measures 0.080 while real outcomes of one rule
# span 0.015 to 0.416, so the synthetic anchor understates real distance and
# over-splits when applied to real worlds.
#
# What is calibrated is the *count*. The metric and the reviewer agreed on five
# kinds and on merging the two smallest, and disagreed on the exact membership
# among the larger tiles: the reviewer grouped by overall bulk, the metric by
# connectedness and raggedness. Treat cluster membership as one defensible
# partition of a continuum, not as ground truth.
DEFAULT_THRESHOLD = 0.11

# `LineageObservationSpec` defaults to `threshold_fraction=0.2`, chosen for the
# heredity work where a strict cut makes a split claim defensible. It is the
# wrong cut for "how many bodies does a viewer see", and the difference is not
# subtle: on a searched rule's largest probe the default reports 7 components
# covering 6.4 percent of the world, while 0.1 reports 1 component covering
# 12.5 percent, and every threshold from 0.1 down to 0.01 agrees on 1. Rendering
# that outcome and reading it back independently also gave 1 body.
#
# The dim material the strict cut discards is visible, so it connects the body
# as far as this descriptor is concerned. Segmenting at 0.2 made `parts` report
# fragmentation that is not on screen, which inflated distances and the cluster
# count.
VISUAL_SPEC = LineageObservationSpec(threshold_fraction=0.10)

FEATURE_NAMES: tuple[str, ...] = (
    "size",
    "anisotropy",
    "core_fraction",
    "compactness",
    "channel_balance",
    "peakedness",
    "dominance",
    "parts",
)

# Distance is taken over shape alone. `size` is measured and reported but
# deliberately excluded, because Flow-Lenia conserves mass: feeding a bigger
# seed reliably yields a bigger body of the *same* creature. Including it let
# the unsearched reference rule score five "distinct forms" that were one
# silhouette at five scales, which is precisely the monotony this search exists
# to escape.
#
# `dominance` and `parts` both describe colony structure rather than the shape
# of one body, so they share the weight a single morphology feature carries.
DISTANCE_FEATURES: tuple[str, ...] = (
    "anisotropy",
    "core_fraction",
    "compactness",
    "channel_balance",
    "peakedness",
    "dominance",
    "parts",
)
DISTANCE_WEIGHTS: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.5)


@dataclass(frozen=True, slots=True)
class FormDescriptor:
    """Rotation-invariant shape of the dominant body in one world."""

    size: float
    anisotropy: float
    core_fraction: float
    compactness: float
    channel_balance: float
    peakedness: float
    dominance: float
    parts: float
    component_count: int
    occupied_fraction: float
    alive: bool

    @property
    def shape_vector(self) -> tuple[float, ...]:
        """Return the distance-bearing features in `DISTANCE_FEATURES` order."""

        return (
            self.anisotropy,
            self.core_fraction,
            self.compactness,
            self.channel_balance,
            self.peakedness,
            self.dominance,
            self.parts,
        )

    def to_dict(self) -> dict[str, float | int | bool]:
        """Return the JSON-compatible archive representation."""

        return {
            **{name: getattr(self, name) for name in FEATURE_NAMES},
            "component_count": self.component_count,
            "occupied_fraction": self.occupied_fraction,
            "alive": self.alive,
        }


def dead_form() -> FormDescriptor:
    """Return the descriptor used for a probe that did not survive."""

    return FormDescriptor(
        size=0.0,
        anisotropy=0.0,
        core_fraction=0.0,
        compactness=0.0,
        channel_balance=0.0,
        peakedness=0.0,
        dominance=0.0,
        parts=0.0,
        component_count=0,
        occupied_fraction=0.0,
        alive=False,
    )


def _robust(state: WorldState) -> tuple[WorldState, np.ndarray, float]:
    """Return the state with hot cells capped, plus its density and ceiling.

    `segment_components` thresholds at a fraction of the summed density's
    maximum, so a handful of very hot cells silently raises the bar for every
    body in the world. In a five-body coexistence run the global peak climbed
    from 1.53 to 9.91 while total mass held exactly constant, and the measured
    body count fell from five to zero even though the bodies were still there:
    at a fixed threshold of 0.02 the same run reports five components at every
    checkpoint, and a render of the final frame shows five separate bodies.

    Capping at a high quantile removes the artifact. `tank/world.py` already
    does exactly this before quantizing a frame, for the same reason and with
    the same quantile.
    """

    density = state.fields.astype(np.float64, copy=False).sum(axis=0)
    ceiling = float(np.quantile(density, _ROBUST_PEAK_QUANTILE))
    if ceiling <= 0.0:
        return state, density, 0.0
    scale = np.minimum(1.0, ceiling / np.maximum(density, _MINIMUM_PEAK))
    capped = WorldState(
        step=state.step,
        fields=np.ascontiguousarray(
            state.fields * scale[None, :, :].astype(np.float32)
        ),
    )
    return capped, capped.fields.astype(np.float64, copy=False).sum(axis=0), ceiling


def robust_state(state: WorldState) -> WorldState:
    """Return the state with hot cells capped, for callers that only segment.

    Exposed because the live tank's inhabitant tracker hits exactly the failure
    `_robust` documents: it segments the raw state, so a peak swinging between
    7.9 and 9.0 moved the relative cut under the bodies and produced a stream of
    spurious collapse and seed pairs while nothing on screen had changed.
    """

    capped, _, _ = _robust(state)
    return capped


def describe_form(
    state: WorldState,
    *,
    run_id: str,
    spec: LineageObservationSpec | None = None,
) -> FormDescriptor:
    """Measure the dominant body's rotation-invariant shape."""

    capped, density, ceiling = _robust(state)
    occupied = float(np.mean(density > 0.05 * ceiling)) if ceiling > 0.0 else 0.0
    if (
        ceiling <= _MINIMUM_PEAK
        or not _MINIMUM_OCCUPIED <= occupied <= _MAXIMUM_OCCUPIED
    ):
        return dead_form()

    components = segment_components(capped, run_id, spec or VISUAL_SPEC)
    if not components or len(components) > _MAX_PARTS:
        return dead_form()

    dominant = max(components, key=lambda item: item.observation.mass)
    return _describe_component(dominant, density, len(components), occupied)


def describe_components(
    state: WorldState,
    *,
    run_id: str,
    spec: LineageObservationSpec | None = None,
) -> tuple[FormDescriptor, ...]:
    """Describe every body separately, for a world holding several at once.

    `describe_form` answers "what shape is this world's creature?", which is the
    right question for a probe seeded with one body. A stocked tank holds
    several, and the question becomes "how many different shapes are in the
    frame at the same time?"

    Each body is described as if it were alone, with `component_count` set to
    one. That makes the `parts` feature constant across the returned
    descriptors, so it contributes nothing to distances between them and the
    resulting cluster count is a conservative lower bound against the same
    threshold. Under-counting is the safe direction for a coexistence claim.
    """

    capped, density, ceiling = _robust(state)
    if ceiling <= _MINIMUM_PEAK:
        return ()
    occupied = float(np.mean(density > 0.05 * ceiling))
    components = segment_components(capped, run_id, spec or VISUAL_SPEC)
    return tuple(
        _describe_component(component, density, 1, occupied)
        for component in components
    )


def _describe_component(
    component: SegmentedComponent,
    density: np.ndarray,
    component_count: int,
    occupied: float,
) -> FormDescriptor:
    height, width = density.shape
    mask = component.mask
    rows, columns = np.nonzero(mask)
    weights = density[mask]
    total = float(weights.sum())
    if total <= 0.0 or rows.size == 0:
        return dead_form()

    offset_y, offset_x = _wrapped_offsets(
        rows,
        columns,
        component.observation.center_y * height,
        component.observation.center_x * width,
        height,
        width,
    )

    moment_yy = float(np.dot(weights, offset_y * offset_y) / total)
    moment_xx = float(np.dot(weights, offset_x * offset_x) / total)
    moment_yx = float(np.dot(weights, offset_y * offset_x) / total)
    gyration = math.sqrt(max(moment_yy + moment_xx, 0.0))

    # Eigenvalues of the symmetric 2x2 second-moment tensor. Their ratio is the
    # rotation-invariant part; the eigenvectors, which carry the orientation,
    # are deliberately discarded.
    trace = moment_yy + moment_xx
    gap = math.sqrt(max(0.25 * trace * trace - (moment_yy * moment_xx - moment_yx**2), 0.0))
    larger = 0.5 * trace + gap
    smaller = 0.5 * trace - gap
    anisotropy = (larger - smaller) / larger if larger > 0.0 else 0.0

    radius = np.hypot(offset_y, offset_x)
    core = float(weights[radius <= 0.5 * gyration].sum() / total) if gyration > 0.0 else 1.0

    area = int(mask.sum())
    perimeter = _periodic_perimeter(mask)
    disc_perimeter = 2.0 * math.sqrt(math.pi * area) if area > 0 else 0.0
    compactness = perimeter / disc_perimeter if disc_perimeter > 0.0 else 0.0

    mean_density = total / area if area > 0 else 0.0
    component_peak = float(weights.max(initial=0.0))
    peakedness = (
        1.0 - mean_density / component_peak if component_peak > 0.0 else 0.0
    )

    return FormDescriptor(
        size=_unit(gyration / (_SIZE_REFERENCE * height)),
        anisotropy=_unit(anisotropy),
        core_fraction=_unit(core),
        compactness=_unit(compactness / _COMPACTNESS_REFERENCE),
        channel_balance=_unit(component.observation.channel_fractions[0]),
        peakedness=_unit(peakedness),
        dominance=_unit(component.observation.mass_fraction),
        parts=_unit(min(component_count, _MAX_PARTS) / _MAX_PARTS),
        component_count=component_count,
        occupied_fraction=occupied,
        alive=True,
    )


def _wrapped_offsets(
    rows: np.ndarray,
    columns: np.ndarray,
    center_row: float,
    center_column: float,
    height: int,
    width: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return shortest signed offsets from a centre across the periodic seam."""

    offset_y = rows.astype(np.float64) - center_row
    offset_x = columns.astype(np.float64) - center_column
    offset_y -= height * np.round(offset_y / height)
    offset_x -= width * np.round(offset_x / width)
    return offset_y, offset_x


def _periodic_perimeter(mask: np.ndarray) -> int:
    """Count mask cells with at least one background four-neighbour."""

    exposed = np.zeros_like(mask, dtype=np.bool_)
    for axis, shift in ((0, 1), (0, -1), (1, 1), (1, -1)):
        exposed |= mask & ~np.roll(mask, shift, axis=axis)
    return int(exposed.sum())


def _unit(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return float(min(max(value, 0.0), 1.0))


def form_distance(left: FormDescriptor, right: FormDescriptor) -> float:
    """Return the weighted RMS shape distance, in [0, 1]."""

    weights = np.asarray(DISTANCE_WEIGHTS, dtype=np.float64)
    difference = np.asarray(left.shape_vector, dtype=np.float64) - np.asarray(
        right.shape_vector, dtype=np.float64
    )
    return float(
        math.sqrt(float(np.dot(weights, difference * difference) / weights.sum()))
    )


def cluster_forms(
    descriptors: list[FormDescriptor], threshold: float
) -> list[list[int]]:
    """Group descriptors by single-linkage at `threshold`.

    Single linkage rather than a centroid rule: two shapes joined by a chain of
    near-identical intermediates are one continuum of the same creature, not two
    creatures that happen to sit far apart.
    """

    if threshold <= 0.0:
        raise ValueError("threshold must be positive")
    parent = list(range(len(descriptors)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for left in range(len(descriptors)):
        for right in range(left + 1, len(descriptors)):
            if form_distance(descriptors[left], descriptors[right]) < threshold:
                a, b = find(left), find(right)
                if a != b:
                    parent[b] = a

    groups: dict[int, list[int]] = {}
    for index in range(len(descriptors)):
        groups.setdefault(find(index), []).append(index)
    return [members for _, members in sorted(groups.items())]


def separation(
    descriptors: list[FormDescriptor], groups: list[list[int]]
) -> float:
    """Return the mean distance from each cluster to its nearest neighbour."""

    if len(groups) < 2:
        return 0.0
    nearest = []
    for index, members in enumerate(groups):
        best = min(
            form_distance(descriptors[left], descriptors[right])
            for other, others in enumerate(groups)
            if other != index
            for left in members
            for right in others
        )
        nearest.append(best)
    return float(sum(nearest) / len(nearest))


def mean_pairwise(descriptors: list[FormDescriptor]) -> float:
    """Return the mean pairwise distance, the smooth part of the objective."""

    if len(descriptors) < 2:
        return 0.0
    distances = [
        form_distance(descriptors[left], descriptors[right])
        for left in range(len(descriptors))
        for right in range(left + 1, len(descriptors))
    ]
    return float(sum(distances) / len(distances))


__all__ = [
    "DEFAULT_THRESHOLD",
    "DISTANCE_FEATURES",
    "DISTANCE_WEIGHTS",
    "FEATURE_NAMES",
    "VISUAL_SPEC",
    "FormDescriptor",
    "cluster_forms",
    "dead_form",
    "describe_components",
    "describe_form",
    "form_distance",
    "mean_pairwise",
    "separation",
]
