"""Where does a 512x512 step actually spend its time?

Two earlier optimization guesses were wrong, so this measures the inside of the
step rather than reasoning about it. Transport is broken into its constituent
array operations because it dominates and the interesting question is which part
of it dominates.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np

from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.lineage import LineageObservationSpec, segment_components
from alien_garden.reference_case import load_reference_case
from alien_garden.search.fast_engine import FastFlowLenia, live_transport_offsets
from alien_garden.search.stock import read_stock, stock_rule, stocked_state

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"


def bench(label: str, function, repeats: int, total: float | None = None) -> float:
    function()
    started = time.perf_counter()
    for _ in range(repeats):
        function()
    elapsed = (time.perf_counter() - started) / repeats * 1000.0
    share = f"{elapsed / total * 100:5.1f}%" if total else "      "
    print(f"  {label:<40}{elapsed:8.2f} ms {share}")
    return elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--repeats", type=int, default=8)
    arguments = parser.parse_args()

    entries = read_stock(CONFIG_ROOT / "tank_stock_v1_large.json")
    case = load_reference_case(CONFIG_ROOT / "reference_world.json")
    config = FlowLeniaConfig(
        height=arguments.size,
        width=arguments.size,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    engine = FastFlowLenia(config=config, rule=stock_rule(entries))
    state = stocked_state(entries, config, 101)
    for _ in range(30):
        state = engine.step(state)

    fields = state.fields.astype(np.float64)
    velocity = engine.flow(fields)
    repeats = arguments.repeats

    print(f"grid {arguments.size}x{arguments.size}x{config.channels}, "
          f"{len(case.rule.kernels)} kernels")
    print("\ntop level")
    total = bench("full step", lambda: engine.step(state), repeats)
    bench("  affinity", lambda: engine.affinity(fields), repeats, total)
    bench("  flow (includes affinity)", lambda: engine.flow(fields), repeats, total)
    bench("  transport", lambda: engine.transport(fields, velocity), repeats, total)

    print("\ninside transport")
    channels, height, width = fields.shape
    time_step = config.time_step
    temperature = engine.rule.temperature
    square_area = (2.0 * temperature) ** 2
    source_y, source_x = engine._source_coordinates
    target_y = source_y[None, :, :] + time_step * velocity[:, 0]
    target_x = source_x[None, :, :] + time_step * velocity[:, 1]
    base_y = np.floor(target_y).astype(np.int64)
    base_x = np.floor(target_x).astype(np.int64)
    low, high = live_transport_offsets(temperature)
    cell_count = height * width
    channel_base = np.arange(channels, dtype=np.int64)[:, None, None] * cell_count

    bench(
        "targets and floors",
        lambda: np.floor(source_y[None, :, :] + time_step * velocity[:, 0]).astype(
            np.int64
        ),
        repeats,
        total,
    )
    overlap = np.maximum(
        0.0,
        np.minimum(target_y + temperature, base_y + 0.5)
        - np.maximum(target_y - temperature, base_y - 0.5),
    )
    bench(
        "one overlap array (x16 per step)",
        lambda: np.maximum(
            0.0,
            np.minimum(target_x + temperature, base_x + 0.5)
            - np.maximum(target_x - temperature, base_x - 0.5),
        ),
        repeats,
        total,
    )
    bench(
        "one weights product (x16 per step)",
        lambda: fields * overlap * overlap / square_area,
        repeats,
        total,
    )
    bench(
        "one modulo index build (x16 per step)",
        lambda: (channel_base + (base_y % height) * width + base_x % width).ravel(),
        repeats,
        total,
    )
    flat = (channel_base + (base_y % height) * width + base_x % width).ravel()
    weights = (fields * overlap * overlap / square_area).ravel()
    bench(
        "one bincount (x16 per step)",
        lambda: np.bincount(flat, weights=weights, minlength=channels * cell_count),
        repeats,
        total,
    )

    print("\nper-publish and per-observation costs")
    bench("quantile over whole grid", lambda: np.quantile(state.fields, 0.999), repeats, total)
    living = state.fields[state.fields > 0.02 * state.fields.max()]
    bench("quantile over living cells", lambda: np.quantile(living, 0.995), repeats, total)
    run_id = "0" * 64
    spec = LineageObservationSpec()
    bench(
        "segment_components (every 60 steps)",
        lambda: segment_components(state, run_id, spec),
        max(2, repeats // 4),
        total,
    )


if __name__ == "__main__":
    main()
