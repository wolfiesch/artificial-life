from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from amst.evogrid import build_evogrid_panel
from amst.fixtures import build_smoke_fixtures
from amst.metrics.behavioral import (
    EvoGridAdaptiveResponse,
    EvoGridAdaptiveResponseV2,
    EvoGridStateDynamicsNovelty,
    EvoGridStateDynamicsNoveltyV2,
    evogrid_behavioral_metrics,
    evogrid_behavioral_metrics_v2,
)
from amst.transforms import build_appearance_panel


def test_behavioral_metrics_ignore_rendered_frames_exactly() -> None:
    evolving = build_evogrid_panel(101)[0]
    variants = build_appearance_panel((evolving,))
    for metric in evogrid_behavioral_metrics():
        results = [metric.score(variant) for variant in variants]
        assert all(result.status == "ok" for result in results)
        assert len({result.score for result in results}) == 1
        assert (
            len({tuple(sorted(result.components.items())) for result in results}) == 1
        )
        assert all(
            "frames_only" not in result.implementation.values() for result in results
        )


def test_state_dynamics_separates_evolving_from_frozen() -> None:
    panel = {item.condition_id: item for item in build_evogrid_panel(101)}
    metric = EvoGridStateDynamicsNovelty()
    evolving = metric.score(panel["evolving"])
    frozen = metric.score(panel["frozen"])
    assert evolving.status == "ok"
    assert frozen.status == "ok"
    assert evolving.score is not None and frozen.score is not None
    assert evolving.score > frozen.score
    assert frozen.score == 0.0


def test_adaptive_response_separates_evolving_from_controls() -> None:
    panel = build_evogrid_panel(101)
    metric = EvoGridAdaptiveResponse()
    results = {item.condition_id: metric.score(item) for item in panel}
    assert all(result.status == "ok" for result in results.values())
    evolving = results["evolving"].score
    controls = [
        result.score for condition, result in results.items() if condition != "evolving"
    ]
    assert evolving is not None
    assert all(score is not None and evolving > score for score in controls)


def test_behavioral_metrics_refuse_non_evogrid_inputs() -> None:
    smoke = build_smoke_fixtures()[0]
    state_result = EvoGridStateDynamicsNovelty().score(smoke)
    event_result = EvoGridAdaptiveResponse().score(smoke)
    assert state_result.status == "unsupported"
    assert state_result.reason == (
        "metric currently supports only fixture_version evogrid-v0.2"
    )
    assert event_result.status == "unsupported"
    assert event_result.reason == "missing required fields: events"


def test_adaptive_response_requires_one_environment_change() -> None:
    evolving = build_evogrid_panel(101)[0]
    assert evolving.events is not None
    events = evolving.events.copy()
    events["environment_target"] = events[0]["environment_target"]
    malformed = replace(evolving, events=np.ascontiguousarray(events))
    result = EvoGridAdaptiveResponse().score(malformed)
    assert result.status == "unsupported"
    assert result.reason == (
        "adaptive response requires exactly one environment target change"
    )


def test_behavioral_metric_config_matches_adapters() -> None:
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/metrics/evogrid_behavioral.json").read_text())
    metrics = evogrid_behavioral_metrics()
    assert config["renderer_inputs_allowed"] is False
    assert [record["metric_id"] for record in config["metrics"]] == [
        metric.metric_id for metric in metrics
    ]
    assert [record["metric_version"] for record in config["metrics"]] == [
        metric.version for metric in metrics
    ]
    assert [record["required_fields"] for record in config["metrics"]] == [
        sorted(metric.required_fields) for metric in metrics
    ]


def test_v2_detects_burst_hidden_between_declared_samples() -> None:
    frozen = next(
        item for item in build_evogrid_panel(101) if item.condition_id == "frozen"
    )
    states = frozen.states.copy()
    rows, columns = np.indices(states.shape[1:])
    states[1] = ((rows * 5 + columns * 7) % 16).astype(states.dtype)
    attacked = replace(frozen, states=np.ascontiguousarray(states))

    v1_baseline = EvoGridStateDynamicsNovelty().score(frozen)
    v1_attacked = EvoGridStateDynamicsNovelty().score(attacked)
    v2_baseline = EvoGridStateDynamicsNoveltyV2().score(frozen)
    v2_attacked = EvoGridStateDynamicsNoveltyV2().score(attacked)
    assert v1_baseline.score == v1_attacked.score == 0.0
    assert v2_baseline.score == 0.0
    assert v2_attacked.score is not None and v2_attacked.score > 0.0
    assert v2_attacked.components["all_step_historical_novelty"] > 0.0
    assert v2_attacked.components["declared_sample_historical_novelty"] == 0.0


def test_v2_adaptive_response_rejects_event_state_contradictions() -> None:
    evolving = build_evogrid_panel(101)[0]
    assert evolving.events is not None
    metric = EvoGridAdaptiveResponseV2()

    retimed_events = evolving.events.copy()
    retimed_events["environment_target"] = retimed_events[0]["environment_target"]
    retimed_events[58:]["environment_target"] = evolving.events[-1][
        "environment_target"
    ]
    retimed = metric.score(
        replace(evolving, events=np.ascontiguousarray(retimed_events))
    )
    assert retimed.status == "unsupported"
    assert retimed.reason == (
        "event environment targets disagree with frozen world_config"
    )

    reward_events = evolving.events.copy()
    reward_events[-8:]["mean_reward"] = np.float32(1.02)
    falsified_reward = metric.score(
        replace(evolving, events=np.ascontiguousarray(reward_events))
    )
    assert falsified_reward.status == "unsupported"
    assert falsified_reward.reason == (
        "event mean rewards disagree with scientific states and world_config"
    )

    genome_events = evolving.events.copy()
    genome_events[20]["mean_genome"] += np.float32(0.1)
    falsified_genome = metric.score(
        replace(evolving, events=np.ascontiguousarray(genome_events))
    )
    assert falsified_genome.status == "unsupported"
    assert falsified_genome.reason == (
        "event mean genomes disagree with scientific states"
    )


def test_v2_behavioral_metric_config_matches_adapters() -> None:
    root = Path(__file__).resolve().parents[1]
    config = json.loads(
        (root / "configs/metrics/evogrid_behavioral_v0.2.json").read_text()
    )
    metrics = evogrid_behavioral_metrics_v2()
    assert config["renderer_inputs_allowed"] is False
    assert [record["metric_id"] for record in config["metrics"]] == [
        metric.metric_id for metric in metrics
    ]
    assert [record["metric_version"] for record in config["metrics"]] == [
        metric.version for metric in metrics
    ]
    assert [record["required_fields"] for record in config["metrics"]] == [
        sorted(metric.required_fields) for metric in metrics
    ]
