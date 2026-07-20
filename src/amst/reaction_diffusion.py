"""Deterministic continuous Gray-Scott reaction-diffusion worlds."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .artifacts import prepare_output, result_record, write_json, write_trajectory
from .evaluate import score_all, smoke_metrics
from .hashing import canonical_json_sha256
from .schema import Trajectory

REACTION_DIFFUSION_VERSION = "reaction-diffusion-v0.1"
DEFAULT_SIZE = 64
DEFAULT_STEPS = 192
QUANTIZATION_MAX = np.iinfo(np.uint16).max

EVENT_DTYPE = np.dtype(
    [
        ("time", "<i4"),
        ("mean_activity", "<f4"),
        ("spatial_variance", "<f4"),
        ("temporal_change", "<f4"),
    ]
)

FIELD_PALETTE = (
    "#07111f",
    "#173b68",
    "#1d8ca6",
    "#48d3a7",
    "#d6e86c",
    "#fff3c4",
)


@dataclass(frozen=True, slots=True)
class ReactionDiffusionCondition:
    condition_id: str
    feed_rate: float
    kill_rate: float


CONDITIONS = (
    ReactionDiffusionCondition("mitosis", 0.0367, 0.0649),
    ReactionDiffusionCondition("coral", 0.0545, 0.0620),
    ReactionDiffusionCondition("waves", 0.0300, 0.0620),
)


def _laplacian(field: np.ndarray) -> np.ndarray:
    axial = (
        np.roll(field, 1, axis=0)
        + np.roll(field, -1, axis=0)
        + np.roll(field, 1, axis=1)
        + np.roll(field, -1, axis=1)
    )
    diagonal = (
        np.roll(np.roll(field, 1, axis=0), 1, axis=1)
        + np.roll(np.roll(field, 1, axis=0), -1, axis=1)
        + np.roll(np.roll(field, -1, axis=0), 1, axis=1)
        + np.roll(np.roll(field, -1, axis=0), -1, axis=1)
    )
    return 0.2 * axial + 0.05 * diagonal - field


def _initial_fields(size: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    generator = np.random.default_rng(seed)
    u = np.ones((size, size), dtype=np.float32)
    v = np.zeros((size, size), dtype=np.float32)
    radius = max(2, size // 12)
    centers = [(size // 2, size // 2)]
    centers.extend(
        zip(
            generator.integers(radius, size - radius, size=3),
            generator.integers(radius, size - radius, size=3),
            strict=True,
        )
    )
    for row, column in centers:
        row_slice = slice(row - radius, row + radius)
        column_slice = slice(column - radius, column + radius)
        u[row_slice, column_slice] = 0.50
        v[row_slice, column_slice] = 0.25
    u += generator.normal(0.0, 0.015, size=u.shape).astype(np.float32)
    v += generator.normal(0.0, 0.008, size=v.shape).astype(np.float32)
    return np.clip(u, 0.0, 1.0), np.clip(v, 0.0, 1.0)


def _quantize(field: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(field, 0.0, 1.0) * QUANTIZATION_MAX).astype(np.uint16)


def _run_numpy(
    condition: ReactionDiffusionCondition,
    seed: int,
    size: int,
    steps: int,
) -> tuple[np.ndarray, np.ndarray]:
    u, v = _initial_fields(size, seed)
    states = np.empty((steps, size, size), dtype=np.uint16)
    events = np.empty(steps, dtype=EVENT_DTYPE)
    states[0] = _quantize(v)
    events[0] = (0, float(v.mean()), float(v.var()), 0.0)
    for time_step in range(1, steps):
        reaction = u * v * v
        next_u = u + 0.16 * _laplacian(u) - reaction + condition.feed_rate * (1 - u)
        next_v = (
            v
            + 0.08 * _laplacian(v)
            + reaction
            - (condition.feed_rate + condition.kill_rate) * v
        )
        u = np.clip(next_u, 0.0, 1.0)
        next_v = np.clip(next_v, 0.0, 1.0)
        temporal_change = float(np.mean(np.abs(next_v - v)))
        v = next_v
        states[time_step] = _quantize(v)
        events[time_step] = (
            time_step,
            float(v.mean()),
            float(v.var()),
            temporal_change,
        )
    return states, events


def _render(states: np.ndarray, sample_steps: tuple[int, ...]) -> np.ndarray:
    stops = np.array(
        [
            [7, 17, 31],
            [23, 59, 104],
            [29, 140, 166],
            [72, 211, 167],
            [214, 232, 108],
            [255, 243, 196],
        ],
        dtype=np.float32,
    )
    normalized = states[np.asarray(sample_steps)].astype(np.float32) / QUANTIZATION_MAX
    position = normalized * (len(stops) - 1)
    lower = np.floor(position).astype(np.intp)
    upper = np.minimum(lower + 1, len(stops) - 1)
    mix = (position - lower)[..., None]
    return np.rint(stops[lower] * (1.0 - mix) + stops[upper] * mix).astype(np.uint8)


def run_reaction_diffusion(
    condition: ReactionDiffusionCondition,
    seed: int,
    *,
    size: int = DEFAULT_SIZE,
    steps: int = DEFAULT_STEPS,
) -> Trajectory:
    """Run one periodic continuous field and save a fixed-precision trajectory."""

    if not 16 <= size <= 1024:
        raise ValueError("reaction-diffusion size must be between 16 and 1024")
    if not 2 <= steps <= 4096:
        raise ValueError("reaction-diffusion steps must be between 2 and 4096")
    if not 0 <= seed <= np.iinfo(np.uint32).max:
        raise ValueError("seed must be between 0 and 4294967295")
    states, events = _run_numpy(condition, seed, size, steps)
    sample_count = min(16, steps)
    sample_steps = tuple(
        int(value) for value in np.linspace(0, steps - 1, sample_count)
    )
    metadata = {
        "fixture_version": REACTION_DIFFUSION_VERSION,
        "configuration_id": f"{size}x{size}",
        "condition": asdict(condition),
        "size": size,
        "steps": steps,
        "quantization": "uint16-linear-0-1",
        "renderer_id": "continuous-field-v0.1",
        "boundary": "periodic",
        "execution_device": "cpu",
        "scientific_scope": (
            "continuous self-organization model; not reproduction, heredity, or evolution"
        ),
    }
    labels = {
        "R": "not_applicable",
        "H": "not_applicable",
        "M": "not_applicable",
        "S": "not_applicable",
        "A": "not_applicable",
        "N": "unknown",
        "E": "not_applicable",
    }
    return Trajectory(
        run_id=(
            f"reaction-diffusion-{size}x{size}-{condition.condition_id}-seed-{seed}"
        ),
        fixture_id="reaction_diffusion",
        condition_id=condition.condition_id,
        seed=seed,
        states=states,
        frames=_render(states, sample_steps),
        sample_steps=sample_steps,
        labels=labels,
        metadata=metadata,
        events=events,
    )


def write_reaction_diffusion_artifact(
    output: Path,
    seeds: tuple[int, ...],
    *,
    size: int = DEFAULT_SIZE,
    steps: int = DEFAULT_STEPS,
) -> tuple[Trajectory, ...]:
    """Generate an immutable replay cohort for every declared condition."""

    prepare_output(output)
    trajectories = tuple(
        run_reaction_diffusion(condition, seed, size=size, steps=steps)
        for seed in seeds
        for condition in CONDITIONS
    )
    manifests = [
        write_trajectory(output, item, state_chunk_size=16) for item in trajectories
    ]
    results = score_all(trajectories, smoke_metrics())
    records = [result_record(item) for item in results]
    write_json(output / "scores.json", records)
    write_json(output / "checks.json", [])
    summary = {
        "schema_version": "reaction-diffusion-panel-v0.1",
        "trajectory_count": len(trajectories),
        "condition_ids": [item.condition_id for item in CONDITIONS],
        "seeds": list(seeds),
        "size": size,
        "steps": steps,
        "metric_result_count": len(records),
        "error_metric_result_count": sum(item["status"] == "error" for item in records),
        "manifest_hashes": {
            item["run_id"]: item["manifest_sha256"] for item in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        "# Reaction-diffusion replay cohort\n\n"
        "This cohort exercises continuous-field simulation and rendering. It is "
        "not evidence of evolution or open-endedness.\n",
        encoding="utf-8",
    )
    return trajectories
