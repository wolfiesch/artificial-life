"""At what density does a tank stop holding distinguishable bodies?

A 288 tank left running for 56,000 steps reached density 0.1425 and segmented
into *nothing*: one connected mass, no bodies, no inhabitants, a texture rather
than a creature tank. 0.1425 is exactly `0.95 * mass_ceiling_density`, which is
where `_inject_bloom` caps itself.

Flow-Lenia conserves mass, so a world cannot drift there on its own. Stewardship
walks it there: every long calm injects `bloom_density * cells` of new matter,
and the only removal path triggers above the ceiling that blooms stop short of.
Mass therefore only ever rises, and a full world merges its bodies, which lowers
activity, which injects more.

The ceiling was chosen as a plausible bound rather than measured. Because mass is
conserved, density cannot be swept by running one world for longer; it has to be
set at seeding. This scales the stocked seeding to a target density, runs each
world to steady state, and counts what survives as a separate body.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.lineage import segment_components
from alien_garden.search.forms import VISUAL_SPEC, robust_state
from alien_garden.search.native_engine import best_available
from alien_garden.search.stock import read_stock, stock_rule, stocked_state

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"
RUN_ID = "0" * 64


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=288)
    parser.add_argument("--radius", type=int, default=13)
    parser.add_argument("--steps", type=int, default=3000)
    parser.add_argument("--stock", default="tank_stock_forms_v1.json")
    parser.add_argument(
        "--densities",
        type=float,
        nargs="+",
        default=[0.01, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.1425],
    )
    arguments = parser.parse_args()

    entries = read_stock(CONFIG_ROOT / arguments.stock)
    config = FlowLeniaConfig(
        height=arguments.size,
        width=arguments.size,
        channels=2,
        kernel_radius=arguments.radius,
        seed=101,
    )
    rule = stock_rule(entries)
    cells = float(config.channels * config.height * config.width)

    print(f"{arguments.size}x{arguments.size}, radius {arguments.radius}, {arguments.steps} steps")
    print(f"{'seeded':>9}{'settled':>9}{'peak':>8}{'bodies':>8}{'median':>9}{'largest':>9}")
    print("-" * 52)

    highest_live = 0.0
    lowest_dead = None
    for target in arguments.densities:
        seed_state = stocked_state(entries, config, 101)
        seeded = float(seed_state.fields.sum(dtype=np.float64)) / cells
        scale = np.float32(target / max(seeded, 1e-12))
        state = WorldState(
            step=0, fields=np.ascontiguousarray(seed_state.fields * scale)
        )
        engine = best_available(config, rule)
        for _ in range(arguments.steps):
            state = engine.step(state)

        settled = float(state.fields.sum(dtype=np.float64)) / cells
        peak = float(state.fields.sum(axis=0).max())
        components = segment_components(robust_state(state), RUN_ID, VISUAL_SPEC)
        areas = [int(np.count_nonzero(c.mask)) for c in components]
        median = int(np.median(areas)) if areas else 0
        largest = max(areas) if areas else 0
        print(
            f"{target:>9.4f}{settled:>9.4f}{peak:>8.2f}{len(components):>8}"
            f"{median:>9}{largest:>9}"
        )
        if len(components) >= 2:
            highest_live = max(highest_live, target)
        elif lowest_dead is None or target < lowest_dead:
            lowest_dead = target

    print()
    print(f"highest density still showing separate bodies: {highest_live:.4f}")
    if lowest_dead is not None:
        print(f"lowest density showing none:                   {lowest_dead:.4f}")
    print("configured ceiling 0.1500, blooms cap at 0.1425")


if __name__ == "__main__":
    main()
