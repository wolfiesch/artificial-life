"""The motion expedition loop: mutate, evaluate in parallel, keep diverse movers."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.reference_case import load_reference_case

from .archive import BehaviourArchive, Occupant
from .genome import Genome
from .runner import DEFAULT_WORKERS, Horizons, Trial, evaluate_batch, seed_stream

CONFIG_ROOT = Path(__file__).resolve().parents[3] / "configs"


@dataclass(frozen=True, slots=True)
class ExpeditionSpec:
    """Everything that determines one reproducible motion search."""

    case_name: str = "reference_world.json"
    waves: int = 12
    wave_size: int = 64
    mutation_scale: float = 0.15
    exploration_fraction: float = 0.25
    seeds_per_genome: int = 1
    workers: int = DEFAULT_WORKERS
    seed: int = 20260726
    horizons: Horizons = Horizons()

    def __post_init__(self) -> None:
        if self.waves < 1 or self.wave_size < 1:
            raise ValueError("waves and wave_size must be positive")
        if not 0.0 <= self.exploration_fraction <= 1.0:
            raise ValueError("exploration_fraction must be in [0, 1]")
        if self.mutation_scale <= 0.0:
            raise ValueError("mutation_scale must be positive")


def run_expedition(
    spec: ExpeditionSpec, output: Path, quiet: bool = False
) -> BehaviourArchive:
    """Search for candidates that travel, keeping one best per behaviour cell."""

    case = load_reference_case(CONFIG_ROOT / spec.case_name)
    config = FlowLeniaConfig(
        height=case.config.height,
        width=case.config.width,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    root = Genome.from_case(case)
    generator = np.random.default_rng(spec.seed)
    archive = BehaviourArchive()
    started = time.perf_counter()

    if not quiet:
        print(
            f"case {case.identifier}  grid {config.height}x{config.width}"
            f"x{config.channels}  workers {spec.workers}"
        )
        print(
            f"screen {spec.horizons.screen_steps} steps, "
            f"confirm {spec.horizons.confirm_steps} steps, "
            f"{spec.waves} waves x {spec.wave_size}"
        )
        header = (
            f"{'wave':>5}{'evaluated':>11}{'confirmed':>11}{'cells':>7}"
            f"{'best_cells':>12}{'straight':>10}{'sec':>8}"
        )
        print(header)
        print("-" * len(header))

    explore_count = max(1, int(spec.wave_size * spec.exploration_fraction))
    for wave in range(spec.waves):
        parents = archive.parents(generator, spec.wave_size - explore_count)
        genomes = [
            root.with_random_seeding(generator) for _ in range(explore_count)
        ]
        genomes.extend(parent.genome for parent in parents)
        while len(genomes) < spec.wave_size:
            genomes.append(root.with_random_seeding(generator))

        trials = [
            Trial(
                genome=genome.mutated(generator, spec.mutation_scale),
                seed=seed,
                generation=wave,
            )
            for genome, seed in zip(
                genomes, seed_stream(generator, len(genomes)), strict=True
            )
        ]

        wave_started = time.perf_counter()
        outcomes, confirmed = evaluate_batch(
            trials, config, spec.horizons, spec.workers
        )
        for outcome in outcomes:
            # Only confirmed candidates carry a real score; screened-out ones
            # score zero and the archive rejects them.
            archive.consider(
                Occupant(
                    genome=outcome.trial.genome,
                    descriptor=outcome.descriptor,
                    score=outcome.score,
                    seed=outcome.trial.seed,
                    generation=outcome.trial.generation,
                    horizon=outcome.horizon,
                )
            )
        best = archive.best(1)
        if not quiet:
            print(
                f"{wave:>5}{archive.considered:>11}{confirmed:>11}"
                f"{len(archive.cells):>7}"
                f"{(best[0].descriptor.path_cells if best else 0.0):>12.2f}"
                f"{(best[0].descriptor.straightness if best else 0.0):>10.3f}"
                f"{time.perf_counter() - wave_started:>8.1f}"
            )
        archive.save(output / "archive.json")

    elapsed = time.perf_counter() - started
    summary = {
        "schema": "alien-garden-motion-expedition-v0",
        "case": case.identifier,
        "waves": spec.waves,
        "wave_size": spec.wave_size,
        "mutation_scale": spec.mutation_scale,
        "workers": spec.workers,
        "seed": spec.seed,
        "screen_steps": spec.horizons.screen_steps,
        "confirm_steps": spec.horizons.confirm_steps,
        "evaluated": archive.considered,
        "survived": archive.survived,
        "cells_filled": len(archive.cells),
        "elapsed_seconds": elapsed,
        "candidates_per_second": archive.considered / elapsed if elapsed > 0 else 0.0,
        "best": [occupant.to_dict() for occupant in archive.best(10)],
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))

    if not quiet:
        print(
            f"\n{archive.considered} candidates in {elapsed:.1f}s "
            f"({archive.considered / elapsed:.1f}/s), "
            f"{len(archive.cells)} behaviour cells filled"
        )
        print(f"\n{'rank':>5}{'cells':>9}{'straight':>10}{'occupied':>10}{'parts':>7}")
        for rank, occupant in enumerate(archive.best(10), start=1):
            motion = occupant.descriptor
            print(
                f"{rank:>5}{motion.path_cells:>9.2f}{motion.straightness:>10.3f}"
                f"{motion.occupied_fraction:>10.3f}{motion.component_count:>7}"
            )
    return archive


__all__ = ["CONFIG_ROOT", "ExpeditionSpec", "run_expedition"]
