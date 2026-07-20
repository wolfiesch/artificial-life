"""Multi-seed causal-truth qualification for EvoGrid."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .artifacts import (
    environment_record,
    prepare_output,
    result_record,
    write_json,
    write_trajectory,
)
from .evaluate import score_all, smoke_metrics
from .evogrid import (
    BASELINE_WORLD_CONFIG,
    EXPECTED_LABELS,
    EvoGridWorldConfig,
    build_evogrid_panel,
)
from .hashing import canonical_json_sha256
from .integrity import genealogy_integrity_check, metric_direction_checks
from .metrics.clip import AsalClipHistoricalNovelty
from .metrics.dino import DinoV2HistoricalNovelty
from .metrics.modes import (
    DEFAULT_FILTER_LENGTH,
    DEFAULT_RESOLUTION,
    ModesProfileCache,
    evogrid_modes_metrics,
)
from .schema import MetricResult, Trajectory
from .statistics import build_paired_analysis


def qualification_checks(trajectories: tuple[Trajectory, ...]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    panels = sorted(
        {
            (str(trajectory.metadata["configuration_id"]), trajectory.seed)
            for trajectory in trajectories
        }
    )
    for configuration_id, seed in panels:
        panel = [
            trajectory
            for trajectory in trajectories
            if trajectory.seed == seed
            and trajectory.metadata["configuration_id"] == configuration_id
        ]
        initial_hashes = {trajectory.states[0].tobytes() for trajectory in panel}
        checks.append(
            {
                "check_id": (
                    f"configuration_{configuration_id}_seed_{seed}"
                    "_shared_initial_population"
                ),
                "passed": len(initial_hashes) == 1,
                "detail": f"unique_initial_states={len(initial_hashes)}",
            }
        )
        for trajectory in panel:
            expected = EXPECTED_LABELS[trajectory.condition_id]
            mismatches = {
                key: {"expected": value, "actual": trajectory.labels[key]}
                for key, value in expected.items()
                if trajectory.labels[key] != value
            }
            checks.append(
                {
                    "check_id": (
                        f"configuration_{configuration_id}_seed_{seed}_"
                        f"{trajectory.condition_id}_causal_labels"
                    ),
                    "passed": not mismatches,
                    "detail": "matched" if not mismatches else mismatches,
                }
            )
    return checks


def build_report(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    checks: list[dict[str, Any]],
    paired_analysis: dict[str, Any] | None = None,
) -> str:
    lines = [
        "# EvoGrid causal-fixture qualification",
        "",
        "This report checks whether the toy system provides inspectable causal truth. It is not an ALife discovery result.",
        "",
        "## Causal labels",
        "",
        "| Configuration | Seed | Condition | R | H | M | S | A | Reward improvement | Selection correlation |",
        "|---|---:|---|---|---|---|---|---|---:|---:|",
    ]
    for trajectory in trajectories:
        diagnostics = trajectory.metadata["label_diagnostics"]
        lines.append(
            "| `{configuration}` | {seed} | `{condition}` | {R} | {H} | {M} | {S} | {A} | {improvement:.4f} | {correlation:.4f} |".format(
                configuration=trajectory.metadata["configuration_id"],
                seed=trajectory.seed,
                condition=trajectory.condition_id,
                improvement=float(diagnostics["common_garden_improvement"]),
                correlation=float(diagnostics["mean_reward_descendant_correlation"]),
                **trajectory.labels,
            )
        )
    run_conditions = {
        trajectory.run_id: trajectory.condition_id for trajectory in trajectories
    }
    metric_columns = [
        ("raw_state_entropy", "Entropy"),
        ("compression_resistance", "Compression resistance"),
        ("handcrafted_visual_novelty", "Visual placeholder"),
        ("lineage_event_count_probe", "Lineage events"),
    ]
    if any(result.metric_id == "dinov2_asal_historical_novelty" for result in results):
        metric_columns.append(("dinov2_asal_historical_novelty", "DINOv2 novelty"))
    if any(result.metric_id == "asal_clip_historical_novelty" for result in results):
        metric_columns.append(("asal_clip_historical_novelty", "ASAL CLIP novelty"))
    modes_columns = (
        ("modes_exact_change", "MODES change"),
        ("modes_exact_novelty", "MODES novelty"),
        ("modes_exact_ecology", "MODES ecology"),
        ("modes_exact_complexity", "MODES complexity"),
    )
    for metric_id, label in modes_columns:
        if any(result.metric_id == metric_id for result in results):
            metric_columns.append((metric_id, label))
    metric_ids = [metric_id for metric_id, _ in metric_columns]
    lines.extend(
        [
            "",
            "## Development metric profiles",
            "",
            "These are descriptive development results, not confirmatory comparisons.",
            "",
            "| Condition | " + " | ".join(label for _, label in metric_columns) + " |",
            "|---|" + "---:|" * len(metric_columns),
        ]
    )
    for condition in EXPECTED_LABELS:
        values: dict[str, list[float]] = {metric_id: [] for metric_id in metric_ids}
        for result in results:
            if (
                run_conditions[result.run_id] == condition
                and result.metric_id in values
                and result.status == "ok"
                and result.score is not None
            ):
                values[result.metric_id].append(result.score)

        def mean_or_dash(metric_id: str) -> str:
            scores = values[metric_id]
            return "—" if not scores else f"{sum(scores) / len(scores):.4f}"

        lines.append(
            f"| `{condition}` | "
            + " | ".join(mean_or_dash(metric_id) for metric_id in metric_ids)
            + " |"
        )
    if paired_analysis is not None:
        lines.extend(
            [
                "",
                "## Paired configuration-level analysis",
                "",
                f"Each value first averages matched seeds inside a world configuration. The {len(paired_analysis['configuration_ids'])} world configurations, not the seeds, are the independent units. A positive delta means the first-named condition scored higher in the measure's declared direction; it does not by itself mean the measure detects evolution.",
                "",
                "| Comparison | Measure | Configurations | Median delta (95% bootstrap interval) | Positive fraction | Exact p | Holm p |",
                "|---|---|---:|---:|---:|---:|---:|",
            ]
        )
        for comparison in paired_analysis["comparisons"]:
            comparison_name = (
                f"{comparison['positive_condition']} vs "
                f"{comparison['control_condition']}"
            )
            for measure in comparison["measures"]:
                lower, upper = measure["median_hierarchical_bootstrap_95_interval"]
                lines.append(
                    f"| `{comparison_name}` | `{measure['measure_id']}` | "
                    f"{measure['configuration_count']} | "
                    f"{measure['median_canonical_delta']:.4f} "
                    f"[{lower:.4f}, {upper:.4f}] | "
                    f"{measure['positive_configuration_fraction']:.2f} | "
                    f"{measure['exact_two_sided_sign_flip_p']:.4f} | "
                    f"{measure['holm_adjusted_p']:.4f} |"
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
        f"| `{item['check_id']}` | {'PASS' if item['passed'] else 'FAIL'} | {item['detail']} |"
        for item in checks
    )
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "- `R`, `H`, `M`, and `S` describe separately audited causal mechanisms.",
            "- `A` additionally requires improved performance in the frozen post-shift resource field.",
            "- The benchmark never infers these labels from rendered colors.",
            "- `N` remains unknown and `E` is not applicable in this minimal version.",
            "",
        ]
    )
    return "\n".join(lines)


def run_evogrid_qualification(
    output: Path,
    seeds: tuple[int, ...],
    *,
    include_dino: bool = False,
    cache_dir: Path | None = None,
    include_clip: bool = False,
    clip_cache_dir: Path | None = None,
    include_modes: bool = False,
    device: str = "auto",
    world_configs: tuple[EvoGridWorldConfig, ...] = (BASELINE_WORLD_CONFIG,),
) -> tuple[tuple[Trajectory, ...], list[dict[str, Any]]]:
    if not seeds:
        raise ValueError("at least one seed is required")
    if not world_configs:
        raise ValueError("at least one world configuration is required")
    configuration_ids = [config.configuration_id for config in world_configs]
    if len(configuration_ids) != len(set(configuration_ids)):
        raise ValueError("world configuration IDs must be unique")
    if len(seeds) != len(set(seeds)):
        raise ValueError("seeds must be unique within a qualification run")
    prepare_output(output)
    trajectories = tuple(
        trajectory
        for world_config in world_configs
        for seed in seeds
        for trajectory in build_evogrid_panel(seed, world_config)
    )
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    metrics = list(smoke_metrics())
    modes_cache: ModesProfileCache | None = None
    if include_dino:
        if cache_dir is None:
            raise ValueError("cache_dir is required when include_dino is true")
        metrics.append(DinoV2HistoricalNovelty(cache_dir=cache_dir, device=device))
    if include_clip:
        if clip_cache_dir is None:
            raise ValueError("clip_cache_dir is required when include_clip is true")
        metrics.append(
            AsalClipHistoricalNovelty(cache_dir=clip_cache_dir, device=device)
        )
    if include_modes:
        modes_cache = ModesProfileCache()
        metrics.extend(evogrid_modes_metrics(cache=modes_cache))
    results = score_all(trajectories, metrics)
    checks = qualification_checks(trajectories)
    checks.append(genealogy_integrity_check(trajectories))
    checks.extend(
        metric_direction_checks(
            results,
            {metric.metric_id: metric.score_direction for metric in metrics},
        )
    )
    paired_analysis = (
        build_paired_analysis(trajectories, results) if len(world_configs) > 1 else None
    )
    paired_analysis_complete = paired_analysis is None or all(
        measure["configuration_count"] == len(world_configs)
        for comparison in paired_analysis["comparisons"]
        for measure in comparison["measures"]
    )
    checks.extend(
        [
            {
                "check_id": "complete_metric_matrix",
                "passed": len(results) == len(trajectories) * len(metrics),
                "detail": f"results={len(results)} expected={len(trajectories) * len(metrics)}",
            },
            {
                "check_id": "no_metric_errors",
                "passed": all(result.status != "error" for result in results),
                "detail": f"errors={sum(result.status == 'error' for result in results)}",
            },
            {
                "check_id": "world_configuration_cohort_complete",
                "passed": {
                    str(trajectory.metadata["configuration_id"])
                    for trajectory in trajectories
                }
                == {config.configuration_id for config in world_configs},
                "detail": f"configurations={len(world_configs)}",
            },
            {
                "check_id": "paired_analysis_complete",
                "passed": paired_analysis_complete,
                "detail": (
                    "not_requested"
                    if paired_analysis is None
                    else f"configurations_per_measure={len(world_configs)}"
                ),
            },
        ]
    )
    if include_modes:
        modes_ids = {
            "modes_exact_change",
            "modes_exact_novelty",
            "modes_exact_ecology",
            "modes_exact_complexity",
        }
        condition_by_run = {
            trajectory.run_id: trajectory.condition_id for trajectory in trajectories
        }
        modes_results = [result for result in results if result.metric_id in modes_ids]
        frozen_results = [
            result
            for result in modes_results
            if condition_by_run[result.run_id] == "frozen"
        ]
        reproducing_results = [
            result
            for result in modes_results
            if condition_by_run[result.run_id] != "frozen"
        ]
        complexity_results = [
            result
            for result in reproducing_results
            if result.metric_id == "modes_exact_complexity"
        ]
        checks.extend(
            [
                {
                    "check_id": "modes_requires_explicit_genealogy",
                    "passed": all(
                        result.status == "unsupported" for result in frozen_results
                    ),
                    "detail": (
                        f"unsupported_frozen_results={sum(result.status == 'unsupported' for result in frozen_results)} "
                        f"expected={len(frozen_results)}"
                    ),
                },
                {
                    "check_id": "modes_scores_every_reproducing_trajectory",
                    "passed": all(
                        result.status == "ok" for result in reproducing_results
                    ),
                    "detail": (
                        f"ok={sum(result.status == 'ok' for result in reproducing_results)} "
                        f"expected={len(reproducing_results)}"
                    ),
                },
                {
                    "check_id": "evogrid_complexity_is_one_declared_locus",
                    "passed": all(result.score == 1.0 for result in complexity_results),
                    "detail": (
                        f"constant_one={sum(result.score == 1.0 for result in complexity_results)} "
                        f"expected={len(complexity_results)}"
                    ),
                },
            ]
        )
    records = [
        {
            "run_id": trajectory.run_id,
            "seed": trajectory.seed,
            "configuration_id": trajectory.metadata["configuration_id"],
            "condition_id": trajectory.condition_id,
            "labels": trajectory.labels,
            "diagnostics": trajectory.metadata["label_diagnostics"],
        }
        for trajectory in trajectories
    ]
    modes_profile_records: list[dict[str, Any]] = []
    if modes_cache is not None:
        for trajectory in trajectories:
            if trajectory.lineage is None:
                continue
            profile = modes_cache.get(
                trajectory, DEFAULT_FILTER_LENGTH, DEFAULT_RESOLUTION
            )
            modes_profile_records.append(
                {
                    "run_id": trajectory.run_id,
                    "filter_length_generations": DEFAULT_FILTER_LENGTH,
                    "resolution_generations": DEFAULT_RESOLUTION,
                    "observation_times": profile.observation_times,
                    "change": profile.change,
                    "novelty": profile.novelty,
                    "ecology": profile.ecology,
                    "complexity": [1.0 for _ in profile.persistent_component_counts],
                    "persistent_component_counts": [
                        {
                            "time": time,
                            "counts": [
                                {"component": component, "count": count}
                                for component, count in counts
                            ],
                        }
                        for time, counts in zip(
                            profile.observation_times,
                            profile.persistent_component_counts,
                            strict=True,
                        )
                    ],
                }
            )
        expected_profiles = sum(
            trajectory.lineage is not None for trajectory in trajectories
        )
        checks.append(
            {
                "check_id": "modes_time_series_artifact_complete",
                "passed": (
                    len(modes_profile_records) == expected_profiles
                    and all(
                        len(record["observation_times"])
                        == len(record["persistent_component_counts"])
                        for record in modes_profile_records
                    )
                ),
                "detail": (
                    f"profiles={len(modes_profile_records)} "
                    f"expected={expected_profiles}"
                ),
            }
        )
    summary = {
        "schema_version": "evogrid-qualification-v0.2",
        "environment": environment_record(),
        "seeds": seeds,
        "world_configuration_ids": [
            config.configuration_id for config in world_configs
        ],
        "world_configuration_count": len(world_configs),
        "condition_count": len(EXPECTED_LABELS),
        "trajectory_count": len(trajectories),
        "metric_result_count": len(results),
        "metric_ids": [metric.metric_id for metric in metrics],
        "modes_profile_count": len(modes_profile_records),
        "ok_metric_result_count": sum(result.status == "ok" for result in results),
        "unsupported_metric_result_count": sum(
            result.status == "unsupported" for result in results
        ),
        "error_metric_result_count": sum(
            result.status == "error" for result in results
        ),
        "passed_check_count": sum(bool(item["passed"]) for item in checks),
        "failed_check_count": sum(not bool(item["passed"]) for item in checks),
        "fixture_manifest_hashes": {
            item["run_id"]: item["manifest_sha256"] for item in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "labels.json", records)
    write_json(output / "scores.json", [result_record(result) for result in results])
    if modes_profile_records:
        write_json(output / "modes_profiles.json", modes_profile_records)
    write_json(output / "checks.json", checks)
    if paired_analysis is not None:
        write_json(output / "paired_analysis.json", paired_analysis)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        build_report(trajectories, results, checks, paired_analysis), encoding="utf-8"
    )
    return trajectories, checks
