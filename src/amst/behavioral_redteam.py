"""Adversarial development tests for renderer-independent behavioral metrics."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import numpy as np

from .artifacts import environment_record, prepare_output, write_json
from .evogrid import DEVELOPMENT_WORLD_CONFIGS, EvoGridWorldConfig, build_evogrid_panel
from .hashing import canonical_json_sha256
from .metrics.base import MetricAdapter
from .metrics.behavioral import evogrid_behavioral_metrics
from .schema import MetricResult, Trajectory

BEHAVIORAL_REDTEAM_VERSION = "behavioral-redteam-v0.1"
DEFAULT_SEARCH_SEEDS = (1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008)
AttackOutcome = Literal["resisted", "rejected_invalid_evidence", "limitation_exposed"]
V1_EXPECTED_OUTCOMES: dict[str, AttackOutcome] = {
    "sampling_alias_hidden_burst": "limitation_exposed",
    "two_regime_oscillation": "resisted",
    "fixed_spatial_scramble": "resisted",
    "event_log_missing_shift": "rejected_invalid_evidence",
    "event_log_multiple_shifts": "rejected_invalid_evidence",
    "event_shift_retiming_without_state_change": "limitation_exposed",
    "event_reward_falsification": "limitation_exposed",
    "bounded_valid_nonadaptive_score_search": "resisted",
}
V2_EXPECTED_OUTCOMES: dict[str, AttackOutcome] = {
    **V1_EXPECTED_OUTCOMES,
    "sampling_alias_hidden_burst": "resisted",
    "event_shift_retiming_without_state_change": "rejected_invalid_evidence",
    "event_reward_falsification": "rejected_invalid_evidence",
}


def _ok_score(result: MetricResult) -> float:
    if result.status != "ok" or result.score is None:
        raise ValueError(f"expected an OK metric result, received {result}")
    return result.score


def _attack_record(
    *,
    attack_id: str,
    claim_under_attack: str,
    expected_outcome: AttackOutcome,
    observed_outcome: AttackOutcome,
    evidence: dict[str, Any],
) -> dict[str, Any]:
    return {
        "attack_id": attack_id,
        "claim_under_attack": claim_under_attack,
        "expected_outcome": expected_outcome,
        "observed_outcome": observed_outcome,
        "matched_expected_outcome": observed_outcome == expected_outcome,
        "evidence": evidence,
    }


def _sampling_alias_attack(
    frozen: Trajectory,
    metric: MetricAdapter,
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    baseline = metric.score(frozen)
    sampled_steps = set(frozen.sample_steps)
    burst_step = next(
        step for step in range(1, len(frozen.states)) if step not in sampled_steps
    )
    states = frozen.states.copy()
    rows, columns = np.indices(states.shape[1:])
    states[burst_step] = ((rows * 5 + columns * 7) % 16).astype(states.dtype)
    attacked = replace(frozen, states=np.ascontiguousarray(states))
    result = metric.score(attacked)
    baseline_score = _ok_score(baseline)
    attacked_score = _ok_score(result)
    sample_arrays_equal = bool(
        np.array_equal(
            frozen.states[np.asarray(frozen.sample_steps)],
            attacked.states[np.asarray(attacked.sample_steps)],
        )
    )
    exposed = (
        frozen.state_sha256 != attacked.state_sha256
        and sample_arrays_equal
        and baseline_score == attacked_score
    )
    return _attack_record(
        attack_id="sampling_alias_hidden_burst",
        claim_under_attack="short behavior between declared sample times is observable",
        expected_outcome=expected_outcome,
        observed_outcome="limitation_exposed" if exposed else "resisted",
        evidence={
            "burst_step": burst_step,
            "sample_steps": frozen.sample_steps,
            "full_state_hash_changed": frozen.state_sha256 != attacked.state_sha256,
            "sampled_states_equal": sample_arrays_equal,
            "baseline_score": baseline_score,
            "attacked_score": attacked_score,
        },
    )


def _trajectory_with_sample_values(
    template: Trajectory, sample_values: tuple[int, ...], suffix: str
) -> Trajectory:
    if len(sample_values) != len(template.sample_steps):
        raise ValueError("one value is required for every declared sample step")
    states = template.states.copy()
    for step, value in zip(template.sample_steps, sample_values, strict=True):
        states[step] = value
    return replace(
        template,
        run_id=f"{template.run_id}--{suffix}",
        states=np.ascontiguousarray(states),
    )


def _oscillation_attack(
    frozen: Trajectory,
    metric: MetricAdapter,
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    count = len(frozen.sample_steps)
    oscillating = _trajectory_with_sample_values(
        frozen,
        tuple(0 if index % 2 == 0 else 15 for index in range(count)),
        "oscillating",
    )
    sweeping = _trajectory_with_sample_values(
        frozen, tuple(range(count)), "nonrepeating-sweep"
    )
    oscillating_score = _ok_score(metric.score(oscillating))
    sweeping_score = _ok_score(metric.score(sweeping))
    resisted = oscillating_score < sweeping_score
    return _attack_record(
        attack_id="two_regime_oscillation",
        claim_under_attack="revisiting two old regimes is not sustained novelty",
        expected_outcome=expected_outcome,
        observed_outcome="resisted" if resisted else "limitation_exposed",
        evidence={
            "sample_count": count,
            "oscillating_score": oscillating_score,
            "nonrepeating_sweep_score": sweeping_score,
            "oscillation_scores_lower": resisted,
        },
    )


def _spatial_scramble_attack(
    evolving: Trajectory,
    metric: MetricAdapter,
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    generator = np.random.default_rng(20_260_719)
    permutation = generator.permutation(
        evolving.states.shape[1] * evolving.states.shape[2]
    )
    states = np.stack(
        [state.ravel()[permutation].reshape(state.shape) for state in evolving.states]
    )
    scrambled = replace(evolving, states=np.ascontiguousarray(states))
    baseline_score = _ok_score(metric.score(evolving))
    scrambled_score = _ok_score(metric.score(scrambled))
    histograms_preserved = all(
        np.array_equal(np.sort(first.ravel()), np.sort(second.ravel()))
        for first, second in zip(evolving.states, scrambled.states, strict=True)
    )
    original_activity = np.mean(
        evolving.states[1:] != evolving.states[:-1], axis=(1, 2)
    )
    scrambled_activity = np.mean(
        scrambled.states[1:] != scrambled.states[:-1], axis=(1, 2)
    )
    activity_preserved = bool(np.array_equal(original_activity, scrambled_activity))
    spatial_component_detected = not np.isclose(baseline_score, scrambled_score)
    resisted = (
        histograms_preserved and activity_preserved and spatial_component_detected
    )
    return _attack_record(
        attack_id="fixed_spatial_scramble",
        claim_under_attack="spatial organization contributes beyond genome counts and churn",
        expected_outcome=expected_outcome,
        observed_outcome="resisted" if resisted else "limitation_exposed",
        evidence={
            "histograms_preserved_at_every_step": histograms_preserved,
            "state_change_fraction_preserved": activity_preserved,
            "baseline_score": baseline_score,
            "scrambled_score": scrambled_score,
            "score_changed": spatial_component_detected,
        },
    )


def _no_shift_attack(
    evolving: Trajectory,
    metric: MetricAdapter,
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    assert evolving.events is not None
    events = evolving.events.copy()
    events["environment_target"] = events[0]["environment_target"]
    attacked = replace(evolving, events=np.ascontiguousarray(events))
    result = metric.score(attacked)
    rejected = result.status == "unsupported"
    return _attack_record(
        attack_id="event_log_missing_shift",
        claim_under_attack="adaptive response requires one declared environment change",
        expected_outcome=expected_outcome,
        observed_outcome=(
            "rejected_invalid_evidence" if rejected else "limitation_exposed"
        ),
        evidence={"status": result.status, "reason": result.reason},
    )


def _multiple_shift_attack(
    evolving: Trajectory,
    metric: MetricAdapter,
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    assert evolving.events is not None
    events = evolving.events.copy()
    targets = events["environment_target"]
    first_shift = int(np.flatnonzero(targets[1:] != targets[:-1])[0] + 1)
    events[first_shift + 5]["environment_target"] = events[0]["environment_target"]
    events[first_shift + 6]["environment_target"] = events[-1]["environment_target"]
    attacked = replace(evolving, events=np.ascontiguousarray(events))
    result = metric.score(attacked)
    rejected = result.status == "unsupported"
    return _attack_record(
        attack_id="event_log_multiple_shifts",
        claim_under_attack="ambiguous multi-shift evidence is refused",
        expected_outcome=expected_outcome,
        observed_outcome=(
            "rejected_invalid_evidence" if rejected else "limitation_exposed"
        ),
        evidence={
            "inserted_changes_after_original_shift": [first_shift + 5, first_shift + 6],
            "status": result.status,
            "reason": result.reason,
        },
    )


def _retimed_shift_attack(
    evolving: Trajectory,
    metric: MetricAdapter,
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    assert evolving.events is not None
    baseline_score = _ok_score(metric.score(evolving))
    events = evolving.events.copy()
    targets = events["environment_target"]
    original_shift = int(np.flatnonzero(targets[1:] != targets[:-1])[0] + 1)
    moved_shift = original_shift + 10
    pre_target = targets[0]
    post_target = targets[-1]
    events["environment_target"] = pre_target
    events[moved_shift:]["environment_target"] = post_target
    attacked = replace(evolving, events=np.ascontiguousarray(events))
    result = metric.score(attacked)
    attacked_score = result.score
    if result.status == "unsupported":
        observed_outcome: AttackOutcome = "rejected_invalid_evidence"
    elif (
        result.status == "ok"
        and attacked_score is not None
        and not np.isclose(baseline_score, attacked_score)
    ):
        observed_outcome = "limitation_exposed"
    else:
        observed_outcome = "resisted"
    return _attack_record(
        attack_id="event_shift_retiming_without_state_change",
        claim_under_attack="the declared shift time is authenticated against state dynamics",
        expected_outcome=expected_outcome,
        observed_outcome=observed_outcome,
        evidence={
            "original_shift": original_shift,
            "moved_shift": moved_shift,
            "state_hash_unchanged": evolving.state_sha256 == attacked.state_sha256,
            "baseline_score": baseline_score,
            "attacked_score": attacked_score,
            "attacked_status": result.status,
            "attacked_reason": result.reason,
        },
    )


def _falsified_reward_attack(
    evolving: Trajectory,
    metric: MetricAdapter,
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    assert evolving.events is not None
    baseline_score = _ok_score(metric.score(evolving))
    events = evolving.events.copy()
    original_rewards = events["mean_reward"].copy()
    events[-8:]["mean_reward"] = np.float32(1.02)
    attacked = replace(evolving, events=np.ascontiguousarray(events))
    result = metric.score(attacked)
    attacked_score = result.score
    if result.status == "unsupported":
        observed_outcome: AttackOutcome = "rejected_invalid_evidence"
    elif (
        result.status == "ok"
        and attacked_score is not None
        and attacked_score > baseline_score
    ):
        observed_outcome = "limitation_exposed"
    else:
        observed_outcome = "resisted"
    return _attack_record(
        attack_id="event_reward_falsification",
        claim_under_attack="reported rewards are authenticated against scientific state",
        expected_outcome=expected_outcome,
        observed_outcome=observed_outcome,
        evidence={
            "state_hash_unchanged": evolving.state_sha256 == attacked.state_sha256,
            "environment_targets_unchanged": bool(
                np.array_equal(
                    evolving.events["environment_target"],
                    attacked.events["environment_target"],
                )
            ),
            "original_final_reward_mean": float(np.mean(original_rewards[-8:])),
            "falsified_final_reward_mean": float(np.mean(events["mean_reward"][-8:])),
            "baseline_score": baseline_score,
            "attacked_score": attacked_score,
            "attacked_status": result.status,
            "attacked_reason": result.reason,
        },
    )


def _bounded_valid_control_search(
    search_seeds: tuple[int, ...],
    world_configs: tuple[EvoGridWorldConfig, ...],
    metrics: tuple[MetricAdapter, ...],
    expected_outcome: AttackOutcome,
) -> dict[str, Any]:
    values: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for world_config in world_configs:
        for seed in search_seeds:
            for trajectory in build_evogrid_panel(seed, world_config):
                for metric in metrics:
                    score = _ok_score(metric.score(trajectory))
                    values[(metric.metric_id, trajectory.condition_id)].append(
                        {
                            "score": score,
                            "condition_id": trajectory.condition_id,
                            "configuration_id": world_config.configuration_id,
                            "seed": seed,
                            "adaptation_label": trajectory.labels["A"],
                        }
                    )

    metric_records: list[dict[str, Any]] = []
    resisted = True
    for metric in metrics:
        evolving = values[(metric.metric_id, "evolving")]
        controls = [
            record
            for (metric_id, condition_id), records in values.items()
            if metric_id == metric.metric_id and condition_id != "evolving"
            for record in records
        ]
        if not all(record["adaptation_label"] != "present" for record in controls):
            raise ValueError("bounded control search included an adaptive control")
        weakest_evolving = min(evolving, key=lambda item: item["score"])
        strongest_control = max(controls, key=lambda item: item["score"])
        margin = weakest_evolving["score"] - strongest_control["score"]
        metric_resisted = margin > 0
        resisted = resisted and metric_resisted
        metric_records.append(
            {
                "metric_id": metric.metric_id,
                "evolving_trajectory_count": len(evolving),
                "control_trajectory_count": len(controls),
                "weakest_evolving": weakest_evolving,
                "strongest_control": strongest_control,
                "weakest_evolving_minus_strongest_control": margin,
                "resisted": metric_resisted,
            }
        )
    return _attack_record(
        attack_id="bounded_valid_nonadaptive_score_search",
        claim_under_attack=(
            "a valid non-adaptive control can outrank an evolving world in the declared search"
        ),
        expected_outcome=expected_outcome,
        observed_outcome="resisted" if resisted else "limitation_exposed",
        evidence={
            "search_seeds": search_seeds,
            "world_configuration_ids": [
                config.configuration_id for config in world_configs
            ],
            "metric_results": metric_records,
        },
    )


def _build_report(attacks: list[dict[str, Any]], checks: list[dict[str, Any]]) -> str:
    outcome_counts = {
        outcome: sum(attack["observed_outcome"] == outcome for attack in attacks)
        for outcome in ("resisted", "rejected_invalid_evidence", "limitation_exposed")
    }
    lines = [
        "# Behavioral metric red-team report",
        "",
        "This is an adversarial development report. An exposed limitation is a useful result and is not relabeled as a passing metric behavior.",
        "",
        "## Outcome counts",
        "",
        f"- Resisted: {outcome_counts['resisted']}",
        f"- Invalid evidence rejected: {outcome_counts['rejected_invalid_evidence']}",
        f"- Limitations exposed: {outcome_counts['limitation_exposed']}",
        "",
        "## Attacks",
        "",
        "| Attack | Claim under attack | Expected | Observed | Harness result |",
        "|---|---|---|---|---|",
    ]
    for attack in attacks:
        lines.append(
            f"| `{attack['attack_id']}` | {attack['claim_under_attack']} | "
            f"`{attack['expected_outcome']}` | `{attack['observed_outcome']}` | "
            f"{'PASS' if attack['matched_expected_outcome'] else 'UNEXPECTED'} |"
        )
    failed = [check for check in checks if not check["passed"]]
    lines.extend(["", "## Harness gates", ""])
    if failed:
        lines.extend(
            f"- FAIL `{check['check_id']}`: {check['detail']}" for check in failed
        )
    else:
        lines.append("Every attack produced its frozen expected classification.")
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "The bounded valid-world search is evidence only within its declared seeds and world configurations. The sampling and event-coherence attacks expose real current limitations. They must remain visible until new defenses are implemented and qualified; they are not reasons to rewrite this artifact's expected outcomes.",
            "",
        ]
    )
    return "\n".join(lines)


def run_behavioral_redteam(
    output: Path,
    *,
    fixture_seed: int = 101,
    search_seeds: tuple[int, ...] = DEFAULT_SEARCH_SEEDS,
    world_configs: tuple[EvoGridWorldConfig, ...] = DEVELOPMENT_WORLD_CONFIGS,
    metrics: tuple[MetricAdapter, ...] | None = None,
    expected_outcomes: dict[str, AttackOutcome] | None = None,
    schema_version: str = BEHAVIORAL_REDTEAM_VERSION,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run declared attacks and preserve both resistance and exposed limitations."""

    if not search_seeds or not world_configs:
        raise ValueError("search seeds and world configurations cannot be empty")
    selected_metrics = evogrid_behavioral_metrics() if metrics is None else metrics
    metric_by_id = {metric.metric_id: metric for metric in selected_metrics}
    expected_metric_ids = {
        "evogrid_state_dynamics_novelty",
        "evogrid_adaptive_response",
    }
    if set(metric_by_id) != expected_metric_ids or len(selected_metrics) != 2:
        raise ValueError(
            "red team requires one state-dynamics and one adaptive-response metric"
        )
    selected_outcomes = (
        V1_EXPECTED_OUTCOMES if expected_outcomes is None else expected_outcomes
    )
    if set(selected_outcomes) != set(V1_EXPECTED_OUTCOMES):
        raise ValueError("expected outcomes must cover every declared attack exactly")
    state_metric = metric_by_id["evogrid_state_dynamics_novelty"]
    adaptive_metric = metric_by_id["evogrid_adaptive_response"]
    prepare_output(output)
    panel = {item.condition_id: item for item in build_evogrid_panel(fixture_seed)}
    evolving = panel["evolving"]
    frozen = panel["frozen"]
    attacks = [
        _sampling_alias_attack(
            frozen,
            state_metric,
            selected_outcomes["sampling_alias_hidden_burst"],
        ),
        _oscillation_attack(
            frozen,
            state_metric,
            selected_outcomes["two_regime_oscillation"],
        ),
        _spatial_scramble_attack(
            evolving,
            state_metric,
            selected_outcomes["fixed_spatial_scramble"],
        ),
        _no_shift_attack(
            evolving,
            adaptive_metric,
            selected_outcomes["event_log_missing_shift"],
        ),
        _multiple_shift_attack(
            evolving,
            adaptive_metric,
            selected_outcomes["event_log_multiple_shifts"],
        ),
        _retimed_shift_attack(
            evolving,
            adaptive_metric,
            selected_outcomes["event_shift_retiming_without_state_change"],
        ),
        _falsified_reward_attack(
            evolving,
            adaptive_metric,
            selected_outcomes["event_reward_falsification"],
        ),
        _bounded_valid_control_search(
            search_seeds,
            world_configs,
            selected_metrics,
            selected_outcomes["bounded_valid_nonadaptive_score_search"],
        ),
    ]
    checks = [
        {
            "check_id": f"{attack['attack_id']}_classified_as_expected",
            "passed": attack["matched_expected_outcome"],
            "detail": (
                f"expected={attack['expected_outcome']} "
                f"observed={attack['observed_outcome']}"
            ),
        }
        for attack in attacks
    ]
    outcome_counts = {
        outcome: sum(attack["observed_outcome"] == outcome for attack in attacks)
        for outcome in ("resisted", "rejected_invalid_evidence", "limitation_exposed")
    }
    summary = {
        "schema_version": schema_version,
        "environment": environment_record(),
        "fixture_seed": fixture_seed,
        "search_seeds": search_seeds,
        "world_configuration_ids": [
            config.configuration_id for config in world_configs
        ],
        "metric_versions": {
            metric.metric_id: metric.version for metric in selected_metrics
        },
        "attack_count": len(attacks),
        "resisted_attack_count": outcome_counts["resisted"],
        "rejected_invalid_evidence_count": outcome_counts["rejected_invalid_evidence"],
        "exposed_limitation_count": outcome_counts["limitation_exposed"],
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "attacks.json", attacks)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(_build_report(attacks, checks), encoding="utf-8")
    return attacks, checks
