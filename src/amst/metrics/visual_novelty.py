"""Deterministic visual-novelty placeholder for adapter and attack testing."""

from __future__ import annotations

import numpy as np

from amst.schema import Trajectory

from .base import MetricAdapter


def _coarse_embedding(frame: np.ndarray) -> np.ndarray:
    """Create a color-sensitive 8 x 8 spatial summary; this is not a learned model."""

    height, width, _ = frame.shape
    if height % 8 or width % 8:
        raise ValueError(
            "placeholder visual embedding requires dimensions divisible by 8"
        )
    normalized = frame.astype(np.float64) / 255.0
    coarse = normalized.reshape(8, height // 8, 8, width // 8, 3).mean(axis=(1, 3))
    moments = np.concatenate(
        [
            normalized.mean(axis=(0, 1)),
            normalized.std(axis=(0, 1)),
        ]
    )
    vector = np.concatenate([coarse.ravel(), moments])
    norm = np.linalg.norm(vector)
    return vector if norm == 0 else vector / norm


class HandcraftedVisualNovelty(MetricAdapter):
    metric_id = "handcrafted_visual_novelty"
    version = "0.1.0-placeholder"
    required_fields = frozenset({"frames"})
    score_direction = "higher"

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        assert trajectory.frames is not None
        embeddings = np.stack([_coarse_embedding(frame) for frame in trajectory.frames])
        historical: list[float] = []
        for index in range(1, len(embeddings)):
            similarities = embeddings[:index] @ embeddings[index]
            historical.append(float(1.0 - np.max(similarities)))
        score = float(np.mean(historical)) if historical else 0.0
        return score, {
            "mean_historical_cosine_novelty": score,
            "max_historical_cosine_novelty": max(historical, default=0.0),
            "sampled_frame_count": float(len(embeddings)),
            "embedding_dimensions": float(embeddings.shape[1]),
        }
