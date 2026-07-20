"""Renderer-independent behavioral metrics for the EvoGrid development system."""

from __future__ import annotations

import numpy as np

from amst.schema import Trajectory

from .base import MetricAdapter, UnsupportedMetricInput

GENOME_VALUE_COUNT = 16


def _require_evogrid(trajectory: Trajectory) -> None:
    if trajectory.metadata.get("fixture_version") != "evogrid-v0.2":
        raise UnsupportedMetricInput(
            "metric currently supports only fixture_version evogrid-v0.2"
        )
    if trajectory.states.ndim != 3:
        raise UnsupportedMetricInput(
            "EvoGrid states must have shape [time, row, column]"
        )
    if not np.issubdtype(trajectory.states.dtype, np.integer):
        raise UnsupportedMetricInput("EvoGrid states must contain integer genomes")
    if int(np.min(trajectory.states)) < 0 or int(np.max(trajectory.states)) >= 16:
        raise UnsupportedMetricInput(
            "EvoGrid genomes must be in the range 0 through 15"
        )


def _genome_histogram(state: np.ndarray) -> np.ndarray:
    counts = np.bincount(state.ravel(), minlength=GENOME_VALUE_COUNT).astype(np.float64)
    return counts / counts.sum()


def _neighbor_disagreement(state: np.ndarray) -> float:
    horizontal = np.mean(state != np.roll(state, 1, axis=1))
    vertical = np.mean(state != np.roll(state, 1, axis=0))
    return float((horizontal + vertical) / 2.0)


def _hellinger(first: np.ndarray, second: np.ndarray) -> float:
    return float(np.linalg.norm(np.sqrt(first) - np.sqrt(second)) / np.sqrt(2.0))


class EvoGridStateDynamicsNovelty(MetricAdapter):
    """Historical novelty of genotype mix, spatial organization, and activity.

    This is intentionally a transparent EvoGrid-specific candidate. It reads the
    scientific state arrays and never reads rendered RGB frames.
    """

    metric_id = "evogrid_state_dynamics_novelty"
    version = "0.1.0-development"
    required_fields = frozenset({"states"})
    score_direction = "higher"

    def implementation_metadata(self) -> dict[str, str]:
        return {
            **super().implementation_metadata(),
            "input_domain": "evogrid_states_only",
            "feature_definition": (
                "genome_histogram_hellinger+neighbor_disagreement+state_change_fraction"
            ),
        }

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        _require_evogrid(trajectory)
        if len(trajectory.sample_steps) < 2:
            raise UnsupportedMetricInput("at least two sampled states are required")

        sampled = trajectory.states[np.asarray(trajectory.sample_steps)]
        histograms = np.stack([_genome_histogram(state) for state in sampled])
        disagreement = np.asarray(
            [_neighbor_disagreement(state) for state in sampled], dtype=np.float64
        )
        activity = np.zeros(len(sampled), dtype=np.float64)
        activity[1:] = np.mean(sampled[1:] != sampled[:-1], axis=(1, 2))

        historical: list[float] = []
        for current in range(1, len(sampled)):
            distances: list[float] = []
            for previous in range(current):
                distribution = _hellinger(histograms[current], histograms[previous])
                organization = abs(
                    float(disagreement[current] - disagreement[previous])
                )
                dynamics = abs(float(activity[current] - activity[previous]))
                distances.append(
                    float(
                        np.sqrt((distribution**2 + organization**2 + dynamics**2) / 3.0)
                    )
                )
            historical.append(min(distances))

        score = float(np.mean(historical))
        consecutive_hellinger = [
            _hellinger(histograms[index], histograms[index - 1])
            for index in range(1, len(histograms))
        ]
        return score, {
            "mean_historical_state_novelty": score,
            "max_historical_state_novelty": float(max(historical)),
            "mean_consecutive_genome_hellinger": float(np.mean(consecutive_hellinger)),
            "mean_sampled_state_change_fraction": float(np.mean(activity[1:])),
            "mean_neighbor_disagreement": float(np.mean(disagreement)),
            "sampled_state_count": float(len(sampled)),
        }


def _required_event_fields(events: np.ndarray) -> None:
    names = set(events.dtype.names or ())
    required = {"time", "environment_target", "mean_reward", "mean_genome"}
    missing = required - names
    if missing:
        raise UnsupportedMetricInput(
            "event records are missing fields: " + ", ".join(sorted(missing))
        )


class EvoGridAdaptiveResponse(MetricAdapter):
    """Reward recovery after EvoGrid's declared environment change."""

    metric_id = "evogrid_adaptive_response"
    version = "0.1.0-development"
    required_fields = frozenset({"events"})
    score_direction = "higher"

    def implementation_metadata(self) -> dict[str, str]:
        return {
            **super().implementation_metadata(),
            "input_domain": "evogrid_events_only",
            "score_definition": "final_8_step_mean_reward_minus_shift_step_reward",
        }

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        _require_evogrid(trajectory)
        assert trajectory.events is not None
        events = trajectory.events
        _required_event_fields(events)
        if len(events) != len(trajectory.states):
            raise UnsupportedMetricInput(
                "event time series must align one-to-one with state steps"
            )
        times = events["time"].astype(np.int64, copy=False)
        if not np.array_equal(times, np.arange(len(events))):
            raise UnsupportedMetricInput("event times must be consecutive from zero")

        targets = events["environment_target"].astype(np.float64, copy=False)
        changes = np.flatnonzero(targets[1:] != targets[:-1]) + 1
        if len(changes) != 1:
            raise UnsupportedMetricInput(
                "adaptive response requires exactly one environment target change"
            )
        shift_step = int(changes[0])
        if shift_step < 2 or len(events) - shift_step < 8:
            raise UnsupportedMetricInput(
                "environment change must leave a usable pre- and post-shift window"
            )

        rewards = events["mean_reward"].astype(np.float64, copy=False)
        genomes = events["mean_genome"].astype(np.float64, copy=False)
        window = min(8, shift_step, len(events) - shift_step)
        pre_reward = float(np.mean(rewards[shift_step - window : shift_step]))
        shift_reward = float(rewards[shift_step])
        final_reward = float(np.mean(rewards[-window:]))
        recovery = final_reward - shift_reward
        immediate_shock = shift_reward - pre_reward

        target = float(targets[shift_step])
        shift_tracking_error = abs(float(genomes[shift_step]) - target) / 15.0
        final_tracking_error = float(np.mean(np.abs(genomes[-window:] - target))) / 15.0

        return recovery, {
            "post_shift_reward_recovery": recovery,
            "pre_shift_mean_reward": pre_reward,
            "shift_step_reward": shift_reward,
            "final_window_mean_reward": final_reward,
            "immediate_reward_change": immediate_shock,
            "genome_target_error_improvement": (
                shift_tracking_error - final_tracking_error
            ),
            "shift_step": float(shift_step),
            "window_steps": float(window),
        }


def evogrid_behavioral_metrics() -> tuple[MetricAdapter, ...]:
    """Return the complete renderer-independent development panel."""

    return EvoGridStateDynamicsNovelty(), EvoGridAdaptiveResponse()
