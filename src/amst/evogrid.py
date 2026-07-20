"""A small, inspectable evolutionary grid used for causal controls."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Callable, Literal

import numpy as np

from .schema import PropertyStatus, Trajectory

GRID_SIZE = 24
STEPS = 128
GENOME_VALUES = 16
SAMPLE_STEPS = tuple(int(value) for value in np.linspace(0, STEPS - 1, 16))
EVOGRID_VERSION = "evogrid-v0.2"
HEREDITY_ADVANTAGE_MIN = 0.03
SELECTION_CORRELATION_MIN = 0.05
ADAPTATION_IMPROVEMENT_MIN = 0.05

InheritanceMode = Literal["copy_with_mutation", "independent", "none"]
SelectionDriver = Literal["genome_reward", "neutral", "position", "none"]
MutationMode = Literal["step", "random", "none"]
StepObserver = Callable[[int, np.ndarray, np.ndarray], None]

LINEAGE_DTYPE = np.dtype(
    [
        ("time", "<i2"),
        ("parent_id", "<i8"),
        ("child_id", "<i8"),
        ("parent_genome", "u1"),
        ("child_genome", "u1"),
        ("mutated", "?"),
        ("parent_reward", "<f4"),
    ]
)

EVENT_DTYPE = np.dtype(
    [
        ("time", "<i2"),
        ("environment_target", "u1"),
        ("mean_reward", "<f4"),
        ("mean_genome", "<f4"),
        ("unique_genomes", "<i2"),
        ("births", "<i4"),
        ("mutations", "<i4"),
        ("reward_descendant_correlation", "<f4"),
    ]
)


@dataclass(frozen=True, slots=True)
class EvoGridCondition:
    condition_id: str
    inheritance_mode: InheritanceMode
    selection_driver: SelectionDriver
    mutation_mode: MutationMode
    mutation_rate: float


@dataclass(frozen=True, slots=True)
class EvoGridWorldConfig:
    """Parameters that define one independent EvoGrid experimental unit."""

    configuration_id: str
    shift_step: int = 48
    pre_shift_target: int = 3
    post_shift_target: int = 12
    reward_sigma: float = 1.4
    selection_power: float = 4.0
    step_mutation_rate_multiplier: float = 1.0
    initial_center: int = 3
    initial_radius: int = 2

    def __post_init__(self) -> None:
        if not 1 < self.shift_step < STEPS - 1:
            raise ValueError(
                "shift_step must leave observations before and after the shift"
            )
        for name, value in (
            ("pre_shift_target", self.pre_shift_target),
            ("post_shift_target", self.post_shift_target),
            ("initial_center", self.initial_center),
        ):
            if not 0 <= value < GENOME_VALUES:
                raise ValueError(f"{name} must be a valid genome value")
        if self.reward_sigma <= 0 or self.selection_power <= 0:
            raise ValueError("reward_sigma and selection_power must be positive")
        if self.step_mutation_rate_multiplier <= 0 or self.initial_radius < 0:
            raise ValueError(
                "step_mutation_rate_multiplier must be positive and initial_radius nonnegative"
            )


BASELINE_WORLD_CONFIG = EvoGridWorldConfig("baseline")
SHIFT_STEP = BASELINE_WORLD_CONFIG.shift_step

# This cohort is deliberately frozen in code and in configs/fixtures/evogrid.json.
# It changes one main factor at a time, plus one combined-boundary configuration.
DEVELOPMENT_WORLD_CONFIGS = (
    BASELINE_WORLD_CONFIG,
    EvoGridWorldConfig("early_shift", shift_step=40),
    EvoGridWorldConfig("late_shift", shift_step=56),
    EvoGridWorldConfig("narrow_reward", reward_sigma=1.2),
    EvoGridWorldConfig("broad_reward", reward_sigma=1.6),
    EvoGridWorldConfig("weaker_selection", selection_power=3.5),
    EvoGridWorldConfig("stronger_selection", selection_power=4.5),
    EvoGridWorldConfig("lower_mutation", step_mutation_rate_multiplier=0.85),
    EvoGridWorldConfig("higher_mutation", step_mutation_rate_multiplier=1.15),
    EvoGridWorldConfig(
        "lower_targets",
        pre_shift_target=2,
        post_shift_target=11,
        initial_center=2,
    ),
    EvoGridWorldConfig(
        "higher_targets",
        pre_shift_target=4,
        post_shift_target=13,
        initial_center=4,
    ),
    EvoGridWorldConfig(
        "combined_boundary",
        shift_step=44,
        pre_shift_target=2,
        post_shift_target=13,
        reward_sigma=1.5,
        selection_power=3.75,
        step_mutation_rate_multiplier=1.1,
        initial_center=2,
    ),
)


CONDITIONS = (
    EvoGridCondition("evolving", "copy_with_mutation", "genome_reward", "step", 0.18),
    EvoGridCondition("no_mutation", "copy_with_mutation", "genome_reward", "none", 0.0),
    EvoGridCondition("broken_heredity", "independent", "genome_reward", "random", 1.0),
    EvoGridCondition(
        "neutral_selection", "copy_with_mutation", "neutral", "step", 0.18
    ),
    EvoGridCondition(
        "genotype_decoupled", "copy_with_mutation", "position", "step", 0.18
    ),
    EvoGridCondition("high_churn", "copy_with_mutation", "neutral", "random", 0.80),
    EvoGridCondition("frozen", "none", "none", "none", 0.0),
)

EXPECTED_LABELS: dict[str, dict[str, PropertyStatus]] = {
    "evolving": {
        "R": "present",
        "H": "present",
        "M": "present",
        "S": "present",
        "A": "present",
    },
    "no_mutation": {
        "R": "present",
        "H": "present",
        "M": "absent",
        "S": "present",
        "A": "absent",
    },
    "broken_heredity": {
        "R": "present",
        "H": "absent",
        "M": "absent",
        "S": "present",
        "A": "absent",
    },
    "neutral_selection": {
        "R": "present",
        "H": "present",
        "M": "present",
        "S": "absent",
        "A": "absent",
    },
    "genotype_decoupled": {
        "R": "present",
        "H": "present",
        "M": "present",
        "S": "absent",
        "A": "absent",
    },
    "high_churn": {
        "R": "present",
        "H": "present",
        "M": "present",
        "S": "absent",
        "A": "absent",
    },
    "frozen": {
        "R": "absent",
        "H": "absent",
        "M": "absent",
        "S": "absent",
        "A": "absent",
    },
}

_NEIGHBOR_OFFSETS = tuple((dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1))


def _resource_field(target: int) -> np.ndarray:
    rows, columns = np.indices((GRID_SIZE, GRID_SIZE))
    variation = ((rows // 6 + columns // 6) % 3) - 1
    return np.clip(target + variation, 0, GENOME_VALUES - 1).astype(np.uint8)


def evogrid_resource_field(target: int) -> np.ndarray:
    """Return the scientific resource field used by the EvoGrid engine."""

    if not 0 <= target < GENOME_VALUES:
        raise ValueError("target must be a valid genome value")
    return _resource_field(target)


def _reward(
    genomes: np.ndarray, field: np.ndarray, reward_sigma: float = 1.4
) -> np.ndarray:
    distance = genomes.astype(np.float64) - field.astype(np.float64)
    return 0.02 + np.exp(-(distance**2) / (2.0 * reward_sigma**2))


def evogrid_reward(
    genomes: np.ndarray, field: np.ndarray, reward_sigma: float
) -> np.ndarray:
    """Recompute EvoGrid reward from scientific state and world parameters."""

    if genomes.shape != field.shape:
        raise ValueError("genomes and resource field must have the same shape")
    if reward_sigma <= 0:
        raise ValueError("reward_sigma must be positive")
    return _reward(genomes, field, reward_sigma)


def _position_fitness() -> np.ndarray:
    rows, columns = np.indices((GRID_SIZE, GRID_SIZE))
    return 0.2 + 0.8 * ((rows + 2 * columns) % 7) / 6.0


def _render(states: np.ndarray) -> np.ndarray:
    phases = np.linspace(0.0, 2.0 * np.pi, GENOME_VALUES, endpoint=False)
    palette = (
        np.stack(
            [
                128 + 110 * np.sin(phases),
                128 + 110 * np.sin(phases + 2.0 * np.pi / 3.0),
                128 + 110 * np.sin(phases + 4.0 * np.pi / 3.0),
            ],
            axis=1,
        )
        .clip(0, 255)
        .astype(np.uint8)
    )
    return palette[states[np.asarray(SAMPLE_STEPS)]]


def _initial_population(seed: int, world_config: EvoGridWorldConfig) -> np.ndarray:
    generator = np.random.default_rng(seed)
    return np.clip(
        world_config.initial_center
        + generator.integers(
            -world_config.initial_radius,
            world_config.initial_radius + 1,
            size=(GRID_SIZE, GRID_SIZE),
        ),
        0,
        GENOME_VALUES - 1,
    ).astype(np.uint8)


def _choose_parents(
    *,
    generator: np.random.Generator,
    genomes: np.ndarray,
    organism_ids: np.ndarray,
    assay_reward: np.ndarray,
    driver: SelectionDriver,
    selection_power: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    candidate_genomes = np.stack(
        [np.roll(genomes, shift=offset, axis=(0, 1)) for offset in _NEIGHBOR_OFFSETS]
    )
    candidate_ids = np.stack(
        [
            np.roll(organism_ids, shift=offset, axis=(0, 1))
            for offset in _NEIGHBOR_OFFSETS
        ]
    )
    positions = np.arange(GRID_SIZE * GRID_SIZE, dtype=np.int32).reshape(
        GRID_SIZE, GRID_SIZE
    )
    candidate_positions = np.stack(
        [np.roll(positions, shift=offset, axis=(0, 1)) for offset in _NEIGHBOR_OFFSETS]
    )

    if driver == "genome_reward":
        source = assay_reward**selection_power + 1e-9
    elif driver == "position":
        source = _position_fitness()
    else:
        source = np.ones_like(assay_reward)
    weights = np.stack(
        [np.roll(source, shift=offset, axis=(0, 1)) for offset in _NEIGHBOR_OFFSETS]
    )
    cumulative = np.cumsum(weights, axis=0)
    draws = generator.random((GRID_SIZE, GRID_SIZE)) * cumulative[-1]
    choices = np.sum(draws[None, ...] > cumulative, axis=0).clip(
        0, len(_NEIGHBOR_OFFSETS) - 1
    )

    parent_genomes = np.take_along_axis(candidate_genomes, choices[None, ...], axis=0)[
        0
    ]
    parent_ids = np.take_along_axis(candidate_ids, choices[None, ...], axis=0)[0]
    parent_positions = np.take_along_axis(
        candidate_positions, choices[None, ...], axis=0
    )[0]
    descendant_counts = np.bincount(
        parent_positions.ravel(), minlength=GRID_SIZE * GRID_SIZE
    )
    if np.std(assay_reward) == 0 or np.std(descendant_counts) == 0:
        correlation = 0.0
    else:
        correlation = float(np.corrcoef(assay_reward.ravel(), descendant_counts)[0, 1])
    return parent_genomes, parent_ids, parent_positions, correlation


def _offspring_genomes(
    *,
    generator: np.random.Generator,
    parent_genomes: np.ndarray,
    condition: EvoGridCondition,
    step_mutation_rate_multiplier: float,
) -> tuple[np.ndarray, np.ndarray]:
    if condition.inheritance_mode == "independent":
        children = generator.integers(
            0, GENOME_VALUES, size=parent_genomes.shape, dtype=np.uint8
        )
        return children, children != parent_genomes

    children = parent_genomes.copy()
    if condition.mutation_mode == "none":
        return children, np.zeros_like(children, dtype=bool)

    multiplier = (
        step_mutation_rate_multiplier if condition.mutation_mode == "step" else 1.0
    )
    mutation_rate = min(1.0, condition.mutation_rate * multiplier)
    mutation_mask = generator.random(children.shape) < mutation_rate
    if condition.mutation_mode == "step":
        deltas = generator.choice(
            np.array([-1, 1], dtype=np.int16), size=children.shape
        )
        proposed = np.clip(
            children.astype(np.int16) + deltas, 0, GENOME_VALUES - 1
        ).astype(np.uint8)
    else:
        proposed = generator.integers(
            0, GENOME_VALUES, size=children.shape, dtype=np.uint8
        )
    children[mutation_mask] = proposed[mutation_mask]
    return children, children != parent_genomes


def _event_record(
    *,
    time: int,
    target: int,
    genomes: np.ndarray,
    reward: np.ndarray,
    births: int,
    mutations: int,
    correlation: float,
) -> np.ndarray:
    event = np.empty(1, dtype=EVENT_DTYPE)
    event[0] = (
        time,
        target,
        float(np.mean(reward)),
        float(np.mean(genomes)),
        len(np.unique(genomes)),
        births,
        mutations,
        correlation,
    )
    return event


def _notify_step(
    observer: StepObserver | None,
    time: int,
    genomes: np.ndarray,
    event: np.ndarray,
) -> None:
    if observer is None:
        return
    state_snapshot = genomes.copy()
    event_snapshot = event.copy()
    state_snapshot.setflags(write=False)
    event_snapshot.setflags(write=False)
    observer(time, state_snapshot, event_snapshot)


def audit_evogrid(
    trajectory: Trajectory,
) -> tuple[dict[str, PropertyStatus], dict[str, float | int | str]]:
    """Derive causal labels from engine metadata, event logs, and a common-garden assay."""

    assert trajectory.events is not None
    condition = str(trajectory.metadata["condition_id"])
    inheritance_mode = str(trajectory.metadata["inheritance_mode"])
    selection_driver = str(trajectory.metadata["selection_driver"])
    world_config = EvoGridWorldConfig(**dict(trajectory.metadata["world_config"]))
    lineage = trajectory.lineage

    reproduction = (
        lineage is not None
        and len(lineage) > 0
        and int(trajectory.events["births"].sum()) > 0
    )
    if lineage is None or len(lineage) == 0:
        observed_similarity = 0.0
        shuffled_similarity = 0.0
        transmitted_mutations = 0
    else:
        observed_similarity = float(
            np.mean(
                1.0
                - np.abs(
                    lineage["parent_genome"].astype(float) - lineage["child_genome"]
                )
                / 15.0
            )
        )
        generator = np.random.default_rng(99173)
        shuffled = lineage["parent_genome"].copy()
        for time in np.unique(lineage["time"]):
            indices = np.flatnonzero(lineage["time"] == time)
            shuffled[indices] = generator.permutation(shuffled[indices])
        shuffled_similarity = float(
            np.mean(
                1.0 - np.abs(shuffled.astype(float) - lineage["child_genome"]) / 15.0
            )
        )
        mutated_children = lineage["child_id"][lineage["mutated"]]
        later_parents = np.unique(lineage["parent_id"])
        transmitted_mutations = int(np.isin(mutated_children, later_parents).sum())

    heredity_advantage = observed_similarity - shuffled_similarity
    heredity = (
        reproduction
        and inheritance_mode == "copy_with_mutation"
        and heredity_advantage > HEREDITY_ADVANTAGE_MIN
    )
    heritable_mutation = heredity and transmitted_mutations > 0
    selection_correlation = float(
        np.mean(trajectory.events["reward_descendant_correlation"][1:])
    )
    selection = (
        reproduction
        and selection_driver == "genome_reward"
        and selection_correlation > SELECTION_CORRELATION_MIN
    )

    post_field = _resource_field(world_config.post_shift_target)
    ancestor_reward = float(
        np.mean(
            _reward(
                trajectory.states[world_config.shift_step - 1],
                post_field,
                world_config.reward_sigma,
            )
        )
    )
    final_reward = float(
        np.mean(_reward(trajectory.states[-1], post_field, world_config.reward_sigma))
    )
    improvement = final_reward - ancestor_reward
    adaptation = (
        reproduction
        and heredity
        and heritable_mutation
        and selection
        and improvement > ADAPTATION_IMPROVEMENT_MIN
    )

    labels: dict[str, PropertyStatus] = {
        "R": "present" if reproduction else "absent",
        "H": "present" if heredity else "absent",
        "M": "present" if heritable_mutation else "absent",
        "S": "present" if selection else "absent",
        "A": "present" if adaptation else "absent",
        "N": "unknown",
        "E": "not_applicable",
    }
    diagnostics: dict[str, float | int | str] = {
        "condition_id": condition,
        "lineage_events": 0 if lineage is None else len(lineage),
        "observed_parent_child_similarity": observed_similarity,
        "shuffled_parent_child_similarity": shuffled_similarity,
        "parent_child_similarity_advantage": heredity_advantage,
        "transmitted_mutations": transmitted_mutations,
        "mean_reward_descendant_correlation": selection_correlation,
        "ancestor_post_shift_reward": ancestor_reward,
        "final_post_shift_reward": final_reward,
        "common_garden_improvement": improvement,
        "heredity_advantage_threshold": HEREDITY_ADVANTAGE_MIN,
        "selection_correlation_threshold": SELECTION_CORRELATION_MIN,
        "adaptation_improvement_threshold": ADAPTATION_IMPROVEMENT_MIN,
    }
    return labels, diagnostics


def run_evogrid_condition(
    condition: EvoGridCondition,
    seed: int,
    world_config: EvoGridWorldConfig = BASELINE_WORLD_CONFIG,
    *,
    on_step: StepObserver | None = None,
) -> Trajectory:
    """Run one EvoGrid condition from a seed-shared initial population."""

    generator = np.random.default_rng(seed)
    genomes = _initial_population(seed, world_config)
    organism_ids = np.arange(GRID_SIZE * GRID_SIZE, dtype=np.int64).reshape(
        GRID_SIZE, GRID_SIZE
    )
    next_id = GRID_SIZE * GRID_SIZE
    states = np.empty((STEPS, GRID_SIZE, GRID_SIZE), dtype=np.uint8)
    states[0] = genomes
    lineage_chunks: list[np.ndarray] = []
    event_chunks: list[np.ndarray] = []

    initial_field = _resource_field(world_config.pre_shift_target)
    initial_reward = _reward(genomes, initial_field, world_config.reward_sigma)
    event_chunks.append(
        _event_record(
            time=0,
            target=world_config.pre_shift_target,
            genomes=genomes,
            reward=initial_reward,
            births=0,
            mutations=0,
            correlation=0.0,
        )
    )
    _notify_step(on_step, 0, genomes, event_chunks[-1])

    for time in range(1, STEPS):
        target = (
            world_config.pre_shift_target
            if time < world_config.shift_step
            else world_config.post_shift_target
        )
        field = _resource_field(target)
        assay_reward = _reward(genomes, field, world_config.reward_sigma)

        if condition.inheritance_mode == "none":
            states[time] = genomes
            event_chunks.append(
                _event_record(
                    time=time,
                    target=target,
                    genomes=genomes,
                    reward=assay_reward,
                    births=0,
                    mutations=0,
                    correlation=0.0,
                )
            )
            _notify_step(on_step, time, genomes, event_chunks[-1])
            continue

        parent_genomes, parent_ids, _, correlation = _choose_parents(
            generator=generator,
            genomes=genomes,
            organism_ids=organism_ids,
            assay_reward=assay_reward,
            driver=condition.selection_driver,
            selection_power=world_config.selection_power,
        )
        children, mutated = _offspring_genomes(
            generator=generator,
            parent_genomes=parent_genomes,
            condition=condition,
            step_mutation_rate_multiplier=world_config.step_mutation_rate_multiplier,
        )
        child_ids = np.arange(
            next_id, next_id + GRID_SIZE * GRID_SIZE, dtype=np.int64
        ).reshape(GRID_SIZE, GRID_SIZE)
        next_id += GRID_SIZE * GRID_SIZE

        lineage = np.empty(GRID_SIZE * GRID_SIZE, dtype=LINEAGE_DTYPE)
        lineage["time"] = time
        lineage["parent_id"] = parent_ids.ravel()
        lineage["child_id"] = child_ids.ravel()
        lineage["parent_genome"] = parent_genomes.ravel()
        lineage["child_genome"] = children.ravel()
        lineage["mutated"] = mutated.ravel()
        selected_parent_reward = _reward(
            parent_genomes, field, world_config.reward_sigma
        )
        lineage["parent_reward"] = selected_parent_reward.ravel()
        lineage_chunks.append(lineage)

        genomes = children
        organism_ids = child_ids
        states[time] = genomes
        child_reward = _reward(genomes, field, world_config.reward_sigma)
        event_chunks.append(
            _event_record(
                time=time,
                target=target,
                genomes=genomes,
                reward=child_reward,
                births=GRID_SIZE * GRID_SIZE,
                mutations=int(mutated.sum()),
                correlation=correlation,
            )
        )
        _notify_step(on_step, time, genomes, event_chunks[-1])

    events = np.concatenate(event_chunks)
    lineage = np.concatenate(lineage_chunks) if lineage_chunks else None
    metadata = {
        "fixture_version": EVOGRID_VERSION,
        "condition_id": condition.condition_id,
        "inheritance_mode": condition.inheritance_mode,
        "selection_driver": condition.selection_driver,
        "mutation_mode": condition.mutation_mode,
        "mutation_rate": condition.mutation_rate,
        "effective_mutation_rate": min(
            1.0,
            condition.mutation_rate
            * (
                world_config.step_mutation_rate_multiplier
                if condition.mutation_mode == "step"
                else 1.0
            ),
        ),
        "configuration_id": world_config.configuration_id,
        "shift_step": world_config.shift_step,
        "pre_shift_target": world_config.pre_shift_target,
        "post_shift_target": world_config.post_shift_target,
        "world_config": asdict(world_config),
        "condition": asdict(condition),
        "known_by": "engine intervention plus event audit",
        "renderer_id": "genome-palette-v1",
    }
    preliminary = Trajectory(
        run_id=(
            f"evogrid-{world_config.configuration_id}-{condition.condition_id}"
            f"-seed-{seed}"
        ),
        fixture_id="evogrid",
        condition_id=condition.condition_id,
        seed=seed,
        states=states,
        frames=_render(states),
        sample_steps=SAMPLE_STEPS,
        labels={key: "unknown" for key in ("R", "H", "M", "S", "A", "N", "E")},
        metadata=metadata,
        events=events,
        lineage=lineage,
    )
    labels, diagnostics = audit_evogrid(preliminary)
    metadata["label_diagnostics"] = diagnostics
    return Trajectory(
        run_id=preliminary.run_id,
        fixture_id=preliminary.fixture_id,
        condition_id=preliminary.condition_id,
        seed=preliminary.seed,
        states=preliminary.states,
        frames=preliminary.frames,
        sample_steps=preliminary.sample_steps,
        labels=labels,
        metadata=metadata,
        events=preliminary.events,
        lineage=preliminary.lineage,
    )


def build_evogrid_panel(
    seed: int, world_config: EvoGridWorldConfig = BASELINE_WORLD_CONFIG
) -> tuple[Trajectory, ...]:
    return tuple(
        run_evogrid_condition(condition, seed, world_config) for condition in CONDITIONS
    )
