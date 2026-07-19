"""Run the real pinned DINOv2 metric over Tier-0 smoke fixtures."""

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
from .fixtures import build_smoke_fixtures
from .hashing import canonical_json_sha256
from .metrics.dino import DinoV2HistoricalNovelty
from .schema import MetricResult, Trajectory


def build_report(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    checks: list[dict[str, Any]],
) -> str:
    fixtures = {trajectory.run_id: trajectory.fixture_id for trajectory in trajectories}
    lines = [
        "# Pinned DINOv2 Tier-0 smoke report",
        "",
        "This is a rendering-dependent visual metric result. It is not evidence of heredity, selection, adaptation, or open-ended evolution.",
        "",
        "| Fixture | Status | Canonical novelty | Upstream raw similarity | Device | Cache hit |",
        "|---|---|---:|---:|---|---:|",
    ]
    for result in results:
        raw = result.components.get("asal_upstream_raw_similarity")
        cache_hit = result.components.get("embedding_cache_hit")
        lines.append(
            f"| `{fixtures[result.run_id]}` | {result.status} | {'—' if result.score is None else f'{result.score:.6f}'} | {'—' if raw is None else f'{raw:.6f}'} | {result.implementation['device']} | {'—' if cache_hit is None else int(cache_hit)} |"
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
    lines.append("")
    return "\n".join(lines)


def run_dino_smoke(
    output: Path,
    *,
    cache_dir: Path,
    seed: int = 20260719,
    device: str = "auto",
) -> tuple[list[MetricResult], list[dict[str, Any]]]:
    prepare_output(output)
    trajectories = build_smoke_fixtures(seed)
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    metric = DinoV2HistoricalNovelty(cache_dir=cache_dir, device=device)
    results = [metric.score(trajectory) for trajectory in trajectories]
    checks = [
        {
            "check_id": "complete_dino_matrix",
            "passed": len(results) == len(trajectories),
            "detail": f"results={len(results)} expected={len(trajectories)}",
        },
        {
            "check_id": "no_dino_errors",
            "passed": all(result.status == "ok" for result in results),
            "detail": "; ".join(
                result.reason or "ok" for result in results if result.status != "ok"
            )
            or "errors=0",
        },
    ]
    summary = {
        "schema_version": "dino-smoke-v0.1",
        "environment": environment_record(),
        "fixture_count": len(trajectories),
        "metric_result_count": len(results),
        "passed_check_count": sum(bool(item["passed"]) for item in checks),
        "failed_check_count": sum(not bool(item["passed"]) for item in checks),
        "fixture_manifest_hashes": {
            item["run_id"]: item["manifest_sha256"] for item in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "scores.json", [result_record(result) for result in results])
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        build_report(trajectories, results, checks), encoding="utf-8"
    )
    return results, checks
