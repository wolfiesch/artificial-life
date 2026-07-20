"""Exact-set Python subset of the lineage-aware MODES toolbox."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from math import isfinite, log2
from typing import Final

import numpy as np

from amst.schema import Trajectory

from .base import MetricAdapter, UnsupportedMetricInput

MODES_REFERENCE_COMMIT: Final = "5171c8713e2fcba9dd58b5b77abefe7529050f1d"
MODES_REFERENCE_URL: Final = (
    "https://github.com/emilydolson/Empirical/tree/OEE_metrics_paper_submission"
)
MODES_PAPER_DOI: Final = "10.1162/artl_a_00280"
DEFAULT_FILTER_LENGTH: Final = 8
DEFAULT_RESOLUTION: Final = 1

Component = Hashable
ComplexityFunction = Callable[[Component], float]


@dataclass(frozen=True, slots=True)
class ModesCoreProfile:
    """Per-time MODES values after exact genealogy persistence filtering."""

    observation_times: tuple[int, ...]
    persistent_component_counts: tuple[tuple[tuple[Component, int], ...], ...]
    change: tuple[float, ...]
    novelty: tuple[float, ...]
    ecology: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class LineageIntegritySummary:
    """Small audit record proving a genealogy can be followed generation by generation."""

    generation_count: int
    birth_count: int
    organism_count: int


def _as_component(value: object) -> Component:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, list):
        value = tuple(_as_component(item) for item in value)
    try:
        hash(value)
    except TypeError as error:
        raise ValueError("genome components must be hashable") from error
    assert isinstance(value, Hashable)
    return value


def _required_lineage_fields(lineage: np.ndarray) -> None:
    required = {
        "time",
        "parent_id",
        "child_id",
        "parent_genome",
        "child_genome",
    }
    names = set(lineage.dtype.names or ())
    missing = required - names
    if missing:
        raise ValueError(
            "lineage records are missing fields: " + ", ".join(sorted(missing))
        )


def _validate_and_index_lineage(
    trajectory: Trajectory,
) -> tuple[dict[int, np.ndarray], np.ndarray | dict[int, int], dict[int, Component]]:
    assert trajectory.lineage is not None
    lineage = trajectory.lineage
    _required_lineage_fields(lineage)
    if len(lineage) == 0:
        raise UnsupportedMetricInput("lineage contains no reproduction records")

    times = lineage["time"].astype(np.int64, copy=False)
    unique_times = np.unique(times)
    max_time = int(unique_times[-1])
    if unique_times[0] != 1 or not np.array_equal(
        unique_times, np.arange(1, max_time + 1)
    ):
        raise ValueError("lineage time must contain every integer generation from 1")
    if max_time >= trajectory.states.shape[0]:
        raise ValueError("lineage time extends beyond the state trajectory")

    child_ids = lineage["child_id"].astype(np.int64, copy=False)
    parent_ids = lineage["parent_id"].astype(np.int64, copy=False)
    if np.any(child_ids < 0) or np.any(parent_ids < 0):
        raise ValueError("lineage IDs must be nonnegative integers")
    if len(np.unique(child_ids)) != len(child_ids):
        raise ValueError("each child ID must occur in exactly one birth record")

    active_ids: dict[int, np.ndarray] = {}
    genome_by_id: dict[int, Component] = {}
    previous_children: np.ndarray | None = None
    for time in unique_times:
        time_int = int(time)
        rows = lineage[times == time]
        current_children = rows["child_id"].astype(np.int64, copy=False)
        current_parents = rows["parent_id"].astype(np.int64, copy=False)
        if (
            previous_children is not None
            and not np.isin(current_parents, previous_children).all()
        ):
            raise ValueError(
                "every parent must be active in the immediately previous generation"
            )

        for parent_id, parent_genome in zip(
            current_parents, rows["parent_genome"], strict=True
        ):
            key = int(parent_id)
            component = _as_component(parent_genome)
            existing = genome_by_id.get(key, component)
            if existing != component:
                raise ValueError("one organism ID has conflicting parent genomes")
            genome_by_id[key] = component
        for child_id, child_genome in zip(
            current_children, rows["child_genome"], strict=True
        ):
            key = int(child_id)
            component = _as_component(child_genome)
            existing = genome_by_id.get(key, component)
            if existing != component:
                raise ValueError("one organism ID has conflicting child genomes")
            genome_by_id[key] = component

        active_ids[time_int] = current_children
        previous_children = current_children

    first_rows = lineage[times == 1]
    initial_ids = np.unique(first_rows["parent_id"].astype(np.int64, copy=False))
    if np.intersect1d(child_ids, initial_ids).size:
        raise ValueError("each birth must assign a new organism ID")
    active_ids[0] = initial_ids

    largest_id = int(max(np.max(child_ids), np.max(parent_ids)))
    dense_limit = max(1_000_000, len(lineage) * 16)
    if largest_id <= dense_limit:
        parent_of: np.ndarray | dict[int, int] = np.full(
            largest_id + 1, -1, dtype=np.int64
        )
        parent_of[child_ids] = parent_ids
    else:
        parent_of = {
            int(child): int(parent)
            for child, parent in zip(child_ids, parent_ids, strict=True)
        }
    return active_ids, parent_of, genome_by_id


def _trace_ancestors(
    descendant_ids: np.ndarray,
    parent_of: np.ndarray | dict[int, int],
    generations: int,
) -> np.ndarray:
    ancestors = descendant_ids
    for _ in range(generations):
        if isinstance(parent_of, np.ndarray):
            if np.any(ancestors >= len(parent_of)):
                raise ValueError("lineage contains an unknown descendant ID")
            ancestors = parent_of[ancestors]
            if np.any(ancestors < 0):
                raise ValueError("lineage contains a broken ancestry chain")
        else:
            try:
                ancestors = np.fromiter(
                    (parent_of[int(item)] for item in ancestors),
                    dtype=np.int64,
                    count=len(ancestors),
                )
            except KeyError as error:
                raise ValueError("lineage contains a broken ancestry chain") from error
    return np.unique(ancestors)


def validate_lineage_integrity(trajectory: Trajectory) -> LineageIntegritySummary:
    """Reject missing, duplicated, or disconnected parent-child records."""

    if trajectory.lineage is None:
        raise ValueError("missing required field: lineage")
    active_ids, _, genome_by_id = _validate_and_index_lineage(trajectory)
    return LineageIntegritySummary(
        generation_count=max(active_ids),
        birth_count=len(trajectory.lineage),
        organism_count=len(genome_by_id),
    )


def exact_modes_profile(
    trajectory: Trajectory,
    *,
    filter_length: int = DEFAULT_FILTER_LENGTH,
    resolution: int = DEFAULT_RESOLUTION,
) -> ModesCoreProfile:
    """Calculate exact change, novelty, and ecology time series.

    This subset assumes non-overlapping generations: every birth record at time
    ``g`` names a parent that was active at ``g - 1``. A component is the exact
    ``parent_genome``/``child_genome`` value attached to an organism ID.
    """

    if filter_length < 1 or resolution < 1:
        raise ValueError("filter length and resolution must be positive")
    if trajectory.lineage is None:
        raise UnsupportedMetricInput("missing required field: lineage")

    active_ids, parent_of, genome_by_id = _validate_and_index_lineage(trajectory)
    max_time = max(active_ids)
    if filter_length > max_time:
        raise UnsupportedMetricInput(
            f"lineage horizon {max_time} is shorter than filter length {filter_length}"
        )

    observation_times = tuple(range(0, max_time - filter_length + 1, resolution))
    count_history: list[tuple[tuple[Component, int], ...]] = []
    change: list[float] = []
    novelty: list[float] = []
    ecology: list[float] = []
    previous: set[Component] = set()
    seen: set[Component] = set()

    for time in observation_times:
        future = time + filter_length
        roots = _trace_ancestors(active_ids[future], parent_of, filter_length)
        counts = Counter(genome_by_id[int(root)] for root in roots)
        count_history.append(tuple(counts.items()))
        current = set(counts)
        change.append(float(len(current - previous)))
        novelty.append(float(len(current - seen)))
        seen.update(current)
        total = sum(counts.values())
        entropy = -sum(
            (count / total) * log2(count / total) for count in counts.values()
        )
        ecology.append(float(entropy))
        previous = current

    return ModesCoreProfile(
        observation_times=observation_times,
        persistent_component_counts=tuple(count_history),
        change=tuple(change),
        novelty=tuple(novelty),
        ecology=tuple(ecology),
    )


class ModesProfileCache:
    """Share genealogy reconstruction across the four scalar adapters."""

    def __init__(self) -> None:
        self._profiles: dict[tuple[str, str, int, int], ModesCoreProfile] = {}

    def get(
        self, trajectory: Trajectory, filter_length: int, resolution: int
    ) -> ModesCoreProfile:
        lineage_hash = trajectory.lineage_sha256
        if lineage_hash is None:
            raise UnsupportedMetricInput("missing required field: lineage")
        key = (
            lineage_hash,
            trajectory.state_sha256,
            filter_length,
            resolution,
        )
        if key not in self._profiles:
            self._profiles[key] = exact_modes_profile(
                trajectory,
                filter_length=filter_length,
                resolution=resolution,
            )
        return self._profiles[key]


class _ModesAdapter(MetricAdapter):
    version = "0.1.0-exact"
    required_fields = frozenset({"lineage"})
    score_direction = "higher"

    def __init__(
        self,
        *,
        filter_length: int = DEFAULT_FILTER_LENGTH,
        resolution: int = DEFAULT_RESOLUTION,
        cache: ModesProfileCache | None = None,
    ) -> None:
        if filter_length < 1 or resolution < 1:
            raise ValueError("filter length and resolution must be positive")
        self.filter_length = filter_length
        self.resolution = resolution
        self.cache = cache or ModesProfileCache()

    def implementation_metadata(self) -> dict[str, str]:
        return {
            "adapter": type(self).__name__,
            "paper_doi": MODES_PAPER_DOI,
            "reference_commit": MODES_REFERENCE_COMMIT,
            "reference_url": MODES_REFERENCE_URL,
            "persistence_filter_generations": str(self.filter_length),
            "resolution_generations": str(self.resolution),
            "history_membership": "exact_python_set",
            "historical_reference_history": "bloom_filter_false_positive_0.0001",
            "temporal_summary": "arithmetic_mean",
            "genealogy_model": "non_overlapping_generations",
            "component": "exact_genome_value",
        }

    def _profile(self, trajectory: Trajectory) -> ModesCoreProfile:
        return self.cache.get(trajectory, self.filter_length, self.resolution)

    def _summarize(
        self, values: tuple[float, ...], profile: ModesCoreProfile
    ) -> tuple[float, dict[str, float]]:
        array = np.asarray(values, dtype=np.float64)
        return float(np.mean(array)), {
            "mean": float(np.mean(array)),
            "final": float(array[-1]),
            "maximum": float(np.max(array)),
            "total": float(np.sum(array)),
            "observation_count": float(len(array)),
            "filter_length_generations": float(self.filter_length),
            "resolution_generations": float(self.resolution),
            "first_observation_time": float(profile.observation_times[0]),
            "last_observation_time": float(profile.observation_times[-1]),
        }


class ModesExactChange(_ModesAdapter):
    metric_id = "modes_exact_change"

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        profile = self._profile(trajectory)
        return self._summarize(profile.change, profile)


class ModesExactNovelty(_ModesAdapter):
    metric_id = "modes_exact_novelty"

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        profile = self._profile(trajectory)
        return self._summarize(profile.novelty, profile)


class ModesExactEcology(_ModesAdapter):
    metric_id = "modes_exact_ecology"

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        profile = self._profile(trajectory)
        return self._summarize(profile.ecology, profile)


class ModesExactComplexity(_ModesAdapter):
    metric_id = "modes_exact_complexity"

    def __init__(
        self,
        *,
        component_complexity: ComplexityFunction,
        complexity_id: str,
        filter_length: int = DEFAULT_FILTER_LENGTH,
        resolution: int = DEFAULT_RESOLUTION,
        cache: ModesProfileCache | None = None,
    ) -> None:
        super().__init__(
            filter_length=filter_length, resolution=resolution, cache=cache
        )
        self.component_complexity = component_complexity
        self.complexity_id = complexity_id

    def implementation_metadata(self) -> dict[str, str]:
        return {
            **super().implementation_metadata(),
            "complexity_function": self.complexity_id,
        }

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        profile = self._profile(trajectory)
        values: list[float] = []
        for counts in profile.persistent_component_counts:
            complexities = [
                float(self.component_complexity(component)) for component, _ in counts
            ]
            if not complexities or any(
                value < 0 or not isfinite(value) for value in complexities
            ):
                raise ValueError(
                    "component complexity must return finite nonnegative values"
                )
            values.append(max(complexities))
        return self._summarize(tuple(values), profile)


def evogrid_modes_metrics(
    *,
    filter_length: int = DEFAULT_FILTER_LENGTH,
    resolution: int = DEFAULT_RESOLUTION,
    cache: ModesProfileCache | None = None,
) -> tuple[MetricAdapter, ...]:
    """Return the frozen EvoGrid MODES suite with one informative genome locus."""

    shared_cache = cache or ModesProfileCache()
    shared = {
        "filter_length": filter_length,
        "resolution": resolution,
        "cache": shared_cache,
    }
    return (
        ModesExactChange(**shared),
        ModesExactNovelty(**shared),
        ModesExactEcology(**shared),
        ModesExactComplexity(
            component_complexity=lambda _component: 1.0,
            complexity_id="evogrid_single_informative_categorical_locus_v1",
            **shared,
        ),
    )
