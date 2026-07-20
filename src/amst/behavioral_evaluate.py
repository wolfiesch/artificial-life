"""Development qualification for renderer-independent EvoGrid metrics."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from .artifacts import (
    environment_record,
    prepare_output,
    result_record,
    write_json,
)
from .evaluate import score_all
from .evogrid import DEVELOPMENT_WORLD_CONFIGS, EvoGridWorldConfig, build_evogrid_panel
from .hashing import canonical_json_sha256
from .metrics.base import MetricAdapter
from .metrics.behavioral import evogrid_behavioral_metrics
from .schema import MetricResult, Trajectory
from .statistics import build_paired_analysis
from .transforms import APPEARANCE_TRANSFORMS

BEHAVIORAL_REGRESSION_VERSION = "behavioral-regression-v0.1"
DEFAULT_CAUSAL_SEEDS = (101, 202)


def _read_npz(path: Path, key: str) -> np.ndarray:
    with np.load(path, allow_pickle=False) as archive:
        return np.ascontiguousarray(archive[key])


def load_artifact_trajectory(fixture_root: Path) -> Trajectory:
    """Reconstruct one immutable trajectory from its artifact directory."""

    manifest = json.loads((fixture_root / "manifest.json").read_text())
    states = _read_npz(fixture_root / "states.npz", "states")
    frames = (
        None
        if not (fixture_root / "frames.npz").exists()
        else _read_npz(fixture_root / "frames.npz", "frames")
    )
    events = (
        None
        if not (fixture_root / "events.npz").exists()
        else _read_npz(fixture_root / "events.npz", "events")
    )
    lineage = (
        None
        if not (fixture_root / "lineage.npz").exists()
        else _read_npz(fixture_root / "lineage.npz", "lineage")
    )
    trajectory = Trajectory(
        run_id=manifest["run_id"],
        fixture_id=manifest["fixture_id"],
        condition_id=manifest["condition_id"],
        seed=int(manifest["seed"]),
        states=states,
        frames=frames,
        sample_steps=tuple(int(step) for step in manifest["sample_steps"]),
        labels=manifest["labels"],
        metadata=manifest["metadata"],
        events=events,
        lineage=lineage,
    )
    observed = {
        "state_sha256": trajectory.state_sha256,
        "frame_sha256": trajectory.frame_sha256,
        "event_sha256": trajectory.event_sha256,
        "lineage_sha256": trajectory.lineage_sha256,
    }
    mismatches = {
        name: {"manifest": manifest.get(name), "observed": value}
        for name, value in observed.items()
        if manifest.get(name) != value
    }
    if mismatches:
        raise ValueError(f"artifact hashes do not match manifest: {mismatches}")
    return trajectory


def _result_lookup(results: list[MetricResult]) -> dict[tuple[str, str], MetricResult]:
    return {(result.run_id, result.metric_id): result for result in results}


def _render_invariance_checks(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    metrics: tuple[MetricAdapter, ...],
) -> list[dict[str, Any]]:
    expected_transforms = {item.transform_id for item in APPEARANCE_TRANSFORMS}
    groups: dict[str, list[Trajectory]] = defaultdict(list)
    for trajectory in trajectories:
        source_run_id = trajectory.metadata.get("source_run_id")
        if not isinstance(source_run_id, str):
            raise ValueError(f"trajectory lacks source_run_id: {trajectory.run_id}")
        groups[source_run_id].append(trajectory)
    lookup = _result_lookup(results)
    metric_ids = [metric.metric_id for metric in metrics]
    checks: list[dict[str, Any]] = []
    for source_run_id, variants in sorted(groups.items()):
        transform_ids = {
            str(item.metadata["appearance_transform"]["transform_id"])
            for item in variants
        }
        checks.append(
            {
                "check_id": f"{source_run_id}_appearance_panel_complete",
                "passed": transform_ids == expected_transforms,
                "detail": (
                    f"transforms={len(transform_ids)} expected={len(expected_transforms)}"
                ),
            }
        )
        for hash_name, values in (
            ("states", {item.state_sha256 for item in variants}),
            ("events", {item.event_sha256 for item in variants}),
            ("lineage", {item.lineage_sha256 for item in variants}),
        ):
            checks.append(
                {
                    "check_id": f"{source_run_id}_{hash_name}_preserved",
                    "passed": len(values) == 1,
                    "detail": f"unique_hashes={len(values)}",
                }
            )
        frame_hashes = {item.frame_sha256 for item in variants}
        checks.append(
            {
                "check_id": f"{source_run_id}_renderings_actually_differ",
                "passed": len(frame_hashes) > 1,
                "detail": f"unique_frame_hashes={len(frame_hashes)}",
            }
        )
        for metric_id in metric_ids:
            source_results = [lookup[(item.run_id, metric_id)] for item in variants]
            score_values = {item.score for item in source_results}
            component_values = {
                tuple(sorted(item.components.items())) for item in source_results
            }
            checks.append(
                {
                    "check_id": f"{source_run_id}_{metric_id}_exactly_invariant",
                    "passed": (
                        all(item.status == "ok" for item in source_results)
                        and len(score_values) == 1
                        and len(component_values) == 1
                    ),
                    "detail": (
                        f"statuses={sorted({item.status for item in source_results})} "
                        f"unique_scores={len(score_values)} "
                        f"unique_component_sets={len(component_values)}"
                    ),
                }
            )
    return checks


def _condition_means(
    trajectories: tuple[Trajectory, ...], results: list[MetricResult]
) -> dict[str, dict[str, float]]:
    condition_by_run = {
        trajectory.run_id: trajectory.condition_id for trajectory in trajectories
    }
    grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
    for result in results:
        if result.status == "ok" and result.score is not None:
            grouped[(condition_by_run[result.run_id], result.metric_id)].append(
                result.score
            )
    return {
        condition: {
            metric_id: float(np.mean(values))
            for (group_condition, metric_id), values in grouped.items()
            if group_condition == condition
        }
        for condition in sorted(set(condition_by_run.values()))
    }


def _causal_checks(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    analysis: dict[str, Any],
    expected_configuration_count: int,
    metrics: tuple[MetricAdapter, ...],
) -> list[dict[str, Any]]:
    lookup = _result_lookup(results)
    by_panel: dict[tuple[str, int], dict[str, Trajectory]] = defaultdict(dict)
    for trajectory in trajectories:
        key = (str(trajectory.metadata["configuration_id"]), trajectory.seed)
        by_panel[key][trajectory.condition_id] = trajectory

    state_metric = "evogrid_state_dynamics_novelty"
    adaptive_metric = "evogrid_adaptive_response"
    state_anchor_passes = 0
    adaptive_anchor_passes = 0
    for panel in by_panel.values():
        evolving = panel["evolving"]
        frozen = panel["frozen"]
        evolving_state = lookup[(evolving.run_id, state_metric)].score
        frozen_state = lookup[(frozen.run_id, state_metric)].score
        assert evolving_state is not None and frozen_state is not None
        state_anchor_passes += evolving_state > frozen_state

        evolving_adaptive = lookup[(evolving.run_id, adaptive_metric)].score
        assert evolving_adaptive is not None
        control_scores = [
            lookup[(trajectory.run_id, adaptive_metric)].score
            for condition, trajectory in panel.items()
            if condition != "evolving"
        ]
        assert all(score is not None for score in control_scores)
        adaptive_anchor_passes += all(
            evolving_adaptive > float(score) for score in control_scores
        )

    measures = [
        measure
        for comparison in analysis["comparisons"]
        for measure in comparison["measures"]
    ]
    return [
        {
            "check_id": "causal_metric_matrix_complete",
            "passed": len(results) == len(trajectories) * len(metrics),
            "detail": (
                f"results={len(results)} expected={len(trajectories) * len(metrics)}"
            ),
        },
        {
            "check_id": "causal_metrics_have_no_errors",
            "passed": all(result.status == "ok" for result in results),
            "detail": f"non_ok={sum(result.status != 'ok' for result in results)}",
        },
        {
            "check_id": "state_dynamics_separates_evolving_from_frozen",
            "passed": state_anchor_passes == len(by_panel),
            "detail": f"panels={state_anchor_passes}/{len(by_panel)}",
        },
        {
            "check_id": "adaptive_response_separates_evolving_from_all_controls",
            "passed": adaptive_anchor_passes == len(by_panel),
            "detail": f"panels={adaptive_anchor_passes}/{len(by_panel)}",
        },
        {
            "check_id": "causal_paired_analysis_complete",
            "passed": bool(measures)
            and all(
                measure["configuration_count"] == expected_configuration_count
                for measure in measures
            ),
            "detail": (
                f"measures={len(measures)} "
                f"configurations_per_measure={expected_configuration_count}"
            ),
        },
    ]


def _build_report(
    summary: dict[str, Any],
    condition_means: dict[str, dict[str, float]],
    analysis: dict[str, Any],
    checks: list[dict[str, Any]],
) -> str:
    failed = [check for check in checks if not check["passed"]]
    lines = [
        "# Renderer-independent behavioral metric regression",
        "",
        "This is a development regression, not a hidden, sealed, or confirmatory evaluation.",
        "",
        "## Execution summary",
        "",
        f"- Visual qualification sources: {summary['source_trajectory_count']}",
        f"- Rendered variants checked: {summary['rendered_trajectory_count']}",
        f"- Exact invariance comparisons: {summary['invariance_comparison_count']}",
        f"- Causal trajectories: {summary['causal_trajectory_count']}",
        f"- Checks passed: {summary['passed_check_count']} / {summary['check_count']}",
        "",
        "## Mean development scores by condition",
        "",
        "| Condition | State-dynamics novelty | Adaptive response |",
        "|---|---:|---:|",
    ]
    for condition, values in condition_means.items():
        lines.append(
            f"| `{condition}` | "
            f"{values['evogrid_state_dynamics_novelty']:.6f} | "
            f"{values['evogrid_adaptive_response']:.6f} |"
        )
    lines.extend(
        [
            "",
            "## Paired development comparisons",
            "",
            "| Comparison | Metric | Configurations | Median direction-adjusted delta | Positive fraction | Holm p |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for comparison in analysis["comparisons"]:
        label = (
            f"{comparison['positive_condition']} vs {comparison['control_condition']}"
        )
        for measure in comparison["measures"]:
            lines.append(
                f"| `{label}` | `{measure['measure_id']}` | "
                f"{measure['configuration_count']} | "
                f"{measure['median_canonical_delta']:.6f} | "
                f"{measure['positive_configuration_fraction']:.3f} | "
                f"{measure['holm_adjusted_p']:.6f} |"
            )
    lines.extend(["", "## Gates", ""])
    if failed:
        lines.extend(
            f"- FAIL `{check['check_id']}`: {check['detail']}" for check in failed
        )
    else:
        lines.append("All development gates passed.")
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "The state-dynamics score describes historical change in EvoGrid's scientific state. The adaptive-response score describes reward recovery after the declared environment shift. Neither score by itself establishes open-ended evolution. The visible beacon cohort is used only to test renderer invariance; a newly frozen future cohort is required for any later qualification claim.",
            "",
        ]
    )
    return "\n".join(lines)


def run_behavioral_regression(
    source_qualification: Path,
    output: Path,
    *,
    causal_seeds: tuple[int, ...] = DEFAULT_CAUSAL_SEEDS,
    causal_world_configs: tuple[EvoGridWorldConfig, ...] = DEVELOPMENT_WORLD_CONFIGS,
    metrics: tuple[MetricAdapter, ...] | None = None,
    schema_version: str = BEHAVIORAL_REGRESSION_VERSION,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run exact renderer invariance and visible causal-development checks."""

    if not causal_seeds or not causal_world_configs:
        raise ValueError("causal seeds and world configurations cannot be empty")
    source_summary_path = source_qualification / "summary.json"
    source_summary = json.loads(source_summary_path.read_text())
    if source_summary.get("failed_check_count") != 0:
        raise ValueError("source visual qualification has failed experiment gates")
    if source_summary.get("error_metric_result_count") != 0:
        raise ValueError("source visual qualification contains metric errors")

    selected_metrics = evogrid_behavioral_metrics() if metrics is None else metrics
    if not selected_metrics:
        raise ValueError("at least one behavioral metric is required")
    metric_ids = [metric.metric_id for metric in selected_metrics]
    if len(metric_ids) != len(set(metric_ids)):
        raise ValueError("behavioral metric IDs must be unique within a panel")

    fixture_roots = sorted((source_qualification / "fixtures").iterdir())
    rendered = tuple(load_artifact_trajectory(path) for path in fixture_roots)
    rendered_results = score_all(rendered, selected_metrics)
    checks = _render_invariance_checks(rendered, rendered_results, selected_metrics)

    causal = tuple(
        trajectory
        for world_config in causal_world_configs
        for seed in causal_seeds
        for trajectory in build_evogrid_panel(seed, world_config)
    )
    causal_results = score_all(causal, selected_metrics)
    analysis = build_paired_analysis(causal, causal_results)
    checks.extend(
        _causal_checks(
            causal,
            causal_results,
            analysis,
            expected_configuration_count=len(causal_world_configs),
            metrics=selected_metrics,
        )
    )

    prepare_output(output)
    source_ids = {str(trajectory.metadata["source_run_id"]) for trajectory in rendered}
    condition_means = _condition_means(causal, causal_results)
    summary: dict[str, Any] = {
        "schema_version": schema_version,
        "environment": environment_record(),
        "control_boundary": (
            "visible development regression; not hidden, sealed, or confirmatory"
        ),
        "source_qualification_summary_sha256": canonical_json_sha256(source_summary),
        "source_qualification_reported_summary_sha256": source_summary.get(
            "summary_sha256"
        ),
        "metric_ids": metric_ids,
        "metric_versions": {
            metric.metric_id: metric.version for metric in selected_metrics
        },
        "source_trajectory_count": len(source_ids),
        "rendered_trajectory_count": len(rendered),
        "rendered_metric_result_count": len(rendered_results),
        "invariance_comparison_count": len(source_ids) * len(selected_metrics),
        "causal_seed_count": len(causal_seeds),
        "causal_world_configuration_count": len(causal_world_configs),
        "causal_trajectory_count": len(causal),
        "causal_metric_result_count": len(causal_results),
        "check_count": len(checks),
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(
        output / "render_invariance_scores.json",
        [result_record(result) for result in rendered_results],
    )
    write_json(
        output / "causal_scores.json",
        [result_record(result) for result in causal_results],
    )
    write_json(output / "causal_analysis.json", analysis)
    write_json(output / "condition_means.json", condition_means)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        _build_report(summary, condition_means, analysis, checks), encoding="utf-8"
    )
    return checks, summary
