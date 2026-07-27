"""Parallel, staged evaluation of candidate worlds.

Two policies do most of the work here.

**Staged horizons.** Most candidates are dead or frozen long before a long run
finishes, so every candidate gets a cheap screen and only survivors earn the
expensive confirm. The promotion threshold is deliberately generous: screening
is for discarding the obviously dead, not for picking winners.

**Process parallelism.** Candidate evaluations are independent. Measured on this
machine, a pool of 8 gives 6.36x while a pool of 12 gives only 4.85x, because
the efficiency cores and NumPy's internal threading fight each other. Workers
are therefore pinned single-threaded and the default pool is 8.
"""

from __future__ import annotations

import hashlib
import os

# Must precede the NumPy import in every worker process.
for _variable in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ.setdefault(_variable, "1")

import multiprocessing as mp  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from typing import Callable, TypeVar  # noqa: E402

import numpy as np  # noqa: E402

from alien_garden.contracts import WorldState  # noqa: E402
from alien_garden.flow_lenia import FlowLeniaConfig  # noqa: E402

from .fast_engine import FastFlowLenia  # noqa: E402
from .genome import Genome  # noqa: E402
from .motion import MotionDescriptor, describe_motion, motion_score  # noqa: E402

DEFAULT_WORKERS = 8
SAMPLE_EVERY = 32


@dataclass(frozen=True, slots=True)
class Horizons:
    """Screen cheaply, then let only the best of each wave earn a longer look.

    An absolute promotion threshold does not work here: nearly every surviving
    candidate creeps a little, so a small cutoff promoted 29 of 32 and the
    staging saved nothing. Promotion is therefore rank-based within the wave,
    which fixes the confirm budget regardless of how generous the screen looks.
    """

    screen_steps: int = 192
    confirm_steps: int = 1024
    promote_fraction: float = 0.25
    minimum_promoted: int = 2

    def __post_init__(self) -> None:
        if self.screen_steps < SAMPLE_EVERY * 2:
            raise ValueError("screen_steps must allow at least two samples")
        if self.confirm_steps < self.screen_steps:
            raise ValueError("confirm_steps must not be shorter than screen_steps")
        if not 0.0 < self.promote_fraction <= 1.0:
            raise ValueError("promote_fraction must be in (0, 1]")
        if self.minimum_promoted < 1:
            raise ValueError("minimum_promoted must be positive")


@dataclass(frozen=True, slots=True)
class Trial:
    """One candidate and the seed its world is built from."""

    genome: Genome
    seed: int
    generation: int


@dataclass(frozen=True, slots=True)
class Outcome:
    """The result of evaluating one trial."""

    trial: Trial
    descriptor: MotionDescriptor
    score: float
    horizon: int
    promoted: bool


def _run(
    genome: Genome, config: FlowLeniaConfig, seed: int, steps: int
) -> tuple[WorldState, ...]:
    engine = FastFlowLenia(config=config, rule=genome.rule)
    state = genome.seeded_state(config, seed)
    samples = [state]
    for index in range(steps):
        state = engine.step(state)
        if (index + 1) % SAMPLE_EVERY == 0:
            samples.append(state)
    if samples[-1] is not state:
        samples.append(state)
    return tuple(samples)


def _run_id(genome: Genome, seed: int) -> str:
    payload = repr(genome.to_dict()).encode("utf-8") + str(seed).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def screen(argument: tuple[Trial, FlowLeniaConfig, int]) -> Outcome:
    """Run the cheap horizon only. Executed in a worker process."""

    trial, config, steps = argument
    try:
        samples = _run(trial.genome, config, trial.seed, steps)
        descriptor = describe_motion(
            samples, run_id=_run_id(trial.genome, trial.seed)
        )
    except (FloatingPointError, OverflowError, ValueError):
        return Outcome(trial, _dead(), 0.0, steps, False)
    return Outcome(trial, descriptor, 0.0, steps, False)


def confirm(argument: tuple[Trial, FlowLeniaConfig, int]) -> Outcome:
    """Run the earned long horizon and score it. Executed in a worker process."""

    trial, config, steps = argument
    try:
        samples = _run(trial.genome, config, trial.seed, steps)
        descriptor = describe_motion(
            samples, run_id=_run_id(trial.genome, trial.seed)
        )
    except (FloatingPointError, OverflowError, ValueError):
        return Outcome(trial, _dead(), 0.0, steps, False)
    return Outcome(trial, descriptor, motion_score(descriptor), steps, True)


def _dead() -> MotionDescriptor:
    return MotionDescriptor(
        path_cells=0.0,
        net_cells=0.0,
        straightness=0.0,
        occupied_fraction=0.0,
        density_contrast=0.0,
        mass_ratio=0.0,
        component_count=0,
        coherent=False,
        alive=False,
    )


_Payload = TypeVar("_Payload")
_Result = TypeVar("_Result")


def map_workers(
    function: Callable[[_Payload], _Result],
    payload: list[_Payload],
    workers: int,
) -> list[_Result]:
    """Map `function` over `payload`, in a spawn pool when workers allow.

    Shared with the attractor search. That module must import this one before
    anything pulls in NumPy, so the single-thread environment variables set at
    the top of this file are in place when a spawned worker imports it.
    """

    if not payload:
        return []
    if workers <= 1:
        return [function(item) for item in payload]
    context = mp.get_context("spawn")
    with context.Pool(processes=workers) as pool:
        return pool.map(function, payload, chunksize=1)


def evaluate_batch(
    trials: list[Trial],
    config: FlowLeniaConfig,
    horizons: Horizons,
    workers: int = DEFAULT_WORKERS,
) -> tuple[list[Outcome], int]:
    """Screen a whole wave, then confirm only its best performers.

    Returns every outcome plus the number that earned a confirm run, so the
    caller can report the real promotion rate rather than assume it.
    """

    if not trials:
        return [], 0

    screened = map_workers(
        screen,
        [(trial, config, horizons.screen_steps) for trial in trials],
        workers,
    )
    living = sorted(
        (outcome for outcome in screened if outcome.descriptor.alive),
        key=lambda outcome: outcome.descriptor.path_cells,
        reverse=True,
    )

    quota = max(
        horizons.minimum_promoted,
        int(round(len(trials) * horizons.promote_fraction)),
    )
    promoted = living[:quota]
    promoted_ids = {id(outcome) for outcome in promoted}
    rejected = [outcome for outcome in screened if id(outcome) not in promoted_ids]

    confirmed = map_workers(
        confirm,
        [(outcome.trial, config, horizons.confirm_steps) for outcome in promoted],
        workers,
    )
    return confirmed + rejected, len(confirmed)


def seed_stream(generator: np.random.Generator, count: int) -> list[int]:
    """Draw independent world seeds for one wave."""

    return [int(value) for value in generator.integers(0, 2**31 - 1, size=count)]


__all__ = [
    "DEFAULT_WORKERS",
    "Horizons",
    "Outcome",
    "Trial",
    "confirm",
    "evaluate_batch",
    "map_workers",
    "screen",
    "seed_stream",
]
