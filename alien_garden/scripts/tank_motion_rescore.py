"""Re-score saved discoveries with path length instead of net displacement.

The search records ``center_displacement`` as the distance between the first and
last checkpoint only (``exploration.py:960``). That is net displacement, not
travel. A creature that orbits, or that glides once around the torus, scores
near zero either way.

This script recomputes centroid travel as an unwrapped path over every saved
checkpoint, so a still pattern and a blind metric can be told apart before the
next search sprint commits to an objective.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

SITE_ROOT = Path(__file__).resolve().parent.parent / "output"


def periodic_centroid(density: np.ndarray) -> tuple[float, float]:
    """Return the circular-mean centroid in normalized torus coordinates."""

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


def wrapped_step(start: tuple[float, float], end: tuple[float, float]) -> float:
    """Return shortest-path distance between two torus positions."""

    offsets = [
        min(abs(a - b), 1.0 - abs(a - b)) for a, b in zip(start, end, strict=True)
    ]
    return math.hypot(*offsets)


def load_frames(directory: Path, channels: int, size: int) -> list[np.ndarray]:
    frames = []
    for path in sorted(directory.glob("matter-*.f32")):
        raw = np.fromfile(path, dtype=np.float32)
        frames.append(raw.reshape(channels, size, size).sum(axis=0))
    return frames


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="living-microscope-v0.2-final")
    parser.add_argument("--channels", type=int, default=2)
    parser.add_argument("--size", type=int, default=128)
    arguments = parser.parse_args()

    root = SITE_ROOT / arguments.site / "data"
    rows = []
    for discovery_path in sorted((root / "discoveries").glob("*.json")):
        candidate_id = discovery_path.stem
        frames = load_frames(
            root / "fields" / candidate_id, arguments.channels, arguments.size
        )
        if len(frames) < 2:
            continue
        centroids = [periodic_centroid(frame) for frame in frames]
        path_length = sum(
            wrapped_step(a, b) for a, b in zip(centroids[:-1], centroids[1:])
        )
        net = wrapped_step(centroids[0], centroids[-1])
        recorded = json.loads(discovery_path.read_text())["candidate"]["descriptor"][
            "components"
        ]["center_displacement"]
        straightness = net / path_length if path_length > 1e-9 else 0.0
        rows.append((candidate_id[:8], recorded, net, path_length, straightness))

    rows.sort(key=lambda row: row[3], reverse=True)
    header = (
        f"{'id':<10}{'recorded':>10}{'net':>10}{'path':>10}{'straight':>10}"
        f"{'cells':>8}"
    )
    print(header)
    print("-" * len(header))
    for candidate_id, recorded, net, path_length, straightness in rows:
        print(
            f"{candidate_id:<10}{recorded:>10.4f}{net:>10.4f}"
            f"{path_length:>10.4f}{straightness:>10.3f}"
            f"{path_length * arguments.size:>8.1f}"
        )
    if rows:
        paths = [row[3] for row in rows]
        print()
        print(
            f"path length: max {max(paths):.4f} "
            f"({max(paths) * arguments.size:.1f} cells), "
            f"median {float(np.median(paths)):.4f}"
        )
        print(f"candidates travelling more than 2 cells: "
              f"{sum(1 for value in paths if value * arguments.size > 2.0)} of {len(paths)}")


if __name__ == "__main__":
    main()
