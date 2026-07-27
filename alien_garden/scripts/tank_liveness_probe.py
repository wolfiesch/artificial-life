"""Find a tank configuration that stays alive and keeps moving.

A randomly sampled Flow-Lenia rule almost always lands in a dead or frozen
regime. This probe scores curated cases on sustained activity, not just
survival, so the live tank starts from parameters that actually animate.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, OptimizedNumpyFlowLenia
from alien_garden.reference_case import ReferenceCase, load_reference_case

CONFIG_ROOT = Path(__file__).resolve().parent.parent / "configs"


def multi_patch_state(
    config: FlowLeniaConfig,
    seed: int,
    patch_size: int,
    amplitude: float,
    centers: tuple[tuple[float, float], ...],
) -> WorldState:
    """Seed several independent matter patches so the tank starts populated."""

    generator = np.random.default_rng(seed)
    fields = np.zeros(
        (config.channels, config.height, config.width), dtype=np.float32
    )
    for center_y, center_x in centers:
        top = int(center_y * config.height) - patch_size // 2
        left = int(center_x * config.width) - patch_size // 2
        patch = generator.uniform(
            0.0, amplitude, size=(config.channels, patch_size, patch_size)
        ).astype(np.float32)
        rows = (np.arange(top, top + patch_size)) % config.height
        columns = (np.arange(left, left + patch_size)) % config.width
        fields[np.ix_(np.arange(config.channels), rows, columns)] += patch
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def score(
    case: ReferenceCase,
    size: int,
    kernel_radius: int,
    steps: int,
    seed: int,
    patch_size: int,
    amplitude: float,
    centers: tuple[tuple[float, float], ...],
) -> dict[str, float]:
    """Run one configuration and report survival, motion, and structure."""

    config = FlowLeniaConfig(
        height=size,
        width=size,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=kernel_radius,
        seed=seed,
    )
    engine = OptimizedNumpyFlowLenia(config=config, rule=case.rule)
    state = multi_patch_state(config, seed, patch_size, amplitude, centers)
    initial_mass = float(state.fields.sum(dtype=np.float64))

    started = time.perf_counter()
    previous = state.fields.copy()
    activities: list[float] = []
    for index in range(steps):
        state = engine.step(state)
        if index >= steps // 2:
            peak = max(float(state.fields.max()), 1e-6)
            activities.append(
                float(np.abs(state.fields - previous).mean(dtype=np.float64) / peak)
            )
        previous = state.fields.copy()
    elapsed = time.perf_counter() - started

    fields = state.fields
    peak = max(float(fields.max()), 1e-6)
    occupied = float(np.mean(fields.sum(axis=0) > 0.05 * peak))
    return {
        "steps_per_second": steps / elapsed,
        "mass_ratio": float(fields.sum(dtype=np.float64)) / max(initial_mass, 1e-9),
        "late_activity": float(np.mean(activities)) if activities else 0.0,
        "occupied_fraction": occupied,
        "peak": peak,
        "contrast": float(fields.std(dtype=np.float64)) / peak,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=192)
    parser.add_argument("--steps", type=int, default=400)
    args = parser.parse_args()

    grid_centers = (
        (0.30, 0.30),
        (0.30, 0.70),
        (0.50, 0.50),
        (0.70, 0.30),
        (0.70, 0.70),
    )
    trials = [
        ("giant_modular_world_v0.1.json", 24, 44, 0.40, grid_centers),
        ("giant_modular_world_v0.1.json", 32, 44, 0.40, grid_centers),
        ("giant_modular_world_v0.1.json", 18, 34, 0.50, grid_centers),
        ("reference_world.json", 13, 40, 0.45, ((0.5, 0.5),)),
        ("reference_world.json", 13, 30, 0.45, grid_centers),
        ("reference_world.json", 20, 44, 0.45, grid_centers),
    ]

    header = (
        f"{'case':<34}{'krad':>5}{'patch':>6}{'sps':>8}"
        f"{'mass':>8}{'activity':>10}{'occupied':>10}{'contrast':>10}"
    )
    print(header)
    print("-" * len(header))
    for name, kernel_radius, patch_size, amplitude, centers in trials:
        case = load_reference_case(CONFIG_ROOT / name)
        result = score(
            case,
            args.size,
            kernel_radius,
            args.steps,
            seed=20260726,
            patch_size=patch_size,
            amplitude=amplitude,
            centers=centers,
        )
        print(
            f"{name[:32]:<34}{kernel_radius:>5}{patch_size:>6}"
            f"{result['steps_per_second']:>8.1f}{result['mass_ratio']:>8.3f}"
            f"{result['late_activity']:>10.5f}{result['occupied_fraction']:>10.3f}"
            f"{result['contrast']:>10.3f}"
        )


if __name__ == "__main__":
    main()
