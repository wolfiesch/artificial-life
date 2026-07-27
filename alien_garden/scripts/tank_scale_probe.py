"""How large can the live tank get before it stops being live?

Two ceilings matter and they are different: simulation throughput on the CPU,
and the bytes each published frame costs every viewer. A tank can be big and
slow, or fast and small, and the useful question is where both stay acceptable.
"""

from __future__ import annotations

import argparse
import gzip
import time
from pathlib import Path

import numpy as np

from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.reference_case import load_reference_case
from alien_garden.search.fast_engine import FastFlowLenia
from alien_garden.search.stock import read_stock, stock_rule, stocked_state

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"


def probe(size: int, publish_fps: float, steps: int = 12) -> dict[str, float]:
    entries = read_stock(CONFIG_ROOT / "tank_stock_v1.json")
    case = load_reference_case(CONFIG_ROOT / "reference_world.json")
    config = FlowLeniaConfig(
        height=size,
        width=size,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    engine = FastFlowLenia(config=config, rule=stock_rule(entries))
    state = stocked_state(entries, config, 101)

    state = engine.step(state)
    started = time.perf_counter()
    for _ in range(steps):
        state = engine.step(state)
    elapsed = (time.perf_counter() - started) / steps

    peak = max(float(np.quantile(state.fields, 0.999)), 1e-6)
    payload = (
        np.rint(np.clip(state.fields / peak, 0.0, 1.0) * 255.0)
        .astype(np.uint8)
        .tobytes()
    )
    compressed = gzip.compress(payload, 6)
    raw_kb = len(payload) / 1024.0
    gzip_kb = len(compressed) / 1024.0
    return {
        "steps_per_second": 1.0 / elapsed,
        "raw_kb": raw_kb,
        "gzip_kb": gzip_kb,
        "ratio": raw_kb / gzip_kb,
        "raw_mbit": raw_kb * 8 * publish_fps / 1024.0,
        "gzip_mbit": gzip_kb * 8 * publish_fps / 1024.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-fps", type=float, default=6.0)
    arguments = parser.parse_args()

    header = (
        f"{'grid':>10}{'steps/s':>9}{'frame_kb':>10}{'gzip_kb':>9}"
        f"{'ratio':>7}{'raw_mbit':>10}{'gzip_mbit':>11}"
    )
    print(f"publish rate {arguments.publish_fps} fps, 2 channels, uint8")
    print(header)
    print("-" * len(header))
    for size in (256, 320, 384, 448, 512, 640):
        result = probe(size, arguments.publish_fps)
        print(
            f"{size:>5}x{size:<4}{result['steps_per_second']:>9.1f}"
            f"{result['raw_kb']:>10.0f}{result['gzip_kb']:>9.0f}"
            f"{result['ratio']:>7.2f}{result['raw_mbit']:>10.2f}"
            f"{result['gzip_mbit']:>11.2f}"
        )


if __name__ == "__main__":
    main()
