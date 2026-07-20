"""Measure bounded Flow-Lenia reference-engine step time at one grid size."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import time
from pathlib import Path

import numpy as np

from alien_garden import (
    FlowLeniaConfig,
    ReferenceFlowLenia,
    load_reference_case,
    seeded_patch_state,
)


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, choices=(128, 256, 512), required=True)
    parser.add_argument("--steps", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument(
        "--case",
        type=Path,
        default=project_root / "configs" / "reference_world.json",
    )
    arguments = parser.parse_args()
    if arguments.steps < 1 or arguments.warmup < 0:
        parser.error("steps must be positive and warmup must be non-negative")

    case = load_reference_case(arguments.case)
    config = FlowLeniaConfig(
        height=arguments.size,
        width=arguments.size,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    initialization_started = time.perf_counter()
    engine = ReferenceFlowLenia(config, case.rule)
    state = seeded_patch_state(
        config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    initialization_seconds = time.perf_counter() - initialization_started
    initial_mass = state.channel_mass
    for _ in range(arguments.warmup):
        state = engine.step(state)

    durations = []
    for _ in range(arguments.steps):
        started = time.perf_counter()
        state = engine.step(state)
        durations.append(time.perf_counter() - started)

    mass_error = max(
        abs(current - initial)
        for current, initial in zip(state.channel_mass, initial_mass, strict=True)
    )
    payload = {
        "benchmark_schema": "alien-garden-reference-benchmark-v0.1",
        "backend": "numpy_reference",
        "grid": [arguments.size, arguments.size],
        "channels": config.channels,
        "kernels": len(case.rule.kernels),
        "warmup_steps": arguments.warmup,
        "measured_steps": arguments.steps,
        "initialization_seconds": initialization_seconds,
        "step_milliseconds": {
            "median": statistics.median(durations) * 1000.0,
            "mean": statistics.mean(durations) * 1000.0,
            "minimum": min(durations) * 1000.0,
            "maximum": max(durations) * 1000.0,
        },
        "largest_channel_mass_error": mass_error,
        "environment": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "hardware_model": _sysctl("hw.model"),
            "processor": _sysctl("machdep.cpu.brand_string"),
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
        },
    }
    print(json.dumps(payload, separators=(",", ":")))
    return 0


def _sysctl(name: str) -> str | None:
    if platform.system() != "Darwin":
        return None
    result = subprocess.run(
        ["sysctl", "-n", name],
        check=False,
        capture_output=True,
        text=True,
    )
    value = result.stdout.strip()
    return value or None


if __name__ == "__main__":
    raise SystemExit(main())
