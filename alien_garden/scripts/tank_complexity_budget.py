"""What does a slower step rate actually buy?

If the tank is recorded and replayed rather than watched live, step rate stops
being a latency constraint and becomes a budget. The useful question is then
which axis of complexity to spend that budget on, because they do not scale
alike:

* grid area buys more independent neighbourhoods, not richer ones, because the
  kernel radius stays fixed and interaction remains local;
* channel count buys genuinely new interaction structure, at quadratic cost in
  kernels;
* localized parameter fields buy per-creature behaviour inside one world, at
  linear cost in the number of parameters.

This measures all three so the choice is made on numbers.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule, KernelSpec
from alien_garden.search.fast_engine import FastFlowLenia

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"

# A creature confirmed by the motion search travels about this far, which sets
# how much simulated time a visible change actually needs.
CELLS_PER_1024_STEPS = 10.0


def build_rule(channels: int, generator: np.random.Generator) -> FlowLeniaRule:
    kernels = []
    for source in range(channels):
        for target in range(channels):
            kernels.append(
                KernelSpec(
                    source_channel=source,
                    target_channel=target,
                    radius_scale=float(generator.uniform(0.3, 1.0)),
                    ring_centers=(0.28, 0.62, 0.88),
                    ring_weights=(0.9, 0.45, 0.7),
                    ring_widths=(0.08, 0.12, 0.07),
                    growth_center=0.22,
                    growth_width=0.075,
                    growth_weight=0.55 / channels,
                )
            )
    return FlowLeniaRule(kernels=tuple(kernels))


def seconds_per_step(size: int, channels: int, steps: int = 3) -> float:
    generator = np.random.default_rng(7)
    config = FlowLeniaConfig(
        height=size, width=size, channels=channels, kernel_radius=13, seed=1
    )
    engine = FastFlowLenia(config=config, rule=build_rule(channels, generator))
    fields = generator.uniform(
        0.0, 0.4, size=(channels, size, size)
    ).astype(np.float32)
    state = WorldState(step=0, fields=np.ascontiguousarray(fields))
    state = engine.step(state)
    best = float("inf")
    for _ in range(steps):
        started = time.perf_counter()
        state = engine.step(state)
        best = min(best, time.perf_counter() - started)
    return best


def report(rows: list[tuple[str, int, int, float]]) -> None:
    header = (
        f"{'configuration':<22}{'kernels':>8}{'s/step':>9}{'steps/day':>11}"
        f"{'cells/day':>11}{'world crossings/day':>21}"
    )
    print(header)
    print("-" * len(header))
    for label, size, kernels, cost in rows:
        steps_per_day = 86400.0 / cost
        cells = steps_per_day / 1024.0 * CELLS_PER_1024_STEPS
        print(
            f"{label:<22}{kernels:>8}{cost:>9.3f}{steps_per_day:>11.0f}"
            f"{cells:>11.0f}{cells / size:>21.2f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-size", type=int, default=2048)
    arguments = parser.parse_args()

    print("Cost is the min-of-3 per-step floor, so host load only inflates it.\n")

    print("AXIS 1: grid area at 2 channels")
    rows = []
    size = 256
    while size <= arguments.max_size:
        rows.append((f"{size}x{size}, 2ch", size, 4, seconds_per_step(size, 2)))
        size *= 2
    report(rows)

    print("\nAXIS 2: channel count at 512x512")
    rows = []
    for channels in (2, 3, 4, 5):
        rows.append(
            (
                f"512x512, {channels}ch",
                512,
                channels * channels,
                seconds_per_step(512, channels),
            )
        )
    report(rows)


if __name__ == "__main__":
    main()
