"""Run a bounded Flow-Lenia backend timing for use with hyperfine."""

from __future__ import annotations

import argparse
from pathlib import Path

from alien_garden import load_reference_case
from alien_garden.flow_lenia import (
    FlowLeniaConfig,
    OptimizedNumpyFlowLenia,
    ReferenceFlowLenia,
    seeded_patch_state,
)

PROJECT = Path(__file__).parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", choices=("reference", "optimized"))
    parser.add_argument("--size", type=int, default=128)
    parser.add_argument("--steps", type=int, default=100)
    arguments = parser.parse_args()
    if arguments.size < 16 or arguments.steps < 1:
        parser.error("size must be at least 16 and steps must be positive")

    case = load_reference_case(PROJECT / "configs/reference_world.json")
    config = FlowLeniaConfig(
        height=arguments.size,
        width=arguments.size,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    engine_type = (
        ReferenceFlowLenia
        if arguments.backend == "reference"
        else OptimizedNumpyFlowLenia
    )
    engine = engine_type(config, case.rule)
    state = seeded_patch_state(
        config,
        patch_size=min(case.patch_size, arguments.size),
        amplitude=case.initial_amplitude,
    )
    engine.run(state, arguments.steps)


if __name__ == "__main__":
    main()
