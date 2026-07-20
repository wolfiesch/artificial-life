"""Beacon-derived, tuning-withheld qualification for behavioral metrics v0.2."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from .artifacts import (
    environment_record,
    prepare_output,
    result_record,
    write_json,
    write_trajectory,
)
from .behavioral_evaluate import _condition_means, _result_lookup
from .evaluate import score_all
from .evogrid import (
    CONDITIONS,
    DEVELOPMENT_WORLD_CONFIGS,
    EVOGRID_VERSION,
    EXPECTED_LABELS,
    SAMPLE_STEPS,
    EvoGridWorldConfig,
    build_evogrid_panel,
)
from .hashing import canonical_json_sha256
from .metrics.behavioral import evogrid_behavioral_metrics_v2
from .statistics import build_paired_analysis
from .visual_qualification import freeze_commit_record, verify_beacon_record

QUALIFICATION_SCHEMA_VERSION = "behavioral-qualification-v0.2"
COHORT_SCHEMA_VERSION = "behavioral-qualification-cohort-v0.2"
COHORT_DERIVATION_DOMAIN = "amst-behavioral-qualification-cohort-v0.2"


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _draw(randomness: str, candidate: int, field: str) -> int:
    payload = f"{COHORT_DERIVATION_DOMAIN}|{randomness}|{candidate}|{field}"
    return int.from_bytes(hashlib.sha256(payload.encode("utf-8")).digest()[:8], "big")


def _parameter_key(record: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(
        record[field] for field in sorted(record) if field != "configuration_id"
    )


def derive_behavioral_qualification_cohort(
    freeze: dict[str, Any], beacon: dict[str, Any]
) -> dict[str, Any]:
    """Derive new world configurations and seeds without looking at outcomes."""

    cohort = freeze["cohort"]
    values = cohort["parameter_values"]
    configuration_count = int(cohort["configuration_count"])
    seeds_per_configuration = int(cohort["seeds_per_configuration"])
    randomness = str(beacon["randomness"])
    development_keys = {
        _parameter_key(asdict(configuration))
        for configuration in DEVELOPMENT_WORLD_CONFIGS
    }
    seen_parameters: set[tuple[Any, ...]] = set()
    seen_seeds: set[int] = set()
    configurations: list[dict[str, Any]] = []
    candidate = 0
    while len(configurations) < configuration_count:
        selected = {
            field: options[_draw(randomness, candidate, field) % len(options)]
            for field, options in values.items()
        }
        pre_shift_target = int(selected["pre_shift_target"])
        target_delta = int(selected.pop("target_delta"))
        configuration_id = (
            f"behavioral_qualification_{len(configurations):02d}_"
            f"{hashlib.sha256(f'{randomness}|configuration|{candidate}'.encode()).hexdigest()[:10]}"
        )
        world_config = EvoGridWorldConfig(
            configuration_id=configuration_id,
            shift_step=int(selected["shift_step"]),
            pre_shift_target=pre_shift_target,
            post_shift_target=pre_shift_target + target_delta,
            reward_sigma=float(selected["reward_sigma"]),
            selection_power=float(selected["selection_power"]),
            step_mutation_rate_multiplier=float(
                selected["step_mutation_rate_multiplier"]
            ),
            initial_center=pre_shift_target,
            initial_radius=int(cohort["initial_radius"]),
        )
        world_record = asdict(world_config)
        parameter_key = _parameter_key(world_record)
        if parameter_key in seen_parameters or parameter_key in development_keys:
            candidate += 1
            continue
        seen_parameters.add(parameter_key)
        seeds = []
        for seed_slot in range(seeds_per_configuration):
            seed = 1 + (
                _draw(randomness, candidate, f"seed_{seed_slot}")
                % int(cohort["maximum_seed"])
            )
            if seed in seen_seeds:
                raise ValueError(
                    "derived seed collision; frozen derivation must not retry"
                )
            seen_seeds.add(seed)
            seeds.append(seed)
        configurations.append(
            {
                "configuration_index": len(configurations),
                "candidate_index": candidate,
                "world_config": world_record,
                "world_config_sha256": canonical_json_sha256(world_record),
                "seeds": seeds,
            }
        )
        candidate += 1

    manifest = {
        "schema_version": COHORT_SCHEMA_VERSION,
        "derivation_domain": COHORT_DERIVATION_DOMAIN,
        "lane": freeze["lane"],
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_chain_hash": beacon["chain_hash"],
        "beacon_round": beacon["round"],
        "beacon_randomness": randomness,
        "configuration_count": configuration_count,
        "seeds_per_configuration": seeds_per_configuration,
        "condition_ids": [condition.condition_id for condition in CONDITIONS],
        "configurations": configurations,
        "development_parameter_vectors_excluded": True,
        "performance_based_filtering": False,
    }
    manifest["cohort_manifest_sha256"] = canonical_json_sha256(manifest)
    return manifest


def behavioral_runtime_freeze_checks(
    freeze: dict[str, Any], repository: Path
) -> list[dict[str, Any]]:
    mismatches = {
        relative: {"expected": expected, "actual": _file_sha256(repository / relative)}
        for relative, expected in freeze["frozen_files"].items()
        if _file_sha256(repository / relative) != expected
    }
    observed_metrics = [
        {
            "metric_id": metric.metric_id,
            "metric_version": metric.version,
            "required_fields": sorted(metric.required_fields),
            "score_direction": metric.score_direction,
        }
        for metric in evogrid_behavioral_metrics_v2()
    ]
    return [
        {
            "check_id": "frozen_file_hashes_match",
            "passed": not mismatches,
            "detail": f"mismatches={mismatches}",
        },
        {
            "check_id": "frozen_behavioral_metric_contracts_match",
            "passed": observed_metrics == freeze["metrics"],
            "detail": f"metrics={observed_metrics}",
        },
        {
            "check_id": "frozen_simulator_contract_matches",
            "passed": (
                freeze["evogrid_version"] == EVOGRID_VERSION
                and freeze["sample_steps"] == list(SAMPLE_STEPS)
                and freeze["condition_ids"]
                == [condition.condition_id for condition in CONDITIONS]
            ),
            "detail": f"simulator={EVOGRID_VERSION} conditions={len(CONDITIONS)}",
        },
        {
            "check_id": "frozen_gate_policy_matches",
            "passed": freeze["gate_policy"]
            == {
                "require_all_metric_results_ok": True,
                "require_evolving_state_above_frozen_in_every_panel": True,
                "require_evolving_adaptive_above_every_control_in_every_panel": True,
                "require_global_evolving_floor_above_control_ceiling": True,
                "require_complete_paired_analysis": True,
            },
            "detail": f"policy={freeze['gate_policy']}",
        },
    ]


def _build_trajectories(cohort: dict[str, Any]) -> tuple[Any, ...]:
    trajectories = []
    for item in cohort["configurations"]:
        world_config = EvoGridWorldConfig(**item["world_config"])
        for seed in item["seeds"]:
            for trajectory in build_evogrid_panel(int(seed), world_config):
                trajectories.append(
                    replace(
                        trajectory,
                        metadata={
                            **trajectory.metadata,
                            "qualification_lane": cohort["lane"],
                            "qualification_beacon_round": cohort["beacon_round"],
                            "qualification_cohort_manifest_sha256": cohort[
                                "cohort_manifest_sha256"
                            ],
                            "qualification_world_config_sha256": item[
                                "world_config_sha256"
                            ],
                        },
                    )
                )
    return tuple(trajectories)


def _qualification_checks(
    freeze: dict[str, Any],
    cohort: dict[str, Any],
    trajectories: tuple[Any, ...],
    results: list[Any],
    analysis: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, float]]]:
    metrics = evogrid_behavioral_metrics_v2()
    lookup = _result_lookup(results)
    by_panel: dict[tuple[str, int], dict[str, Any]] = {}
    configuration_hashes = {
        item["world_config"]["configuration_id"]: item["world_config_sha256"]
        for item in cohort["configurations"]
    }
    bindings_match = True
    labels_match = True
    for trajectory in trajectories:
        configuration_id = str(trajectory.metadata["configuration_id"])
        expected_hash = configuration_hashes[configuration_id]
        observed_hash = canonical_json_sha256(trajectory.metadata["world_config"])
        bindings_match &= (
            observed_hash == expected_hash
            and trajectory.metadata.get("qualification_world_config_sha256")
            == expected_hash
            and trajectory.metadata.get("qualification_cohort_manifest_sha256")
            == cohort["cohort_manifest_sha256"]
        )
        labels_match &= all(
            trajectory.labels[key] == value
            for key, value in EXPECTED_LABELS[trajectory.condition_id].items()
        )
        by_panel.setdefault((configuration_id, trajectory.seed), {})[
            trajectory.condition_id
        ] = trajectory

    state_metric = "evogrid_state_dynamics_novelty"
    adaptive_metric = "evogrid_adaptive_response"
    state_panel_passes = 0
    adaptive_panel_passes = 0
    for panel in by_panel.values():
        evolving = panel["evolving"]
        frozen = panel["frozen"]
        evolving_state = lookup[(evolving.run_id, state_metric)].score
        frozen_state = lookup[(frozen.run_id, state_metric)].score
        if evolving_state is not None and frozen_state is not None:
            state_panel_passes += evolving_state > frozen_state
        evolving_adaptive = lookup[(evolving.run_id, adaptive_metric)].score
        control_adaptive = [
            lookup[(trajectory.run_id, adaptive_metric)].score
            for condition, trajectory in panel.items()
            if condition != "evolving"
        ]
        if evolving_adaptive is not None and all(
            score is not None for score in control_adaptive
        ):
            adaptive_panel_passes += all(
                evolving_adaptive > float(score) for score in control_adaptive
            )

    condition_by_run = {
        trajectory.run_id: trajectory.condition_id for trajectory in trajectories
    }
    boundaries: dict[str, dict[str, float]] = {}
    for metric_id in (state_metric, adaptive_metric):
        evolving_scores = [
            float(result.score)
            for result in results
            if result.metric_id == metric_id
            and result.status == "ok"
            and result.score is not None
            and condition_by_run[result.run_id] == "evolving"
        ]
        control_scores = [
            float(result.score)
            for result in results
            if result.metric_id == metric_id
            and result.status == "ok"
            and result.score is not None
            and condition_by_run[result.run_id] != "evolving"
        ]
        boundaries[metric_id] = {
            "weakest_evolving": min(evolving_scores),
            "strongest_control": max(control_scores),
            "safety_margin": min(evolving_scores) - max(control_scores),
        }

    measures = [
        measure
        for comparison in analysis["comparisons"]
        for measure in comparison["measures"]
    ]
    expected_trajectories = (
        freeze["cohort"]["configuration_count"]
        * freeze["cohort"]["seeds_per_configuration"]
        * len(CONDITIONS)
    )
    checks = [
        {
            "check_id": "qualification_cohort_complete",
            "passed": len(trajectories) == expected_trajectories,
            "detail": f"trajectories={len(trajectories)} expected={expected_trajectories}",
        },
        {
            "check_id": "qualification_world_configurations_are_bound",
            "passed": bindings_match,
            "detail": f"trajectories={len(trajectories)}",
        },
        {
            "check_id": "qualification_causal_labels_hold",
            "passed": labels_match,
            "detail": f"trajectories={len(trajectories)}",
        },
        {
            "check_id": "qualification_metric_matrix_complete",
            "passed": len(results) == len(trajectories) * len(metrics),
            "detail": f"results={len(results)} expected={len(trajectories) * len(metrics)}",
        },
        {
            "check_id": "qualification_metrics_have_no_errors",
            "passed": all(result.status == "ok" for result in results),
            "detail": f"non_ok={sum(result.status != 'ok' for result in results)}",
        },
        {
            "check_id": "state_dynamics_separates_evolving_from_frozen_everywhere",
            "passed": state_panel_passes == len(by_panel),
            "detail": f"panels={state_panel_passes}/{len(by_panel)}",
        },
        {
            "check_id": "adaptive_response_separates_evolving_from_all_controls_everywhere",
            "passed": adaptive_panel_passes == len(by_panel),
            "detail": f"panels={adaptive_panel_passes}/{len(by_panel)}",
        },
        {
            "check_id": "state_dynamics_global_evolving_floor_above_control_ceiling",
            "passed": boundaries[state_metric]["safety_margin"] > 0,
            "detail": f"boundary={boundaries[state_metric]}",
        },
        {
            "check_id": "adaptive_response_global_evolving_floor_above_control_ceiling",
            "passed": boundaries[adaptive_metric]["safety_margin"] > 0,
            "detail": f"boundary={boundaries[adaptive_metric]}",
        },
        {
            "check_id": "qualification_paired_analysis_complete",
            "passed": bool(measures)
            and all(
                measure["configuration_count"]
                == freeze["cohort"]["configuration_count"]
                for measure in measures
            ),
            "detail": f"measures={len(measures)}",
        },
    ]
    return checks, boundaries


def _report(
    freeze: dict[str, Any],
    beacon: dict[str, Any],
    cohort: dict[str, Any],
    summary: dict[str, Any],
    condition_means: dict[str, dict[str, float]],
    checks: list[dict[str, Any]],
) -> str:
    failed = [check for check in checks if not check["passed"]]
    lines = [
        "# Beacon-derived behavioral qualification v0.2",
        "",
        "This is a public-beacon-derived, tuning-withheld qualification. It is not collaborator-hidden or sealed confirmation.",
        "",
        "## Frozen execution",
        "",
        f"- Lane: `{freeze['lane']}`",
        f"- drand round: `{beacon['round']}`",
        f"- Cohort manifest: `{cohort['cohort_manifest_sha256']}`",
        f"- World configurations: {summary['configuration_count']}",
        f"- Seeds per configuration: {summary['seeds_per_configuration']}",
        f"- Trajectories: {summary['trajectory_count']}",
        f"- Metric results: {summary['metric_result_count']}",
        "- No world or seed was removed or replaced after outcomes were observed.",
        "",
        "## Mean scores by condition",
        "",
        "| Condition | State dynamics novelty | Adaptive response |",
        "|---|---:|---:|",
    ]
    for condition, values in condition_means.items():
        lines.append(
            f"| `{condition}` | {values['evogrid_state_dynamics_novelty']:.6f} | "
            f"{values['evogrid_adaptive_response']:.6f} |"
        )
    lines.extend(
        [
            "",
            "## Global boundaries",
            "",
            "| Metric | Weakest evolving | Strongest control | Safety margin |",
            "|---|---:|---:|---:|",
        ]
    )
    for metric_id, boundary in summary["control_boundaries"].items():
        lines.append(
            f"| `{metric_id}` | {boundary['weakest_evolving']:.6f} | "
            f"{boundary['strongest_control']:.6f} | {boundary['safety_margin']:.6f} |"
        )
    lines.extend(
        [
            "",
            "## Frozen gates",
            "",
            f"Passed: {len(checks) - len(failed)} / {len(checks)}",
            "",
        ]
    )
    if failed:
        lines.extend(
            f"- FAIL `{check['check_id']}`: {check['detail']}" for check in failed
        )
    else:
        lines.append("No frozen gate failed.")
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "The future beacon prevented choosing these worlds or seeds after seeing their results. Passing would support generalization within the frozen EvoGrid parameter range. It would not prove open-ended evolution, transfer to another artificial-life system, or performance on collaborator-hidden evidence.",
            "",
        ]
    )
    return "\n".join(lines)


def run_behavioral_qualification(
    output: Path, *, freeze_path: Path, beacon_path: Path
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    repository = Path(__file__).resolve().parents[2]
    freeze = _read_json(freeze_path)
    beacon = _read_json(beacon_path)
    freeze_checks = behavioral_runtime_freeze_checks(freeze, repository)
    beacon_checks = verify_beacon_record(freeze, beacon)
    if not all(check["passed"] for check in freeze_checks + beacon_checks):
        raise ValueError("frozen runtime or beacon record does not match declaration")
    commit_record = freeze_commit_record(freeze_path, repository)
    expected_publish_time = int(freeze["beacon"]["genesis_time"]) + (
        int(freeze["beacon"]["target_round"]) - 1
    ) * int(freeze["beacon"]["period_seconds"])
    timing_check = {
        "check_id": "freeze_commit_precedes_beacon_round",
        "passed": commit_record["commit_unix_time"] < expected_publish_time,
        "detail": (
            f"freeze_commit_time={commit_record['commit_unix_time']} "
            f"beacon_publish_time={expected_publish_time}"
        ),
    }
    if not timing_check["passed"]:
        raise ValueError("freeze manifest was not committed before beacon publication")

    prepare_output(output)
    cohort = derive_behavioral_qualification_cohort(freeze, beacon)
    trajectories = _build_trajectories(cohort)
    metrics = evogrid_behavioral_metrics_v2()
    results = score_all(trajectories, metrics)
    analysis = build_paired_analysis(trajectories, results)
    qualification_checks, boundaries = _qualification_checks(
        freeze, cohort, trajectories, results, analysis
    )
    checks = freeze_checks + beacon_checks + [timing_check] + qualification_checks
    condition_means = _condition_means(trajectories, results)

    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    summary: dict[str, Any] = {
        "schema_version": QUALIFICATION_SCHEMA_VERSION,
        "lane": freeze["lane"],
        "control_level": freeze["control_level"],
        "environment": environment_record(),
        "freeze_manifest_commit": commit_record,
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_record_sha256": beacon["beacon_record_sha256"],
        "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
        "configuration_count": len(cohort["configurations"]),
        "seeds_per_configuration": freeze["cohort"]["seeds_per_configuration"],
        "condition_count": len(CONDITIONS),
        "trajectory_count": len(trajectories),
        "metric_result_count": len(results),
        "ok_metric_result_count": sum(result.status == "ok" for result in results),
        "non_ok_metric_result_count": sum(result.status != "ok" for result in results),
        "control_boundaries": boundaries,
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
        "fixture_manifest_hashes": {
            manifest["run_id"]: manifest["manifest_sha256"] for manifest in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "freeze_manifest.json", freeze)
    write_json(output / "beacon.json", beacon)
    write_json(output / "cohort_manifest.json", cohort)
    write_json(output / "scores.json", [result_record(result) for result in results])
    write_json(output / "paired_analysis.json", analysis)
    write_json(output / "condition_means.json", condition_means)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        _report(freeze, beacon, cohort, summary, condition_means, checks),
        encoding="utf-8",
    )
    return checks, summary
