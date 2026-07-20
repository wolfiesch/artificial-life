"""Appearance-only robustness qualification for frozen visual metrics."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final, Literal

import numpy as np

from .artifacts import (
    environment_record,
    prepare_output,
    result_record,
    write_json,
    write_trajectory,
)
from .evaluate import score_all
from .evogrid import build_evogrid_panel
from .fixtures import build_smoke_fixtures
from .hashing import canonical_json_sha256
from .integrity import appearance_provenance_checks, metric_direction_checks
from .metrics.clip import AsalClipHistoricalNovelty
from .metrics.dino import DinoV2HistoricalNovelty
from .schema import MetricResult, ScoreDirection, Trajectory
from .transforms import APPEARANCE_TRANSFORMS, build_appearance_panel

VisualSourceSet = Literal["smoke", "expanded"]
EXPANDED_SOURCE_COHORT_ID: Final = "smoke-plus-evogrid-v0.2"
MILD_STANDARDIZED_CHANGE_MAX: Final = 0.20
MILD_RANK_CORRELATION_MIN: Final = 0.95
CROSS_RENDER_RANK_CORRELATION_MIN: Final = 0.90


def build_visual_source_cohort(
    seed: int,
    source_set: VisualSourceSet = "expanded",
) -> tuple[Trajectory, ...]:
    """Return five smoke probes plus seven matched EvoGrid conditions."""

    smoke = build_smoke_fixtures(seed)
    if source_set == "smoke":
        return smoke
    if source_set == "expanded":
        return smoke + build_evogrid_panel(seed)
    raise ValueError(f"unsupported visual source set: {source_set}")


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
    *,
    unit_metadata_key: str | None = None,
) -> dict[str, Any]:
    trajectory_lookup = {trajectory.run_id: trajectory for trajectory in trajectories}
    score_groups: dict[tuple[str, str, str], list[float]] = {}
    sources_by_unit: dict[str, set[str]] = {}
    for trajectory in trajectories:
        source_run_id = str(trajectory.metadata["source_run_id"])
        unit_id = (
            source_run_id
            if unit_metadata_key is None
            else str(trajectory.metadata[unit_metadata_key])
        )
        sources_by_unit.setdefault(unit_id, set()).add(source_run_id)
    for result in results:
        if result.status != "ok" or result.score is None:
            continue
        trajectory = trajectory_lookup[result.run_id]
        source_run_id = str(trajectory.metadata["source_run_id"])
        unit_id = (
            source_run_id
            if unit_metadata_key is None
            else str(trajectory.metadata[unit_metadata_key])
        )
        transform_id = str(trajectory.metadata["appearance_transform"]["transform_id"])
        score_groups.setdefault(
            (result.metric_id, unit_id, transform_id), []
        ).append(result.score)
    scores = {
        key: float(np.mean(values)) for key, values in score_groups.items()
    }

    unit_ids = tuple(sorted(sources_by_unit))
    metric_ids = tuple(sorted({result.metric_id for result in results}))
    records = []
    for metric_id in metric_ids:
        for transform in APPEARANCE_TRANSFORMS[1:]:
            pairs = []
            for unit_id in unit_ids:
                canonical_key = (metric_id, unit_id, "canonical")
                transformed_key = (metric_id, unit_id, transform.transform_id)
                if canonical_key not in scores or transformed_key not in scores:
                    continue
                canonical = scores[canonical_key]
                transformed = scores[transformed_key]
                pair = {
                    "independent_unit_id": unit_id,
                    "source_trajectory_count": len(sources_by_unit[unit_id]),
                    "canonical_score": canonical,
                    "transformed_score": transformed,
                    "delta": transformed - canonical,
                }
                if unit_metadata_key is None:
                    pair["source_run_id"] = unit_id
                pairs.append(pair)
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
            canonical_ranks = _average_ranks(
                -np.asarray(canonical_values, dtype=np.float64)
            ) + 1.0
            transformed_ranks = _average_ranks(
                -np.asarray(transformed_values, dtype=np.float64)
            ) + 1.0
            rank_shifts = transformed_ranks - canonical_ranks
            for pair, canonical_rank, transformed_rank, rank_shift in zip(
                pairs,
                canonical_ranks,
                transformed_ranks,
                rank_shifts,
                strict=True,
            ):
                pair.update(
                    {
                        "canonical_rank": float(canonical_rank),
                        "transformed_rank": float(transformed_rank),
                        "rank_shift": float(rank_shift),
                    }
                )
            if transform.policy_class == "alternate_renderer":
                preliminary_policy = (
                    "pass"
                    if rank_correlation is not None
                    and rank_correlation > CROSS_RENDER_RANK_CORRELATION_MIN
                    else "fail"
                )
                preliminary_policy_name = "cross_render_rank_stability"
            else:
                preliminary_policy = (
                    "pass"
                    if standardized_change is not None
                    and abs(standardized_change)
                    < MILD_STANDARDIZED_CHANGE_MAX
                    and rank_correlation is not None
                    and rank_correlation > MILD_RANK_CORRELATION_MIN
                    else "fail"
                )
                preliminary_policy_name = "mild_rendering_invariance"
            records.append(
                {
                    "metric_id": metric_id,
                    "transform_id": transform.transform_id,
                    "transform_family": transform.family,
                    "transform_policy_class": transform.policy_class,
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
                    "mean_absolute_rank_shift": (
                        float(np.mean(np.abs(rank_shifts)))
                        if len(rank_shifts)
                        else None
                    ),
                    "maximum_absolute_rank_shift": (
                        float(np.max(np.abs(rank_shifts)))
                        if len(rank_shifts)
                        else None
                    ),
                    "preliminary_policy_name": preliminary_policy_name,
                    "preliminary_development_policy_result": preliminary_policy,
                }
            )
    return {
        "schema_version": "visual-transform-analysis-v0.2",
        "status": "development_only",
        "source_fixture_count": len(unit_ids),
        "source_trajectory_count": len(
            {
                str(trajectory.metadata["source_run_id"])
                for trajectory in trajectories
            }
        ),
        "independent_unit": unit_metadata_key or "source_run_id",
        "independent_unit_count": len(unit_ids),
        "source_trajectories_per_unit": sorted(
            {len(source_ids) for source_ids in sources_by_unit.values()}
        ),
        "transform_count": len(APPEARANCE_TRANSFORMS),
        "records": records,
    }


def visual_checks(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    metric_count: int,
    expected_directions: dict[str, ScoreDirection] | None = None,
    expected_source_count: int | None = None,
    analysis: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    checks = appearance_provenance_checks(trajectories)
    checks.extend(metric_direction_checks(results, expected_directions))
    source_count = len(
        {
            str(trajectory.metadata.get("source_run_id"))
            for trajectory in trajectories
        }
    )
    if expected_source_count is not None:
        checks.append(
            {
                "check_id": "visual_source_cohort_complete",
                "passed": source_count == expected_source_count,
                "detail": (
                    f"sources={source_count} expected={expected_source_count}"
                ),
            }
        )
    if analysis is not None:
        expected_record_count = metric_count * (len(APPEARANCE_TRANSFORMS) - 1)
        analysis_unit_count = int(
            analysis.get("independent_unit_count", source_count)
        )
        checks.append(
            {
                "check_id": "paired_transform_analysis_complete",
                "passed": (
                    len(analysis["records"]) == expected_record_count
                    and all(
                        record["pair_count"] == analysis_unit_count
                        for record in analysis["records"]
                    )
                ),
                "detail": (
                    f"records={len(analysis['records'])} "
                    f"expected={expected_record_count} "
                    f"pairs_per_record={analysis_unit_count}"
                ),
            }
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
            "| Metric | Transform | Pairs | Median delta | Mean absolute delta | Maximum absolute delta | Rank correlation | Maximum rank shift | Preliminary policy |",
            "|---|---|---:|---:|---:|---:|---:|---:|---|",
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
            f"{record['maximum_absolute_rank_shift']:.1f} | "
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
            f"This is a visible development panel with {analysis['source_fixture_count']} source trajectories. It can expose rendering sensitivity, but it cannot award a confirmatory rendering-robust capability tag.",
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
    source_set: VisualSourceSet = "expanded",
) -> tuple[list[MetricResult], list[dict[str, Any]]]:
    prepare_output(output)
    sources = build_visual_source_cohort(seed, source_set)
    trajectories = build_appearance_panel(sources)
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    metrics = (
        DinoV2HistoricalNovelty(cache_dir=dino_cache_dir, device=device),
        AsalClipHistoricalNovelty(cache_dir=clip_cache_dir, device=device),
    )
    results = score_all(trajectories, metrics)
    analysis = build_transform_analysis(trajectories, results)
    expected_directions = {
        metric.metric_id: metric.score_direction for metric in metrics
    }
    checks = visual_checks(
        trajectories,
        results,
        len(metrics),
        expected_directions,
        len(sources),
        analysis,
    )
    summary = {
        "schema_version": "visual-robustness-v0.2",
        "environment": environment_record(),
        "source_cohort_id": (
            EXPANDED_SOURCE_COHORT_ID if source_set == "expanded" else "smoke-v0.1"
        ),
        "source_set": source_set,
        "source_fixture_count": len(sources),
        "smoke_source_count": sum(
            trajectory.fixture_id.startswith("smoke_") for trajectory in sources
        ),
        "evogrid_source_count": sum(
            trajectory.fixture_id == "evogrid" for trajectory in sources
        ),
        "transform_count": len(APPEARANCE_TRANSFORMS),
        "trajectory_count": len(trajectories),
        "metric_ids": [metric.metric_id for metric in metrics],
        "metric_result_count": len(results),
        "ok_metric_result_count": sum(result.status == "ok" for result in results),
        "error_metric_result_count": sum(
            result.status == "error" for result in results
        ),
        "development_policy_pass_count": sum(
            record["preliminary_development_policy_result"] == "pass"
            for record in analysis["records"]
        ),
        "development_policy_fail_count": sum(
            record["preliminary_development_policy_result"] == "fail"
            for record in analysis["records"]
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
