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
from .evogrid import EXPECTED_LABELS, build_evogrid_panel
from .hashing import canonical_json_sha256
from .metrics.dino import DinoV2HistoricalNovelty
from .schema import MetricResult, Trajectory


def qualification_checks(trajectories: tuple[Trajectory, ...]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    seeds = sorted({trajectory.seed for trajectory in trajectories})
    for seed in seeds:
        panel = [trajectory for trajectory in trajectories if trajectory.seed == seed]
        initial_hashes = {trajectory.states[0].tobytes() for trajectory in panel}
        checks.append(
            {
                "check_id": f"seed_{seed}_shared_initial_population",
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
                    "check_id": f"seed_{seed}_{trajectory.condition_id}_causal_labels",
                    "passed": not mismatches,
                    "detail": "matched" if not mismatches else mismatches,
                }
            )
    return checks


def build_report(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    checks: list[dict[str, Any]],
) -> str:
    lines = [
        "# EvoGrid causal-fixture qualification",
        "",
        "This report checks whether the toy system provides inspectable causal truth. It is not an ALife discovery result.",
        "",
        "## Causal labels",
        "",
        "| Seed | Condition | R | H | M | S | A | Reward improvement | Selection correlation |",
        "|---:|---|---|---|---|---|---|---:|---:|",
    ]
    for trajectory in trajectories:
        diagnostics = trajectory.metadata["label_diagnostics"]
        lines.append(
            "| {seed} | `{condition}` | {R} | {H} | {M} | {S} | {A} | {improvement:.4f} | {correlation:.4f} |".format(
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
    device: str = "auto",
) -> tuple[tuple[Trajectory, ...], list[dict[str, Any]]]:
    prepare_output(output)
    trajectories = tuple(
        trajectory for seed in seeds for trajectory in build_evogrid_panel(seed)
    )
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    metrics = list(smoke_metrics())
    if include_dino:
        if cache_dir is None:
            raise ValueError("cache_dir is required when include_dino is true")
        metrics.append(DinoV2HistoricalNovelty(cache_dir=cache_dir, device=device))
    results = score_all(trajectories, metrics)
    checks = qualification_checks(trajectories)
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
        ]
    )
    records = [
        {
            "run_id": trajectory.run_id,
            "seed": trajectory.seed,
            "condition_id": trajectory.condition_id,
            "labels": trajectory.labels,
            "diagnostics": trajectory.metadata["label_diagnostics"],
        }
        for trajectory in trajectories
    ]
    summary = {
        "schema_version": "evogrid-qualification-v0.1",
        "environment": environment_record(),
        "seeds": seeds,
        "condition_count": len(EXPECTED_LABELS),
        "trajectory_count": len(trajectories),
        "metric_result_count": len(results),
        "metric_ids": [metric.metric_id for metric in metrics],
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
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        build_report(trajectories, results, checks), encoding="utf-8"
    )
    return trajectories, checks
