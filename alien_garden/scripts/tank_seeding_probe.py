"""Find a seeding regime that sustains several distinct organisms.

One merged blob covering the torus is a lava lamp, not a tank. This probe
sweeps initial patch count, size, and amplitude, then uses the project's own
periodic connected-component segmentation to count how many separate organisms
are still alive at the end of the run.
"""

from __future__ import annotations

import argparse
import hashlib
import time

import numpy as np

from alien_garden.flow_lenia import FlowLeniaConfig, OptimizedNumpyFlowLenia
from alien_garden.lineage import LineageObservationSpec, segment_components
from alien_garden.tank.ecosystem import (
    load_tank_rule,
    multi_patch_state,
    scatter_centers,
    season_phase,
    seasoned_rule,
)

RUN_ID = hashlib.sha256(b"tank-seeding-probe").hexdigest()
SPEC = LineageObservationSpec()


def trial(
    size: int,
    steps: int,
    patch_count: int,
    patch_size: int,
    amplitude: float,
    season_depth: float,
    season_period: int,
    season_refresh: int,
) -> dict[str, float]:
    base_rule, channels, _ = load_tank_rule()
    config = FlowLeniaConfig(
        height=size,
        width=size,
        channels=channels,
        time_step=0.2,
        kernel_radius=24,
        seed=20260726,
    )
    generator = np.random.default_rng(5)
    engine = OptimizedNumpyFlowLenia(config=config, rule=base_rule)
    state = multi_patch_state(
        config,
        20260726,
        patch_size,
        amplitude,
        scatter_centers(generator, patch_count),
    )

    previous = state.fields.copy()
    activities: list[float] = []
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
        if index >= steps // 2:
            peak = max(float(state.fields.max()), 1e-6)
            activities.append(
                float(np.abs(state.fields - previous).mean(dtype=np.float64) / peak)
            )
        previous = state.fields.copy()
    elapsed = time.perf_counter() - started

    components = segment_components(state, RUN_ID, SPEC)
    peak = max(float(state.fields.max()), 1e-6)
    return {
        "steps_per_second": steps / elapsed,
        "organisms": float(len(components)),
        "activity": float(np.mean(activities)) if activities else 0.0,
        "occupied": float(np.mean(state.fields.sum(axis=0) > 0.05 * peak)),
        "contrast": float(state.fields.std(dtype=np.float64) / peak),
        "mass": float(state.fields.sum(dtype=np.float64)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=192)
    parser.add_argument("--steps", type=int, default=500)
    args = parser.parse_args()

    grid = [
        (6, 40, 0.45),
        (8, 24, 0.35),
        (10, 20, 0.30),
        (12, 16, 0.30),
        (14, 14, 0.25),
        (18, 12, 0.22),
    ]
    header = (
        f"{'patches':>8}{'size':>6}{'amp':>6}{'sps':>7}"
        f"{'organisms':>11}{'activity':>10}{'occupied':>10}{'contrast':>10}{'mass':>9}"
    )
    print(header)
    print("-" * len(header))
    for patch_count, patch_size, amplitude in grid:
        result = trial(
            args.size, args.steps, patch_count, patch_size, amplitude, 0.45, 900, 25
        )
        print(
            f"{patch_count:>8}{patch_size:>6}{amplitude:>6.2f}"
            f"{result['steps_per_second']:>7.1f}{int(result['organisms']):>11}"
            f"{result['activity']:>10.5f}{result['occupied']:>10.3f}"
            f"{result['contrast']:>10.3f}{result['mass']:>9.0f}"
        )


if __name__ == "__main__":
    main()
