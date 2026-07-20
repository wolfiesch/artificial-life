"""Development smoke lane for the neutral cross-system state contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .alife_exchange import read_exchange_artifact
from .artifacts import environment_record, prepare_output, result_record, write_json
from .hashing import canonical_json_sha256
from .metrics.shared_state import SharedStateDynamicsNovelty


def run_cross_system_smoke(
    artifacts: tuple[Path, ...], output: Path
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not artifacts:
        raise ValueError("at least one exchange artifact is required")
    loaded = tuple(read_exchange_artifact(path) for path in artifacts)
    metric = SharedStateDynamicsNovelty()
    results = [metric.score(item.trajectory) for item in loaded]
    projects = {item.manifest["source"]["project_id"] for item in loaded}
    checks = [
        {
            "check_id": "both_source_projects_present",
            "passed": projects == {"amst", "alien_garden"},
            "detail": f"projects={sorted(projects)}",
        },
        {
            "check_id": "all_exchange_artifacts_are_renderer_free",
            "passed": all(item.trajectory.frames is None for item in loaded),
            "detail": f"artifacts={len(loaded)}",
        },
        {
            "check_id": "all_shared_state_metrics_succeed",
            "passed": all(result.status == "ok" for result in results),
            "detail": f"ok={sum(result.status == 'ok' for result in results)}/{len(results)}",
        },
        {
            "check_id": "all_member_and_scientific_hashes_validate",
            "passed": True,
            "detail": "strict readers completed before scoring",
        },
    ]
    prepare_output(output)
    records = [result_record(result) for result in results]
    summary: dict[str, Any] = {
        "schema_version": "cross-system-state-smoke-v0.1",
        "control_boundary": (
            "visible development smoke; validates interchange and generic state "
            "change only; not adaptation, evolution, or open-endedness"
        ),
        "environment": environment_record(),
        "source_projects": sorted(projects),
        "artifact_count": len(loaded),
        "metric_result_count": len(results),
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
        "artifact_sha256": {
            item.trajectory.run_id: item.artifact_sha256 for item in loaded
        },
        "scores": {
            result.run_id: result.score
            for result in results
            if result.score is not None
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "checks.json", checks)
    write_json(output / "scores.json", records)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        _report(loaded, results, checks), encoding="utf-8"
    )
    return checks, summary


def _report(
    loaded: tuple[Any, ...], results: list[Any], checks: list[dict[str, Any]]
) -> str:
    failed = [check for check in checks if not check["passed"]]
    lines = [
        "# Cross-system shared-state development smoke",
        "",
        "This visible smoke validates the artifact bridge and one generic state-change score. It does not test adaptation, evolution, or open-endedness.",
        "",
        "| Source project | Condition | State shape | Score |",
        "|---|---|---|---:|",
    ]
    for item, result in zip(loaded, results, strict=True):
        lines.append(
            f"| `{item.manifest['source']['project_id']}` | "
            f"`{item.trajectory.condition_id}` | `{list(item.trajectory.states.shape)}` | "
            f"{'—' if result.score is None else f'{result.score:.6f}'} |"
        )
    lines.extend(["", "## Checks", ""])
    if failed:
        lines.extend(
            f"- FAIL `{check['check_id']}`: {check['detail']}" for check in failed
        )
    else:
        lines.append(f"All {len(checks)} development checks passed.")
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "Scores are meaningful as within-trajectory state-change summaries. Their absolute values should not yet be treated as equivalent biological novelty across substrates. The next qualification must freeze explicit cross-system attacks and expected relationships before using new evidence.",
            "",
        ]
    )
    return "\n".join(lines)
