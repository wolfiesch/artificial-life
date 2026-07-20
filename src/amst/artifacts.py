"""Immutable smoke-run artifact writer."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from dataclasses import fields
from pathlib import Path
from typing import Any

import numpy as np

from .hashing import array_sha256, canonical_json_sha256, json_compatible
from .schema import MetricResult, Trajectory

STATE_CHUNK_TARGET_CELLS = 262_144


def source_revision() -> dict[str, str | bool]:
    """Return the repository revision without making artifact creation depend on Git."""

    repository = Path(__file__).resolve().parents[2]
    try:
        commit = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "-C", str(repository), "status", "--porcelain"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        )
        return {"commit": commit, "dirty": dirty}
    except (FileNotFoundError, subprocess.CalledProcessError):
        return {"commit": "unavailable", "dirty": True}


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(json_compatible(value), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def prepare_output(path: Path) -> None:
    if path.exists() and any(path.iterdir()):
        raise FileExistsError(
            f"refusing to overwrite non-empty artifact directory: {path}"
        )
    path.mkdir(parents=True, exist_ok=True)


def write_trajectory(
    root: Path,
    trajectory: Trajectory,
    *,
    revision: dict[str, str | bool] | None = None,
    state_chunk_size: int | None = None,
) -> dict[str, Any]:
    fixture_root = root / "fixtures" / trajectory.run_id
    fixture_root.mkdir(parents=True, exist_ok=False)
    state_transport = None
    if state_chunk_size is None:
        np.savez_compressed(fixture_root / "states.npz", states=trajectory.states)
    else:
        if state_chunk_size < 1:
            raise ValueError("state_chunk_size must be positive")
        cells_per_frame = int(np.prod(trajectory.states.shape[1:]))
        state_chunk_size = min(
            state_chunk_size,
            max(1, STATE_CHUNK_TARGET_CELLS // max(1, cells_per_frame)),
        )
        chunk_root = fixture_root / "state_chunks"
        chunk_root.mkdir()
        chunk_count = 0
        chunks = []
        for start in range(0, len(trajectory.states), state_chunk_size):
            end = min(start + state_chunk_size, len(trajectory.states))
            chunk = trajectory.states[start:end]
            filename = f"chunk-{chunk_count:06d}.npz"
            np.savez_compressed(
                chunk_root / filename,
                states=chunk,
            )
            chunks.append(
                {
                    "file": filename,
                    "start": start,
                    "end": end,
                    "state_sha256": array_sha256(chunk),
                }
            )
            chunk_count += 1
        state_transport = {
            "kind": "npz-chunks-v0.1",
            "directory": "state_chunks",
            "chunk_size": state_chunk_size,
            "chunk_count": chunk_count,
            "chunks": chunks,
        }
    if trajectory.frames is not None:
        np.savez_compressed(
            fixture_root / "frames.npz",
            frames=trajectory.frames,
            sample_steps=np.asarray(trajectory.sample_steps, dtype=np.int64),
        )
    if trajectory.events is not None:
        np.savez_compressed(fixture_root / "events.npz", events=trajectory.events)
    if trajectory.lineage is not None:
        np.savez_compressed(fixture_root / "lineage.npz", lineage=trajectory.lineage)
    manifest = {
        "schema_version": "trajectory-manifest-v0.1",
        "run_id": trajectory.run_id,
        "fixture_id": trajectory.fixture_id,
        "condition_id": trajectory.condition_id,
        "seed": trajectory.seed,
        "state_shape": trajectory.states.shape,
        "state_dtype": str(trajectory.states.dtype),
        "state_sha256": trajectory.state_sha256,
        "state_transport": state_transport,
        "frame_shape": None if trajectory.frames is None else trajectory.frames.shape,
        "frame_sha256": trajectory.frame_sha256,
        "event_shape": None if trajectory.events is None else trajectory.events.shape,
        "event_sha256": trajectory.event_sha256,
        "lineage_shape": None
        if trajectory.lineage is None
        else trajectory.lineage.shape,
        "lineage_sha256": trajectory.lineage_sha256,
        "sample_steps": trajectory.sample_steps,
        "labels": trajectory.labels,
        "metadata": trajectory.metadata,
        "lineage_present": trajectory.lineage is not None,
        "source_revision": source_revision() if revision is None else dict(revision),
    }
    manifest["manifest_sha256"] = canonical_json_sha256(manifest)
    write_json(fixture_root / "manifest.json", manifest)
    return manifest


def result_record(result: MetricResult) -> dict[str, Any]:
    values = {item.name: getattr(result, item.name) for item in fields(result)}
    return json_compatible(values)


def environment_record() -> dict[str, str]:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "numpy": np.__version__,
        "source_commit": str(source_revision()["commit"]),
        "source_dirty": str(source_revision()["dirty"]).lower(),
    }


def write_run_summary(
    root: Path,
    *,
    manifests: list[dict[str, Any]],
    results: list[MetricResult],
    checks: list[dict[str, Any]],
    report: str,
) -> None:
    records = [result_record(result) for result in results]
    write_json(root / "scores.json", records)
    write_json(root / "checks.json", checks)
    summary = {
        "schema_version": "smoke-summary-v0.1",
        "environment": environment_record(),
        "fixture_count": len(manifests),
        "metric_result_count": len(results),
        "ok_result_count": sum(item.status == "ok" for item in results),
        "unsupported_result_count": sum(
            item.status == "unsupported" for item in results
        ),
        "error_result_count": sum(item.status == "error" for item in results),
        "passed_check_count": sum(bool(item["passed"]) for item in checks),
        "failed_check_count": sum(not bool(item["passed"]) for item in checks),
        "fixture_manifest_hashes": {
            item["fixture_id"]: item["manifest_sha256"] for item in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(root / "summary.json", summary)
    (root / "report.md").write_text(report, encoding="utf-8")
