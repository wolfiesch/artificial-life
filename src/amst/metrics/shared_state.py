"""Transparent state-change metric for neutral multi-channel ALife trajectories."""

from __future__ import annotations

import numpy as np

from amst.schema import Trajectory

from .base import MetricAdapter, UnsupportedMetricInput


class SharedStateDynamicsNovelty(MetricAdapter):
    """Historical novelty of scale-normalized aggregate scientific features."""

    metric_id = "shared_state_dynamics_novelty"
    version = "0.1.0-development"
    required_fields = frozenset({"states"})
    score_direction = "higher"

    def implementation_metadata(self) -> dict[str, str]:
        return {
            **super().implementation_metadata(),
            "input_contract": "alife-trajectory-exchange-v0.1",
            "input_domain": "finite_nonnegative_time_channel_y_x_states",
            "claim_scope": "generic_state_change_only",
        }

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        if (
            trajectory.metadata.get("fixture_version")
            != "alife-trajectory-exchange-v0.1"
        ):
            raise UnsupportedMetricInput(
                "metric requires alife-trajectory-exchange-v0.1 input"
            )
        states = trajectory.states.astype(np.float64, copy=False)
        if states.ndim != 4 or states.shape[0] < 2 or states.shape[1] < 1:
            raise UnsupportedMetricInput(
                "shared states must have at least two [time, channel, y, x] observations"
            )
        if not np.isfinite(states).all() or np.any(states < 0):
            raise UnsupportedMetricInput(
                "shared states must contain finite non-negative densities"
            )
        features = _feature_series(states)
        historical = []
        for current in range(1, len(features)):
            distances = np.linalg.norm(
                features[:current] - features[current], axis=1
            ) / np.sqrt(features.shape[1])
            historical.append(float(np.min(distances)))
        score = float(np.mean(historical))
        return score, {
            "mean_historical_feature_novelty": score,
            "max_historical_feature_novelty": float(max(historical)),
            "mean_temporal_change": float(np.mean(features[1:, 4])),
            "mean_spatial_variation": float(np.mean(features[:, 2])),
            "mean_channel_diversity": float(np.mean(features[:, 1])),
            "observation_count": float(len(states)),
            "feature_count": float(features.shape[1]),
        }


def _feature_series(states: np.ndarray) -> np.ndarray:
    epsilon = np.finfo(np.float64).eps
    time_count, channel_count = states.shape[:2]
    total_mass = states.sum(axis=(1, 2, 3))
    initial_mass = max(float(total_mass[0]), epsilon)
    mass_drift = np.tanh(np.abs(np.log((total_mass + epsilon) / initial_mass)))

    channel_mass = states.sum(axis=(2, 3))
    channel_probabilities = channel_mass / np.maximum(
        channel_mass.sum(axis=1, keepdims=True), epsilon
    )
    if channel_count == 1:
        channel_diversity = np.zeros(time_count, dtype=np.float64)
    else:
        channel_diversity = -np.sum(
            np.where(
                channel_probabilities > 0,
                channel_probabilities * np.log(channel_probabilities + epsilon),
                0.0,
            ),
            axis=1,
        ) / np.log(channel_count)

    mean_density = states.mean(axis=(1, 2, 3))
    horizontal = np.mean(np.abs(states - np.roll(states, 1, axis=3)), axis=(1, 2, 3))
    vertical = np.mean(np.abs(states - np.roll(states, 1, axis=2)), axis=(1, 2, 3))
    variation_ratio = ((horizontal + vertical) / 2.0) / np.maximum(
        mean_density, epsilon
    )
    spatial_variation = variation_ratio / (1.0 + variation_ratio)

    total_density = states.sum(axis=1)
    concentration_ratio = total_density.std(axis=(1, 2)) / np.maximum(
        total_density.mean(axis=(1, 2)), epsilon
    )
    spatial_concentration = concentration_ratio / (1.0 + concentration_ratio)

    temporal_change = np.zeros(time_count, dtype=np.float64)
    absolute_change = np.mean(np.abs(states[1:] - states[:-1]), axis=(1, 2, 3))
    pair_scale = (
        np.mean(states[1:], axis=(1, 2, 3)) + np.mean(states[:-1], axis=(1, 2, 3))
    ) / 2.0
    change_ratio = absolute_change / np.maximum(pair_scale, epsilon)
    temporal_change[1:] = change_ratio / (1.0 + change_ratio)

    return np.stack(
        (
            mass_drift,
            channel_diversity,
            spatial_variation,
            spatial_concentration,
            temporal_change,
        ),
        axis=1,
    )
