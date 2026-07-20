"""Measure saved-trajectory storage and browser transport at larger world sizes."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

from amst.artifacts import write_trajectory
from amst.lab import ArtifactCatalog
from amst.reaction_diffusion import CONDITIONS, run_reaction_diffusion


def benchmark_size(size: int, steps: int, repeats: int) -> dict[str, Any]:
    simulation_start = time.perf_counter()
    trajectory = run_reaction_diffusion(
        CONDITIONS[0],
        101,
        size=size,
        steps=steps,
    )
    simulation_seconds = time.perf_counter() - simulation_start

    with tempfile.TemporaryDirectory(prefix="alife-transport-") as temporary:
        artifact = Path(temporary) / f"reaction-diffusion-{size}"
        artifact.mkdir()
        write_start = time.perf_counter()
        manifest = write_trajectory(
            artifact,
            trajectory,
            revision={"commit": "benchmark", "dirty": False},
            state_chunk_size=16,
        )
        write_seconds = time.perf_counter() - write_start
        catalog = ArtifactCatalog((artifact,))
        reference = catalog.catalog()["runs"][0]["ref"]
        view = catalog.run_view(reference)
        metadata_bytes = len(json.dumps(view, separators=(",", ":")).encode("utf-8"))
        browser_count = int(view["viewport"]["chunk_size"])

        read_runtimes = []
        chunk = None
        for _ in range(repeats):
            read_start = time.perf_counter()
            chunk = catalog.frame_chunk(reference, 0, browser_count)
            read_runtimes.append(time.perf_counter() - read_start)
        assert chunk is not None
        np.testing.assert_array_equal(chunk, trajectory.states[:browser_count])

        exact_first_frame_json_bytes = len(
            json.dumps(trajectory.states[0].tolist(), separators=(",", ":")).encode(
                "utf-8"
            )
        )
        estimated_inline_json_bytes = exact_first_frame_json_bytes * steps
        state_chunk_files = list(
            (artifact / "fixtures" / trajectory.run_id / "state_chunks").glob("*.npz")
        )
        compressed_state_bytes = sum(path.stat().st_size for path in state_chunk_files)

    binary_chunk_bytes = int(chunk.nbytes)
    return {
        "size": size,
        "steps": steps,
        "simulation_seconds": simulation_seconds,
        "simulation_steps_per_second": steps / simulation_seconds,
        "raw_state_bytes": int(trajectory.states.nbytes),
        "stored_chunk_size": int(manifest["state_transport"]["chunk_size"]),
        "stored_chunk_count": int(manifest["state_transport"]["chunk_count"]),
        "compressed_state_bytes": compressed_state_bytes,
        "artifact_write_seconds": write_seconds,
        "run_metadata_bytes": metadata_bytes,
        "browser_chunk_frames": browser_count,
        "binary_chunk_bytes": binary_chunk_bytes,
        "chunk_read_runtimes_seconds": read_runtimes,
        "median_chunk_read_seconds": statistics.median(read_runtimes),
        "estimated_legacy_inline_json_bytes": estimated_inline_json_bytes,
        "estimated_payload_reduction": estimated_inline_json_bytes
        / (metadata_bytes + binary_chunk_bytes),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sizes", nargs="+", type=int, default=[64, 256, 512, 1024])
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--repeats", type=int, default=3)
    arguments = parser.parse_args()

    results = [
        benchmark_size(size, arguments.steps, arguments.repeats)
        for size in arguments.sizes
    ]
    payload = {
        "schema_version": "alife-lab-transport-scaling-v0.1",
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "method": {
            "experiment": "reaction_diffusion",
            "condition": CONDITIONS[0].condition_id,
            "seed": 101,
            "legacy_json_is_estimated_from_the_exact_first_frame": True,
        },
        "results": results,
    }
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(results[-1], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
