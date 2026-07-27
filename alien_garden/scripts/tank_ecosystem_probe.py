"""Score the tank ecosystem on motion AND retained structure.

Activity alone is a bad objective: naive nutrient turnover drives occupancy to
1.0 and collapses contrast, which is numerically busy and visually dead. This
probe reports occupancy and contrast beside activity so a setting is only
accepted when the world moves and still reads as distinct organisms.
"""

from __future__ import annotations

import argparse
import time

import numpy as np

from alien_garden.flow_lenia import FlowLeniaConfig, OptimizedNumpyFlowLenia
from alien_garden.tank.ecosystem import (
    evaporate,
    load_tank_rule,
    multi_patch_state,
    nutrient_plume,
    scatter_centers,
    season_phase,
    seasoned_rule,
)


def run(
    label: str,
    size: int,
    steps: int,
    season_period: int,
    season_depth: float,
    season_refresh: int,
    turnover_interval: int,
    inflow: float,
    drain: float,
    plume_radius: float,
) -> None:
    base_rule, channels, _ = load_tank_rule()
    config = FlowLeniaConfig(
        height=size,
        width=size,
        channels=channels,
        time_step=0.2,
        kernel_radius=24,
        seed=20260726,
    )
    generator = np.random.default_rng(11)
    engine = OptimizedNumpyFlowLenia(config=config, rule=base_rule)
    state = multi_patch_state(
        config, 20260726, 40, 0.45, scatter_centers(generator, 6)
    )

    previous = state.fields.copy()
    activities: list[float] = []
    occupancies: list[float] = []
    contrasts: list[float] = []
    started = time.perf_counter()
    for index in range(steps):
        if season_depth > 0.0 and index % season_refresh == 0:
            engine = OptimizedNumpyFlowLenia(
                config=config,
                rule=seasoned_rule(
                    base_rule, season_phase(index, season_period), season_depth
                ),
            )
        state = engine.step(state)
        peak = max(float(state.fields.max()), 1e-6)
        if turnover_interval > 0 and index % turnover_interval == 0:
            state, _, _, _ = nutrient_plume(
                state, generator, inflow * peak, plume_radius
            )
            state = evaporate(state, drain, peak)
        if index >= steps // 2:
            activities.append(
                float(np.abs(state.fields - previous).mean(dtype=np.float64) / peak)
            )
            occupancies.append(float(np.mean(state.fields.sum(axis=0) > 0.05 * peak)))
            contrasts.append(float(state.fields.std(dtype=np.float64) / peak))
        previous = state.fields.copy()
    elapsed = time.perf_counter() - started

    activity = float(np.mean(activities))
    occupied = float(np.mean(occupancies))
    contrast = float(np.mean(contrasts))
    # Reward motion and contrast; penalize a world that fills edge to edge.
    quality = activity * 1000.0 * contrast * (1.0 - abs(occupied - 0.22) / 0.78)
    print(
        f"{label:<32}{steps / elapsed:>7.1f}{activity:>11.5f}"
        f"{occupied:>10.3f}{contrast:>10.3f}{quality:>9.3f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=192)
    parser.add_argument("--steps", type=int, default=600)
    args = parser.parse_args()

    header = (
        f"{'condition':<32}{'sps':>7}{'activity':>11}"
        f"{'occupied':>10}{'contrast':>10}{'quality':>9}"
    )
    print(header)
    print("-" * len(header))
    run("static control", args.size, args.steps, 1, 0.0, 1, 0, 0.0, 0.0, 0.06)
    run("seasons only", args.size, args.steps, 900, 0.45, 25, 0, 0.0, 0.0, 0.06)
    run("seasons + tight plume", args.size, args.steps, 900, 0.45, 25, 40, 0.35, 0.05, 0.045)
    run("seasons + sharp evaporate", args.size, args.steps, 900, 0.45, 25, 40, 0.35, 0.12, 0.045)
    run("seasons + hard evaporate", args.size, args.steps, 900, 0.45, 25, 30, 0.50, 0.22, 0.040)
    run("deep seasons + hard evap", args.size, args.steps, 600, 0.65, 20, 30, 0.50, 0.22, 0.040)


if __name__ == "__main__":
    main()
