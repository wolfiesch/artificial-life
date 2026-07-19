"""Named-codec compression-resistance baselines."""

from __future__ import annotations

import gzip
import io

import numpy as np
from PIL import Image

from amst.schema import Trajectory

from .base import MetricAdapter


def _gzip_ratio(value: np.ndarray) -> float:
    raw = np.ascontiguousarray(value).tobytes()
    return len(gzip.compress(raw, compresslevel=9, mtime=0)) / max(1, len(raw))


def _mean_png_ratio(frames: np.ndarray) -> float:
    ratios: list[float] = []
    for frame in frames:
        buffer = io.BytesIO()
        Image.fromarray(frame, mode="RGB").save(
            buffer, format="PNG", optimize=False, compress_level=9
        )
        ratios.append(len(buffer.getvalue()) / frame.nbytes)
    return float(np.mean(ratios))


class CompressionResistance(MetricAdapter):
    metric_id = "compression_resistance"
    version = "0.1.0"
    required_fields = frozenset({"states", "frames"})
    score_direction = "higher"

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        assert trajectory.frames is not None
        state_ratio = _gzip_ratio(trajectory.states)
        frame_ratio = _gzip_ratio(trajectory.frames)
        png_ratio = _mean_png_ratio(trajectory.frames)
        return frame_ratio, {
            "state_gzip_ratio": state_ratio,
            "sampled_frames_gzip_ratio": frame_ratio,
            "mean_frame_png_ratio": png_ratio,
        }
