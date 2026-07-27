"""Test whether a drifting environment keeps a conserved world in motion.

Flow-Lenia conserves mass exactly, so a fixed rule always relaxes to a static
attractor. A tank that must stay interesting for weeks therefore needs a
non-stationary environment. This probe compares a static control against
seasonal rule drift, nutrient turnover, and both combined.
"""

from __future__ import annotations

import argparse
import math
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule, OptimizedNumpyFlowLenia
from alien_garden.reference_case import load_reference_case

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"


def seasoned_rule(base: FlowLeniaRule, phase: float, depth: float) -> FlowLeniaRule:
    """Return the base rule nudged along a slow cyclic environmental phase."""

    kernels = []
    for index, spec in enumerate(base.kernels):
        offset = 2.0 * math.pi * index / max(1, len(base.kernels))
        swing = math.sin(phase + offset)
        kernels.append(
            replace(
                spec,
                growth_center=float(
                    np.clip(spec.growth_center * (1.0 + depth * swing), 0.05, 0.45)
                ),
                growth_width=float(
                    np.clip(
                        spec.growth_width * (1.0 + depth * 0.6 * math.cos(phase + offset)),
                        0.02,
                        0.20,
                    )
                ),
            )
        )
    return replace(
        base,
        kernels=tuple(kernels),
        temperature=float(
            np.clip(base.temperature * (1.0 + depth * 0.5 * math.sin(phase)), 0.2, 1.4)
        ),
    )


def turnover(
    state: WorldState,
    generator: np.random.Generator,
    inflow: float,
    drain: float,
) -> WorldState:
    """Add a soft nutrient plume and drain a proportional share of matter."""

    channels, height, width = state.fields.shape
    fields = state.fields * np.float32(1.0 - drain)
    center_y = generator.uniform(0.0, height)
    center_x = generator.uniform(0.0, width)
    radius = min(height, width) * 0.10
    rows = np.arange(height, dtype=np.float32)[:, None]
    columns = np.arange(width, dtype=np.float32)[None, :]
    delta_y = np.minimum(np.abs(rows - center_y), height - np.abs(rows - center_y))
    delta_x = np.minimum(np.abs(columns - center_x), width - np.abs(columns - center_x))
    plume = np.exp(-(delta_y**2 + delta_x**2) / (2.0 * radius**2)).astype(np.float32)
    channel = int(generator.integers(0, channels))
    fields[channel] += plume * np.float32(inflow)
    return WorldState(step=state.step, fields=np.ascontiguousarray(fields))


def seed_patches(config: FlowLeniaConfig, seed: int, patch: int, amplitude: float) -> WorldState:
    generator = np.random.default_rng(seed)
    fields = np.zeros((config.channels, config.height, config.width), dtype=np.float32)
    for center_y, center_x in ((0.3, 0.3), (0.3, 0.7), (0.5, 0.5), (0.7, 0.3), (0.7, 0.7)):
        top = int(center_y * config.height) - patch // 2
        left = int(center_x * config.width) - patch // 2
        block = generator.uniform(0.0, amplitude, size=(config.channels, patch, patch))
        rows = np.arange(top, top + patch) % config.height
        columns = np.arange(left, left + patch) % config.width
        fields[np.ix_(np.arange(config.channels), rows, columns)] += block.astype(np.float32)
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def run(
    label: str,
    size: int,
    steps: int,
    season_period: int,
    season_depth: float,
    inflow: float,
    drain: float,
    rebuild_every: int,
) -> None:
    case = load_reference_case(CONFIG_ROOT / "giant_modular_world_v0.1.json")
    config = FlowLeniaConfig(
        height=size, width=size, channels=3, time_step=0.2, kernel_radius=24, seed=20260726
    )
    generator = np.random.default_rng(7)
    engine = OptimizedNumpyFlowLenia(config=config, rule=case.rule)
    state = seed_patches(config, 20260726, 44, 0.40)

    previous = state.fields.copy()
    activities: list[float] = []
    masses: list[float] = []
    started = time.perf_counter()
    for index in range(steps):
        if season_depth > 0.0 and index % rebuild_every == 0:
            phase = 2.0 * math.pi * index / season_period
            engine = OptimizedNumpyFlowLenia(
                config=config, rule=seasoned_rule(case.rule, phase, season_depth)
            )
        state = engine.step(state)
        if inflow > 0.0 and index % 40 == 0:
            state = turnover(state, generator, inflow, drain)
        if index >= steps // 2:
            peak = max(float(state.fields.max()), 1e-6)
            activities.append(float(np.abs(state.fields - previous).mean(dtype=np.float64) / peak))
            masses.append(float(state.fields.sum(dtype=np.float64)))
        previous = state.fields.copy()
    elapsed = time.perf_counter() - started

    peak = max(float(state.fields.max()), 1e-6)
    print(
        f"{label:<34}{steps / elapsed:>8.1f}"
        f"{float(np.mean(activities)):>12.5f}"
        f"{float(np.mean(masses)):>11.0f}"
        f"{float(np.std(masses) / max(np.mean(masses), 1e-9)):>10.3f}"
        f"{float(np.mean(state.fields.sum(axis=0) > 0.05 * peak)):>10.3f}"
        f"{float(state.fields.std(dtype=np.float64)) / peak:>10.3f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=192)
    parser.add_argument("--steps", type=int, default=600)
    args = parser.parse_args()

    header = (
        f"{'condition':<34}{'sps':>8}{'activity':>12}"
        f"{'mass':>11}{'mass_cv':>10}{'occupied':>10}{'contrast':>10}"
    )
    print(header)
    print("-" * len(header))
    run("static control", args.size, args.steps, 1, 0.0, 0.0, 0.0, 10**9)
    run("seasons .35 + light turnover", args.size, args.steps, 900, 0.35, 0.12, 0.020, 25)
    run("seasons .35 + drain-heavy", args.size, args.steps, 900, 0.35, 0.12, 0.035, 25)
    run("seasons .55 + drain-heavy", args.size, args.steps, 900, 0.55, 0.12, 0.035, 25)
    run("seasons .55 + sparse strong", args.size, args.steps, 900, 0.55, 0.30, 0.055, 25)


if __name__ == "__main__":
    main()
