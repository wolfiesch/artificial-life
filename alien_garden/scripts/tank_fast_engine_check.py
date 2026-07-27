"""Verify the search engine matches the pinned engine and measure the speedup.

A faster engine is worthless if it quietly changes the dynamics, so parity is
checked before speed.
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np

from alien_garden.flow_lenia import OptimizedNumpyFlowLenia, seeded_patch_state
from alien_garden.reference_case import load_reference_case
from alien_garden.search.fast_engine import (
    FastFlowLenia,
    live_transport_offsets,
    parity_report,
)

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument("--steps", type=int, default=128)
    arguments = parser.parse_args()

    case = load_reference_case(CONFIG_ROOT / arguments.case)
    config = case.config
    initial = seeded_patch_state(config, patch_size=40, amplitude=0.45)

    low, high = live_transport_offsets(case.rule.temperature)
    pinned_radius = int(np.ceil(case.rule.temperature + 0.5))
    pinned = 2 * pinned_radius + 1
    live = high - low + 1
    print(
        f"temperature {case.rule.temperature}: pinned sweeps {pinned}x{pinned}"
        f"={pinned**2} offsets, live sweeps {live}x{live}={live**2}"
        f"  ({pinned**2 / live**2:.2f}x fewer)"
    )

    report = parity_report(config, case.rule, initial, arguments.steps)
    print(f"\nparity after {arguments.steps} steps")
    for key, value in report.items():
        print(f"  {key:<16} {value:.3e}")

    slow = OptimizedNumpyFlowLenia(config=config, rule=case.rule)
    fast = FastFlowLenia(config=config, rule=case.rule)

    # Both engines must time the same warm state, otherwise the first one pays
    # cold-cache cost and the second inherits a warmed one.
    warm = initial
    for _ in range(24):
        warm = slow.step(warm)

    timings: dict[str, float] = {}
    for engine, label in ((slow, "pinned"), (fast, "search"), (slow, "pinned"), (fast, "search")):
        engine.step(warm)
        started = time.perf_counter()
        for _ in range(arguments.steps):
            engine.step(warm)
        elapsed = (time.perf_counter() - started) / arguments.steps
        timings[label] = min(timings.get(label, math.inf), elapsed)

    print()
    for label, elapsed in timings.items():
        print(
            f"{label:>8}: {elapsed * 1000:6.2f} ms/step "
            f"({1.0 / elapsed:6.1f} steps/s)"
        )
    print(f"\nspeedup {timings['pinned'] / timings['search']:.2f}x")

    slow_mass = float(slow.step(initial).fields.sum(dtype=np.float64))
    fast_mass = float(fast.step(initial).fields.sum(dtype=np.float64))
    initial_mass = float(initial.fields.sum(dtype=np.float64))
    print(
        f"mass conservation after one step: pinned {slow_mass / initial_mass:.12f}, "
        f"search {fast_mass / initial_mass:.12f}"
    )


if __name__ == "__main__":
    main()
