"""Renderer-independent behavioral metrics for the EvoGrid development system."""

from __future__ import annotations

import numpy as np

from amst.evogrid import (
    EvoGridWorldConfig,
    evogrid_resource_field,
    evogrid_reward,
)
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

        return _state_dynamics_score(
            trajectory,
            np.asarray(trajectory.sample_steps),
            evaluated_every_state_step=False,
        )


def _state_dynamics_score(
    trajectory: Trajectory,
    observation_steps: np.ndarray,
    *,
    evaluated_every_state_step: bool,
) -> tuple[float, dict[str, float]]:
    sampled = trajectory.states[observation_steps]
    histograms = np.stack([_genome_histogram(state) for state in sampled])
    square_root_histograms = np.sqrt(histograms)
    disagreement = np.asarray(
        [_neighbor_disagreement(state) for state in sampled], dtype=np.float64
    )
    activity = np.zeros(len(sampled), dtype=np.float64)
    activity[1:] = np.mean(sampled[1:] != sampled[:-1], axis=(1, 2))

    historical: list[float] = []
    for current in range(1, len(sampled)):
        distribution = np.linalg.norm(
            square_root_histograms[:current] - square_root_histograms[current],
            axis=1,
        ) / np.sqrt(2.0)
        organization = np.abs(disagreement[:current] - disagreement[current])
        dynamics = np.abs(activity[:current] - activity[current])
        distances = np.sqrt((distribution**2 + organization**2 + dynamics**2) / 3.0)
        historical.append(float(np.min(distances)))

    score = float(np.mean(historical))
    consecutive_hellinger = [
        _hellinger(histograms[index], histograms[index - 1])
        for index in range(1, len(histograms))
    ]
    components = {
        "mean_historical_state_novelty": score,
        "max_historical_state_novelty": float(max(historical)),
        "mean_consecutive_genome_hellinger": float(np.mean(consecutive_hellinger)),
        "mean_sampled_state_change_fraction": float(np.mean(activity[1:])),
        "mean_neighbor_disagreement": float(np.mean(disagreement)),
        "sampled_state_count": float(len(sampled)),
    }
    if evaluated_every_state_step:
        components["evaluated_every_state_step"] = 1.0
    return score, components


class EvoGridStateDynamicsNoveltyV2(MetricAdapter):
    """Multi-resolution state novelty that closes fixed-sample aliasing."""

    metric_id = "evogrid_state_dynamics_novelty"
    version = "0.2.0-development"
    required_fields = frozenset({"states"})
    score_direction = "higher"

    def implementation_metadata(self) -> dict[str, str]:
        return {
            **super().implementation_metadata(),
            "input_domain": "all_evogrid_state_steps",
            "feature_definition": (
                "genome_histogram_hellinger+neighbor_disagreement+state_change_fraction"
            ),
            "sampling_policy": "mean_of_declared_long_scale_and_every_step_scores",
        }

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        _require_evogrid(trajectory)
        if len(trajectory.states) < 2:
            raise UnsupportedMetricInput("at least two state steps are required")
        if len(trajectory.sample_steps) < 2:
            raise UnsupportedMetricInput("at least two declared samples are required")
        long_scale_score, long_scale_components = _state_dynamics_score(
            trajectory,
            np.asarray(trajectory.sample_steps),
            evaluated_every_state_step=False,
        )
        all_step_score, all_step_components = _state_dynamics_score(
            trajectory,
            np.arange(len(trajectory.states)),
            evaluated_every_state_step=True,
        )
        score = (long_scale_score + all_step_score) / 2.0
        return score, {
            **all_step_components,
            "mean_historical_state_novelty": score,
            "declared_sample_historical_novelty": long_scale_score,
            "all_step_historical_novelty": all_step_score,
            "max_historical_state_novelty": max(
                long_scale_components["max_historical_state_novelty"],
                all_step_components["max_historical_state_novelty"],
            ),
            "declared_sample_count": long_scale_components["sampled_state_count"],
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


def _world_config_from_metadata(trajectory: Trajectory) -> EvoGridWorldConfig:
    record = trajectory.metadata.get("world_config")
    if not isinstance(record, dict):
        raise UnsupportedMetricInput("missing frozen EvoGrid world_config metadata")
    try:
        return EvoGridWorldConfig(**record)
    except (TypeError, ValueError) as error:
        raise UnsupportedMetricInput(
            f"invalid EvoGrid world_config metadata: {error}"
        ) from error


def _verified_evogrid_evidence(
    trajectory: Trajectory,
) -> tuple[EvoGridWorldConfig, np.ndarray, np.ndarray]:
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

    world_config = _world_config_from_metadata(trajectory)
    expected_targets = np.full(
        len(events), world_config.pre_shift_target, dtype=np.int64
    )
    expected_targets[world_config.shift_step :] = world_config.post_shift_target
    observed_targets = events["environment_target"].astype(np.int64, copy=False)
    if not np.array_equal(observed_targets, expected_targets):
        raise UnsupportedMetricInput(
            "event environment targets disagree with frozen world_config"
        )

    expected_mean_genomes = np.mean(trajectory.states, axis=(1, 2))
    observed_mean_genomes = events["mean_genome"].astype(np.float64, copy=False)
    if not np.allclose(
        observed_mean_genomes, expected_mean_genomes, rtol=1e-6, atol=1e-6
    ):
        raise UnsupportedMetricInput(
            "event mean genomes disagree with scientific states"
        )

    recomputed_rewards = np.empty(len(events), dtype=np.float64)
    fields = {
        target: evogrid_resource_field(target)
        for target in (world_config.pre_shift_target, world_config.post_shift_target)
    }
    for time, state in enumerate(trajectory.states):
        target = int(expected_targets[time])
        recomputed_rewards[time] = float(
            np.mean(evogrid_reward(state, fields[target], world_config.reward_sigma))
        )
    observed_rewards = events["mean_reward"].astype(np.float64, copy=False)
    if not np.allclose(observed_rewards, recomputed_rewards, rtol=1e-6, atol=1e-6):
        raise UnsupportedMetricInput(
            "event mean rewards disagree with scientific states and world_config"
        )
    return world_config, expected_targets, recomputed_rewards


class EvoGridAdaptiveResponseV2(MetricAdapter):
    """State-derived reward recovery with event/configuration coherence checks."""

    metric_id = "evogrid_adaptive_response"
    version = "0.2.0-development"
    required_fields = frozenset({"states", "events"})
    score_direction = "higher"

    def implementation_metadata(self) -> dict[str, str]:
        return {
            **super().implementation_metadata(),
            "input_domain": "evogrid_states+events+frozen_world_config",
            "score_definition": (
                "recomputed_final_8_step_mean_reward_minus_recomputed_shift_step_reward"
            ),
            "evidence_policy": "verify_targets_mean_genomes_and_rewards",
        }

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        _require_evogrid(trajectory)
        assert trajectory.events is not None
        world_config, targets, rewards = _verified_evogrid_evidence(trajectory)
        shift_step = world_config.shift_step
        if shift_step < 2 or len(rewards) - shift_step < 8:
            raise UnsupportedMetricInput(
                "environment change must leave a usable pre- and post-shift window"
            )
        window = min(8, shift_step, len(rewards) - shift_step)
        pre_reward = float(np.mean(rewards[shift_step - window : shift_step]))
        shift_reward = float(rewards[shift_step])
        final_reward = float(np.mean(rewards[-window:]))
        recovery = final_reward - shift_reward

        genomes = np.mean(trajectory.states, axis=(1, 2))
        target = float(targets[shift_step])
        shift_tracking_error = abs(float(genomes[shift_step]) - target) / 15.0
        final_tracking_error = float(np.mean(np.abs(genomes[-window:] - target))) / 15.0
        return recovery, {
            "post_shift_reward_recovery": recovery,
            "pre_shift_mean_reward": pre_reward,
            "shift_step_reward": shift_reward,
            "final_window_mean_reward": final_reward,
            "immediate_reward_change": shift_reward - pre_reward,
            "genome_target_error_improvement": (
                shift_tracking_error - final_tracking_error
            ),
            "shift_step": float(shift_step),
            "window_steps": float(window),
            "event_evidence_verified": 1.0,
        }


def evogrid_behavioral_metrics() -> tuple[MetricAdapter, ...]:
    """Return the complete renderer-independent development panel."""

    return EvoGridStateDynamicsNovelty(), EvoGridAdaptiveResponse()


def evogrid_behavioral_metrics_v2() -> tuple[MetricAdapter, ...]:
    """Return the defended all-step and state-verified development panel."""

    return EvoGridStateDynamicsNoveltyV2(), EvoGridAdaptiveResponseV2()
