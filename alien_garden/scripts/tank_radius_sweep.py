"""Does a larger kernel radius buy larger, richer bodies, and at what cost?

The rule the tank runs was searched at radius 13, which produces bodies about
thirty cells across on a 288 grid: small, and sparse enough that the frame reads
as mostly water. Radius sets the interaction range and therefore body scale.

Cost should be flat, because the kernel is built as a full-grid array and
transformed once at construction, so per-step work is the transform of the world
and not of the kernel. That is worth confirming rather than assuming, because it
decides whether this lever is free.

Survival is the real question. The rule was searched at one radius and there is
no guarantee its bodies hold together at another.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np

from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.lineage import segment_components
from alien_garden.search.forms import VISUAL_SPEC, describe_components, robust_state
from alien_garden.search.native_engine import best_available
from alien_garden.search.stock import read_stock, stock_rule, stocked_state

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"
RUN_ID = "0" * 64


def trial(size: int, radius: int, steps: int, stock_name: str) -> dict[str, float]:
    entries = read_stock(CONFIG_ROOT / stock_name)
    config = FlowLeniaConfig(
        height=size, width=size, channels=2, kernel_radius=radius, seed=101
    )
    engine = best_available(config, stock_rule(entries))
    state = stocked_state(entries, config, 101)
    initial_mass = float(state.fields.sum(dtype=np.float64))

    started = time.perf_counter()
    for _ in range(steps):
        state = engine.step(state)
    elapsed = (time.perf_counter() - started) / steps

    capped = robust_state(state)
    components = segment_components(capped, RUN_ID, VISUAL_SPEC)
    mass = float(state.fields.sum(dtype=np.float64))
    density = state.fields.sum(axis=0)
    peak = max(float(density.max()), 1e-9)
    occupied = float(np.mean(density > 0.05 * peak))
    areas = [int(np.count_nonzero(c.mask)) for c in components]

    # `describe_form` answers "what shape is this world's creature?" and returns
    # the dead form above eight parts, because in a single-body probe that many
    # pieces means the body fragmented. A stocked tank holding nine bodies is
    # working, not dead, so the per-body descriptor is the honest one here.
    forms = describe_components(state, run_id=RUN_ID, spec=VISUAL_SPEC)
    anisotropy = float(np.median([f.anisotropy for f in forms])) if forms else 0.0
    compactness = float(np.median([f.compactness for f in forms])) if forms else 0.0
    parts = float(np.median([f.parts for f in forms])) if forms else 0.0

    return {
        "ms": elapsed * 1000.0,
        "bodies": float(len(components)),
        "median_area": float(np.median(areas)) if areas else 0.0,
        "largest_area": float(max(areas)) if areas else 0.0,
        "occupied": occupied,
        "mass_ratio": mass / max(initial_mass, 1e-9),
        "anisotropy": anisotropy,
        "compactness": compactness,
        "parts": parts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=600)
    parser.add_argument("--stock", default="tank_stock_forms_v1.json")
    parser.add_argument("--sizes", type=int, nargs="+", default=[288, 512])
    parser.add_argument("--radii", type=int, nargs="+", default=[13, 18, 24, 32])
    arguments = parser.parse_args()

    header = (
        f"{'grid':>6}{'radius':>8}{'ms/step':>9}{'bodies':>8}{'median':>8}"
        f"{'largest':>9}{'occupied':>10}{'mass':>7}{'aniso':>7}{'compact':>9}"
    )
    for size in arguments.sizes:
        print(f"\n{size}x{size}, 2 channels, {arguments.steps} steps")
        print(header)
        print("-" * len(header))
        for radius in arguments.radii:
            try:
                r = trial(size, radius, arguments.steps, arguments.stock)
            except Exception as error:  # noqa: BLE001 - report and continue
                print(f"{size:>6}{radius:>8}   failed: {type(error).__name__}: {error}")
                continue
            print(
                f"{size:>6}{radius:>8}{r['ms']:>9.1f}{int(r['bodies']):>8}"
                f"{int(r['median_area']):>8}{int(r['largest_area']):>9}"
                f"{r['occupied']:>10.3f}{r['mass_ratio']:>7.3f}"
                f"{r['anisotropy']:>7.2f}{r['compactness']:>9.2f}"
            )


if __name__ == "__main__":
    main()
