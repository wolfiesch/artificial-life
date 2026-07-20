"""Reproducible end-to-end scaling benchmark for reaction-diffusion worlds."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from amst.reaction_diffusion import CONDITIONS, run_reaction_diffusion
from amst.reaction_diffusion import EVENT_DTYPE, _initial_fields, _quantize, _render

INTERACTIVE_TARGET_STEPS_PER_SECOND = 30.0
METAL_MIN_SPEEDUP = 1.25


def mps_end_to_end(size: int, steps: int, seed: int) -> tuple[int, int, int]:
    """Prototype Metal path including trajectory preservation and CPU publication."""

    import torch

    def laplacian(field):
        axial = (
            torch.roll(field, 1, 0)
            + torch.roll(field, -1, 0)
            + torch.roll(field, 1, 1)
            + torch.roll(field, -1, 1)
        )
        diagonal = (
            torch.roll(torch.roll(field, 1, 0), 1, 1)
            + torch.roll(torch.roll(field, 1, 0), -1, 1)
            + torch.roll(torch.roll(field, -1, 0), 1, 1)
            + torch.roll(torch.roll(field, -1, 0), -1, 1)
        )
        return 0.2 * axial + 0.05 * diagonal - field

    condition = CONDITIONS[0]
    u_numpy, v_numpy = _initial_fields(size, seed)
    u = torch.from_numpy(u_numpy).to("mps")
    v = torch.from_numpy(v_numpy).to("mps")
    snapshots = [v.clone()]
    event_values = [(v.mean(), v.var(correction=0), torch.zeros((), device="mps"))]
    with torch.no_grad():
        for _ in range(1, steps):
            reaction = u * v * v
            next_u = (
                u
                + 0.16 * laplacian(u)
                - reaction
                + condition.feed_rate * (1 - u)
            )
            next_v = (
                v
                + 0.08 * laplacian(v)
                + reaction
                - (condition.feed_rate + condition.kill_rate) * v
            )
            u = torch.clamp(next_u, 0.0, 1.0)
            next_v = torch.clamp(next_v, 0.0, 1.0)
            change = torch.mean(torch.abs(next_v - v))
            v = next_v
            snapshots.append(v.clone())
            event_values.append((v.mean(), v.var(correction=0), change))
        state_values = torch.stack(snapshots).cpu().numpy()
        torch.stack([torch.stack(item) for item in event_values]).cpu().numpy()
    states = _quantize(state_values)
    sample_steps = tuple(int(value) for value in np.linspace(0, steps - 1, min(16, steps)))
    frames = _render(states, sample_steps)
    return states.nbytes, frames.nbytes, steps * EVENT_DTYPE.itemsize


def execute(device: str, size: int, steps: int, seed: int) -> tuple[int, int, int]:
    if device == "mps":
        return mps_end_to_end(size, steps, seed)
    trajectory = run_reaction_diffusion(
        CONDITIONS[0],
        seed,
        size=size,
        steps=steps,
    )
    return (
        trajectory.states.nbytes,
        0 if trajectory.frames is None else trajectory.frames.nbytes,
        0 if trajectory.events is None else trajectory.events.nbytes,
    )


def benchmark(device: str, size: int, steps: int, repeats: int) -> dict[str, Any]:
    execute(device, size, min(8, steps), 7)
    runtimes = []
    state_bytes = 0
    frame_bytes = 0
    event_bytes = 0
    for repeat in range(repeats):
        start = time.perf_counter()
        state_bytes, frame_bytes, event_bytes = execute(
            device,
            size,
            steps,
            101 + repeat * 101,
        )
        runtimes.append(time.perf_counter() - start)
    median = statistics.median(runtimes)
    return {
        "requested_device": device,
        "selected_device": device,
        "size": size,
        "steps": steps,
        "repeats": repeats,
        "runtimes_seconds": runtimes,
        "median_runtime_seconds": median,
        "steps_per_second": steps / median,
        "million_cell_updates_per_second": steps * size * size / median / 1_000_000,
        "published_trajectory_megabytes": (
            state_bytes + frame_bytes + event_bytes
        )
        / 1_000_000,
    }


def isolated_benchmark(
    device: str, size: int, steps: int, repeats: int
) -> dict[str, Any]:
    completed = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--single-device",
            device,
            "--single-size",
            str(size),
            "--steps",
            str(steps),
            "--repeats",
            str(repeats),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--sizes", nargs="+", type=int, default=[64, 128, 256, 512, 1024]
    )
    parser.add_argument("--steps", type=int, default=64)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--frontier-repeats", type=int, default=7)
    parser.add_argument(
        "--devices", nargs="+", choices=("cpu", "mps"), default=["cpu", "mps"]
    )
    parser.add_argument("--single-device", choices=("cpu", "mps"), help=argparse.SUPPRESS)
    parser.add_argument("--single-size", type=int, help=argparse.SUPPRESS)
    arguments = parser.parse_args()

    if arguments.single_device is not None:
        if arguments.single_size is None:
            parser.error("--single-size is required with --single-device")
        print(
            json.dumps(
                benchmark(
                    arguments.single_device,
                    arguments.single_size,
                    arguments.steps,
                    arguments.repeats,
                )
            )
        )
        return 0
    if arguments.output is None:
        parser.error("--output is required for a full benchmark")

    largest = max(arguments.sizes)
    results = [
        isolated_benchmark(
            device,
            size,
            arguments.steps,
            arguments.frontier_repeats if size == largest else arguments.repeats,
        )
        for device in arguments.devices
        for size in arguments.sizes
    ]
    cpu = next(
        item
        for item in results
        if item["requested_device"] == "cpu" and item["size"] == largest
    )
    mps = next(
        (
            item
            for item in results
            if item["requested_device"] == "mps" and item["size"] == largest
        ),
        None,
    )
    speedup = None if mps is None else mps["steps_per_second"] / cpu["steps_per_second"]
    metal_recommended = bool(
        mps is not None
        and cpu["steps_per_second"] < INTERACTIVE_TARGET_STEPS_PER_SECOND
        and mps["steps_per_second"] >= INTERACTIVE_TARGET_STEPS_PER_SECOND
        and speedup is not None
        and speedup >= METAL_MIN_SPEEDUP
    )
    payload = {
        "schema_version": "reaction-diffusion-scaling-v0.1",
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "interactive_target_steps_per_second": INTERACTIVE_TARGET_STEPS_PER_SECOND,
        "metal_min_speedup": METAL_MIN_SPEEDUP,
        "results": results,
        "decision": {
            "largest_tested_size": largest,
            "largest_cpu_steps_per_second": cpu["steps_per_second"],
            "largest_mps_steps_per_second": (
                None if mps is None else mps["steps_per_second"]
            ),
            "largest_mps_speedup": speedup,
            "metal_recommended_for_large_worlds": metal_recommended,
        },
    }
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload["decision"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
