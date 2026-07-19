"""Multi-seed causal-truth qualification for EvoGrid."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .artifacts import (
    environment_record,
    prepare_output,
    write_json,
    write_trajectory,
)
from .evogrid import EXPECTED_LABELS, build_evogrid_panel
from .hashing import canonical_json_sha256
from .schema import Trajectory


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
    trajectories: tuple[Trajectory, ...], checks: list[dict[str, Any]]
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
    output: Path, seeds: tuple[int, ...]
) -> tuple[tuple[Trajectory, ...], list[dict[str, Any]]]:
    prepare_output(output)
    trajectories = tuple(
        trajectory for seed in seeds for trajectory in build_evogrid_panel(seed)
    )
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    checks = qualification_checks(trajectories)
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
        "passed_check_count": sum(bool(item["passed"]) for item in checks),
        "failed_check_count": sum(not bool(item["passed"]) for item in checks),
        "fixture_manifest_hashes": {
            item["run_id"]: item["manifest_sha256"] for item in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "labels.json", records)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        build_report(trajectories, checks), encoding="utf-8"
    )
    return trajectories, checks
