"""Raw-state entropy baseline."""

from __future__ import annotations

import numpy as np

from amst.schema import Trajectory

from .base import MetricAdapter


def _shannon_bits(values: np.ndarray) -> float:
    _, counts = np.unique(values, return_counts=True)
    probabilities = counts.astype(np.float64) / counts.sum()
    return float(-np.sum(probabilities * np.log2(probabilities)))


class RawStateEntropy(MetricAdapter):
    metric_id = "raw_state_entropy"
    version = "0.1.0"
    required_fields = frozenset({"states"})
    score_direction = "higher"

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        spatial = np.array([_shannon_bits(frame) for frame in trajectory.states])
        if trajectory.states.shape[0] > 1:
            deltas = np.bitwise_xor(trajectory.states[1:], trajectory.states[:-1])
            temporal_delta = _shannon_bits(deltas)
            change_fraction = float(np.mean(deltas != 0))
        else:
            temporal_delta = 0.0
            change_fraction = 0.0
        mean_spatial = float(np.mean(spatial))
        return mean_spatial, {
            "mean_spatial_entropy_bits": mean_spatial,
            "max_spatial_entropy_bits": float(np.max(spatial)),
            "temporal_delta_entropy_bits": temporal_delta,
            "state_change_fraction": change_fraction,
        }
