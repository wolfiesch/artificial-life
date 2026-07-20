"""Appearance-only robustness qualification for frozen visual metrics."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from .artifacts import (
    environment_record,
    prepare_output,
    result_record,
    write_json,
    write_trajectory,
)
from .evaluate import score_all
from .fixtures import build_smoke_fixtures
from .hashing import canonical_json_sha256
from .metrics.clip import AsalClipHistoricalNovelty
from .metrics.dino import DinoV2HistoricalNovelty
from .schema import MetricResult, Trajectory
from .transforms import APPEARANCE_TRANSFORMS, build_appearance_panel


def _average_ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values), dtype=np.float64)
    start = 0
    while start < len(values):
        end = start + 1
        while end < len(values) and values[order[end]] == values[order[start]]:
            end += 1
        ranks[order[start:end]] = (start + end - 1) / 2.0
        start = end
    return ranks


def spearman_rank_correlation(first: list[float], second: list[float]) -> float | None:
    if len(first) != len(second) or len(first) < 2:
        return None
    first_ranks = _average_ranks(np.asarray(first, dtype=np.float64))
    second_ranks = _average_ranks(np.asarray(second, dtype=np.float64))
    if np.std(first_ranks) == 0 or np.std(second_ranks) == 0:
        return None
    return float(np.corrcoef(first_ranks, second_ranks)[0, 1])


def build_transform_analysis(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
) -> dict[str, Any]:
    trajectory_lookup = {trajectory.run_id: trajectory for trajectory in trajectories}
    scores: dict[tuple[str, str, str], float] = {}
    for result in results:
        if result.status != "ok" or result.score is None:
            continue
        trajectory = trajectory_lookup[result.run_id]
        source_run_id = str(trajectory.metadata["source_run_id"])
        transform_id = str(trajectory.metadata["appearance_transform"]["transform_id"])
        scores[(result.metric_id, source_run_id, transform_id)] = result.score

    source_ids = tuple(
        sorted(
            {str(trajectory.metadata["source_run_id"]) for trajectory in trajectories}
        )
    )
    metric_ids = tuple(sorted({result.metric_id for result in results}))
    records = []
    for metric_id in metric_ids:
        for transform in APPEARANCE_TRANSFORMS[1:]:
            pairs = []
            for source_run_id in source_ids:
                canonical_key = (metric_id, source_run_id, "canonical")
                transformed_key = (metric_id, source_run_id, transform.transform_id)
                if canonical_key not in scores or transformed_key not in scores:
                    continue
                canonical = scores[canonical_key]
                transformed = scores[transformed_key]
                pairs.append(
                    {
                        "source_run_id": source_run_id,
                        "canonical_score": canonical,
                        "transformed_score": transformed,
                        "delta": transformed - canonical,
                    }
                )
            deltas = np.asarray([pair["delta"] for pair in pairs], dtype=np.float64)
            canonical_values = [pair["canonical_score"] for pair in pairs]
            transformed_values = [pair["transformed_score"] for pair in pairs]
            standard_deviation = (
                float(np.std(deltas, ddof=1)) if len(deltas) > 1 else 0.0
            )
            standardized_change = (
                None
                if standard_deviation == 0.0
                else float(np.mean(deltas) / standard_deviation)
            )
            rank_correlation = spearman_rank_correlation(
                canonical_values, transformed_values
            )
            if transform.family == "alternate_renderer":
                preliminary_policy = (
                    "pass"
                    if rank_correlation is not None and rank_correlation > 0.90
                    else "fail"
                )
                preliminary_policy_name = "cross_render_rank_stability"
            else:
                preliminary_policy = (
                    "pass"
                    if standardized_change is not None
                    and abs(standardized_change) < 0.20
                    and rank_correlation is not None
                    and rank_correlation > 0.95
                    else "fail"
                )
                preliminary_policy_name = "mild_rendering_invariance"
            records.append(
                {
                    "metric_id": metric_id,
                    "transform_id": transform.transform_id,
                    "transform_family": transform.family,
                    "pair_count": len(pairs),
                    "pairs": pairs,
                    "mean_delta": float(np.mean(deltas)) if len(deltas) else None,
                    "median_delta": float(np.median(deltas)) if len(deltas) else None,
                    "mean_absolute_delta": (
                        float(np.mean(np.abs(deltas))) if len(deltas) else None
                    ),
                    "maximum_absolute_delta": (
                        float(np.max(np.abs(deltas))) if len(deltas) else None
                    ),
                    "paired_standardized_mean_change": standardized_change,
                    "cross_fixture_spearman": rank_correlation,
                    "preliminary_policy_name": preliminary_policy_name,
                    "preliminary_development_policy_result": preliminary_policy,
                }
            )
    return {
        "schema_version": "visual-transform-analysis-v0.1",
        "status": "development_only",
        "source_fixture_count": len(source_ids),
        "transform_count": len(APPEARANCE_TRANSFORMS),
        "records": records,
    }


def visual_checks(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    metric_count: int,
) -> list[dict[str, Any]]:
    groups: dict[str, list[Trajectory]] = defaultdict(list)
    for trajectory in trajectories:
        groups[str(trajectory.metadata["source_run_id"])].append(trajectory)
    checks = []
    for source_run_id, group in sorted(groups.items()):
        canonical = next(
            trajectory
            for trajectory in group
            if trajectory.metadata["appearance_transform"]["transform_id"]
            == "canonical"
        )
        labels = {tuple(sorted(trajectory.labels.items())) for trajectory in group}
        checks.extend(
            [
                {
                    "check_id": f"{source_run_id}_raw_state_invariant",
                    "passed": len({trajectory.state_sha256 for trajectory in group})
                    == 1,
                    "detail": f"variants={len(group)}",
                },
                {
                    "check_id": f"{source_run_id}_causal_evidence_invariant",
                    "passed": (
                        len({trajectory.event_sha256 for trajectory in group}) == 1
                        and len({trajectory.lineage_sha256 for trajectory in group})
                        == 1
                        and len(labels) == 1
                    ),
                    "detail": "event_lineage_and_labels_compared",
                },
                {
                    "check_id": f"{source_run_id}_canonical_frame_identity",
                    "passed": canonical.frame_sha256
                    == canonical.metadata["source_frame_sha256"],
                    "detail": f"frame_sha256={canonical.frame_sha256}",
                },
                {
                    "check_id": f"{source_run_id}_nonidentity_frames_changed",
                    "passed": all(
                        trajectory.frame_sha256 != canonical.frame_sha256
                        for trajectory in group
                        if trajectory is not canonical
                    ),
                    "detail": f"changed_variants={len(group) - 1}",
                },
            ]
        )
    checks.extend(
        [
            {
                "check_id": "complete_visual_metric_matrix",
                "passed": len(results) == len(trajectories) * metric_count,
                "detail": (
                    f"results={len(results)} "
                    f"expected={len(trajectories) * metric_count}"
                ),
            },
            {
                "check_id": "no_visual_metric_errors",
                "passed": all(result.status == "ok" for result in results),
                "detail": f"errors={sum(result.status == 'error' for result in results)}",
            },
        ]
    )
    return checks


def build_report(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    analysis: dict[str, Any],
    checks: list[dict[str, Any]],
) -> str:
    trajectory_lookup = {trajectory.run_id: trajectory for trajectory in trajectories}
    lines = [
        "# Visual robustness development report",
        "",
        "All variants in a source group have identical raw simulation states and causal labels. Only derived RGB frames change.",
        "",
        "## Scores",
        "",
        "| Source fixture | Transform | Metric | Score | Raw ASAL similarity | Device |",
        "|---|---|---|---:|---:|---|",
    ]
    for result in results:
        trajectory = trajectory_lookup[result.run_id]
        raw = result.components.get("asal_upstream_raw_similarity")
        lines.append(
            f"| `{trajectory.fixture_id}` | "
            f"`{trajectory.metadata['appearance_transform']['transform_id']}` | "
            f"`{result.metric_id}` | "
            f"{'—' if result.score is None else f'{result.score:.6f}'} | "
            f"{'—' if raw is None else f'{raw:.6f}'} | "
            f"{result.implementation['device']} |"
        )
    lines.extend(
        [
            "",
            "## Paired transform effects",
            "",
            "Positive delta means the transformed rendering scored as more historically novel than the canonical rendering of the exact same raw trajectory.",
            "",
            "| Metric | Transform | Pairs | Median delta | Mean absolute delta | Maximum absolute delta | Rank correlation | Preliminary policy |",
            "|---|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for record in analysis["records"]:
        correlation = record["cross_fixture_spearman"]
        lines.append(
            f"| `{record['metric_id']}` | `{record['transform_id']}` | "
            f"{record['pair_count']} | {record['median_delta']:.6f} | "
            f"{record['mean_absolute_delta']:.6f} | "
            f"{record['maximum_absolute_delta']:.6f} | "
            f"{'—' if correlation is None else f'{correlation:.3f}'} | "
            f"{record['preliminary_development_policy_result']} |"
        )
    lines.extend(
        [
            "",
            "## Gates",
            "",
            "| Check | Status | Detail |",
            "|---|---|---|",
        ]
    )
    lines.extend(
        f"| `{check['check_id']}` | {'PASS' if check['passed'] else 'FAIL'} | {check['detail']} |"
        for check in checks
    )
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "This is a visible development panel with five source fixtures. It can expose rendering sensitivity, but it cannot award a confirmatory rendering-robust capability tag.",
            "",
        ]
    )
    return "\n".join(lines)


def run_visual_robustness(
    output: Path,
    *,
    dino_cache_dir: Path,
    clip_cache_dir: Path,
    seed: int = 20_260_719,
    device: str = "auto",
) -> tuple[list[MetricResult], list[dict[str, Any]]]:
    prepare_output(output)
    sources = build_smoke_fixtures(seed)
    trajectories = build_appearance_panel(sources)
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    metrics = (
        DinoV2HistoricalNovelty(cache_dir=dino_cache_dir, device=device),
        AsalClipHistoricalNovelty(cache_dir=clip_cache_dir, device=device),
    )
    results = score_all(trajectories, metrics)
    analysis = build_transform_analysis(trajectories, results)
    checks = visual_checks(trajectories, results, len(metrics))
    summary = {
        "schema_version": "visual-robustness-v0.1",
        "environment": environment_record(),
        "source_fixture_count": len(sources),
        "transform_count": len(APPEARANCE_TRANSFORMS),
        "trajectory_count": len(trajectories),
        "metric_ids": [metric.metric_id for metric in metrics],
        "metric_result_count": len(results),
        "ok_metric_result_count": sum(result.status == "ok" for result in results),
        "error_metric_result_count": sum(
            result.status == "error" for result in results
        ),
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
        "fixture_manifest_hashes": {
            manifest["run_id"]: manifest["manifest_sha256"] for manifest in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "scores.json", [result_record(result) for result in results])
    write_json(output / "transform_analysis.json", analysis)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        build_report(trajectories, results, analysis, checks), encoding="utf-8"
    )
    return results, checks
