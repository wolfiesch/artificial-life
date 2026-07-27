"""Ask whether Flow-Lenia gliders are reachable from the reference rule.

Re-scoring the archive showed the stillness is real, not a measurement artifact:
maximum travel across all 24 retained candidates is 0.3 cells over 512 steps. So
the next sprint has to widen what the search can change, not only how it scores.

This spike tests the two cheapest levers before that sprint commits:

* asymmetric initial conditions, since a radially symmetric seed tends to settle
  into a radially symmetric and therefore non-translating attractor;
* kernel-parameter mutation, which the default expedition never varied. It moved
  only three scalars and left every kernel fixed.

Travel is measured as unwrapped centroid path length over dense checkpoints, and
a candidate only counts if it is still alive and localized at the horizon.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import replace
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule, OptimizedNumpyFlowLenia
from alien_garden.reference_case import load_reference_case

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"
SAMPLE_EVERY = 32


def centroid(density: np.ndarray) -> tuple[float, float]:
    total = float(density.sum())
    if total <= 0.0:
        return 0.0, 0.0
    weights = density / total
    rows = weights.sum(axis=1)
    columns = weights.sum(axis=0)
    row_phase = np.exp(2j * np.pi * np.arange(density.shape[0]) / density.shape[0])
    column_phase = np.exp(2j * np.pi * np.arange(density.shape[1]) / density.shape[1])
    return (
        float(np.angle(np.sum(rows * row_phase)) / (2.0 * np.pi) % 1.0),
        float(np.angle(np.sum(columns * column_phase)) / (2.0 * np.pi) % 1.0),
    )


def wrapped(a: tuple[float, float], b: tuple[float, float]) -> float:
    offsets = [
        min(abs(x - y), 1.0 - abs(x - y)) for x, y in zip(a, b, strict=True)
    ]
    return math.hypot(*offsets)


def seed_state(
    config: FlowLeniaConfig, seed: int, size: int, amplitude: float, asymmetric: bool
) -> WorldState:
    """Seed one patch, optionally with a strong directional density ramp."""

    generator = np.random.default_rng(seed)
    fields = np.zeros((config.channels, config.height, config.width), dtype=np.float32)
    patch = generator.uniform(0.0, amplitude, size=(config.channels, size, size))
    if asymmetric:
        ramp = np.linspace(0.15, 1.0, size, dtype=np.float64)[None, None, :]
        patch = patch * ramp
        patch[0] = patch[0] * np.linspace(1.0, 0.3, size, dtype=np.float64)[:, None]
    top = config.height // 2 - size // 2
    left = config.width // 2 - size // 2
    fields[:, top : top + size, left : left + size] = patch.astype(np.float32)
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def mutate(rule: FlowLeniaRule, generator: np.random.Generator, scale: float) -> FlowLeniaRule:
    """Perturb kernel shape and growth parameters, which the search never varied."""

    def jitter(value: float, low: float, high: float) -> float:
        return float(np.clip(value * (1.0 + generator.normal(0.0, scale)), low, high))

    kernels = []
    for spec in rule.kernels:
        kernels.append(
            replace(
                spec,
                radius_scale=jitter(spec.radius_scale, 0.15, 1.0),
                ring_centers=tuple(
                    jitter(value, 0.05, 0.98) for value in spec.ring_centers
                ),
                ring_widths=tuple(
                    jitter(value, 0.02, 0.30) for value in spec.ring_widths
                ),
                ring_weights=tuple(
                    jitter(value, 0.05, 1.0) for value in spec.ring_weights
                ),
                growth_center=jitter(spec.growth_center, 0.05, 0.45),
                growth_width=jitter(spec.growth_width, 0.02, 0.20),
                growth_weight=jitter(spec.growth_weight, 0.05, 1.0),
            )
        )
    return replace(
        rule,
        kernels=tuple(kernels),
        temperature=jitter(rule.temperature, 0.2, 1.4),
        concentration_threshold=jitter(rule.concentration_threshold, 0.5, 1.6),
    )


def evaluate(
    rule: FlowLeniaRule, config: FlowLeniaConfig, state: WorldState, steps: int
) -> dict[str, float]:
    engine = OptimizedNumpyFlowLenia(config=config, rule=rule)
    initial_mass = float(state.fields.sum(dtype=np.float64))
    track = [centroid(state.fields.sum(axis=0).astype(np.float64))]
    for index in range(steps):
        state = engine.step(state)
        if (index + 1) % SAMPLE_EVERY == 0:
            track.append(centroid(state.fields.sum(axis=0).astype(np.float64)))
    density = state.fields.sum(axis=0).astype(np.float64)
    peak = float(density.max(initial=0.0))
    mass = float(state.fields.sum(dtype=np.float64))
    return {
        "path": sum(wrapped(a, b) for a, b in zip(track[:-1], track[1:])),
        "net": wrapped(track[0], track[-1]),
        "mass_ratio": mass / max(initial_mass, 1e-9),
        "occupied": float(np.mean(density > 0.05 * peak)) if peak > 0 else 0.0,
        "peak": peak,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=1024)
    parser.add_argument("--samples", type=int, default=24)
    arguments = parser.parse_args()

    case = load_reference_case(CONFIG_ROOT / "reference_world.json")
    config = case.config
    alive = 0
    results: list[tuple[str, dict[str, float]]] = []

    for label, asymmetric in (("symmetric seed", False), ("asymmetric seed", True)):
        state = seed_state(config, 101, 40, 0.45, asymmetric)
        results.append((f"base rule, {label}", evaluate(case.rule, config, state, arguments.steps)))

    generator = np.random.default_rng(20260726)
    for scale in (0.15, 0.35, 0.60):
        for index in range(arguments.samples):
            rule = mutate(case.rule, generator, scale)
            state = seed_state(config, 2000 + index, 40, 0.45, index % 2 == 1)
            try:
                outcome = evaluate(rule, config, state, arguments.steps)
            except (FloatingPointError, OverflowError, ValueError):
                continue
            if 0.2 < outcome["occupied"] or outcome["peak"] <= 1e-4:
                continue
            alive += 1
            seed_label = "asym" if index % 2 == 1 else "sym"
            results.append((f"mutate {scale:.2f} #{index:02d} {seed_label}", outcome))

    results.sort(key=lambda item: item[1]["path"], reverse=True)
    header = (
        f"{'variant':<28}{'path_cells':>12}{'net_cells':>11}"
        f"{'straight':>10}{'mass':>8}{'occupied':>10}"
    )
    print(header)
    print("-" * len(header))
    for label, outcome in results[:18]:
        straight = outcome["net"] / outcome["path"] if outcome["path"] > 1e-9 else 0.0
        print(
            f"{label:<28}{outcome['path'] * config.height:>12.2f}"
            f"{outcome['net'] * config.height:>11.2f}{straight:>10.3f}"
            f"{outcome['mass_ratio']:>8.3f}{outcome['occupied']:>10.3f}"
        )
    print()
    print(f"localized survivors scored: {alive}")
    movers = [r for _, r in results if r["path"] * config.height > 5.0]
    print(f"variants travelling more than 5 cells: {len(movers)} of {len(results)}")


if __name__ == "__main__":
    main()
