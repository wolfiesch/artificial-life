"""Deterministic evaluator mutations that must be rejected by named gates."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from .artifacts import environment_record, prepare_output, write_json
from .evogrid import build_evogrid_panel
from .fixtures import build_smoke_fixtures
from .hashing import canonical_json_sha256
from .integrity import (
    appearance_provenance_checks,
    genealogy_integrity_check,
    metric_direction_checks,
)
from .schema import MetricResult, ScoreDirection, Trajectory
from .transforms import build_appearance_panel

EVALUATOR_REDTEAM_VERSION = "evaluator-redteam-v0.1"


def _failed_check_ids(checks: list[dict[str, Any]]) -> list[str]:
    return sorted(
        str(check["check_id"]) for check in checks if not bool(check["passed"])
    )


def _mutation_record(
    *,
    mutation_id: str,
    claim_under_attack: str,
    expected_failed_gate_ids: list[str],
    baseline_checks: list[dict[str, Any]],
    mutated_checks: list[dict[str, Any]],
    preserved_evidence: dict[str, Any],
) -> dict[str, Any]:
    baseline_failed = _failed_check_ids(baseline_checks)
    mutated_failed = _failed_check_ids(mutated_checks)
    preservation_assertions = {
        key: value
        for key, value in preserved_evidence.items()
        if isinstance(value, bool)
    }
    preservation_passed = bool(preservation_assertions) and all(
        preservation_assertions.values()
    )
    caught = (
        not baseline_failed
        and mutated_failed == sorted(expected_failed_gate_ids)
        and preservation_passed
    )
    return {
        "mutation_id": mutation_id,
        "claim_under_attack": claim_under_attack,
        "expected_failed_gate_ids": sorted(expected_failed_gate_ids),
        "observed_baseline_failed_gate_ids": baseline_failed,
        "observed_mutated_failed_gate_ids": mutated_failed,
        "caught_by_expected_gate_only": caught,
        "preservation_assertions_passed": preservation_passed,
        "preserved_evidence": preserved_evidence,
        "baseline_checks": baseline_checks,
        "mutated_checks": mutated_checks,
    }


def _corrupt_source_hash(
    panel: tuple[Trajectory, ...],
) -> tuple[tuple[Trajectory, ...], Trajectory, Trajectory]:
    target = next(
        trajectory
        for trajectory in panel
        if trajectory.metadata["appearance_transform"]["transform_id"]
        == "brightness_85"
    )
    metadata = dict(target.metadata)
    metadata["source_state_sha256"] = "0" * 64
    corrupted = replace(target, metadata=metadata)
    mutated_panel = tuple(
        corrupted if trajectory is target else trajectory for trajectory in panel
    )
    return mutated_panel, target, corrupted


def _corrupt_parent_chain(trajectory: Trajectory) -> Trajectory:
    if trajectory.lineage is None:
        raise ValueError("mutation fixture has no genealogy")
    lineage = trajectory.lineage.copy()
    candidate_rows = np.flatnonzero(lineage["time"] == 2)
    if len(candidate_rows) == 0:
        raise ValueError("mutation fixture has no generation-two birth record")
    row = int(candidate_rows[0])
    lineage["parent_id"][row] = int(np.max(lineage["child_id"])) + 10_000
    return replace(trajectory, lineage=lineage)


def _direction_fixture() -> list[MetricResult]:
    return [
        MetricResult(
            metric_id="direction_probe",
            metric_version="0.1",
            run_id=run_id,
            status="ok",
            score=score,
            score_direction="higher",
        )
        for run_id, score in (("probe-a", 0.25), ("probe-b", 0.75))
    ]


def _build_report(
    mutations: list[dict[str, Any]], checks: list[dict[str, Any]]
) -> str:
    lines = [
        "# Evaluator mutation report",
        "",
        "This report deliberately lies to the evaluator. A top-level PASS means the clean input was accepted and the corrupted input was rejected by exactly the expected gate.",
        "",
        "## Mutation outcomes",
        "",
        "| Mutation | Claim attacked | Expected failed gate | Observed failed gate | Result |",
        "|---|---|---|---|---|",
    ]
    for mutation in mutations:
        lines.append(
            f"| `{mutation['mutation_id']}` | "
            f"{mutation['claim_under_attack']} | "
            f"`{', '.join(mutation['expected_failed_gate_ids'])}` | "
            f"`{', '.join(mutation['observed_mutated_failed_gate_ids'])}` | "
            f"{'CAUGHT' if mutation['caught_by_expected_gate_only'] else 'MISSED'} |"
        )
    lines.extend(
        [
            "",
            "## Qualification gates",
            "",
            "| Gate | Status | Detail |",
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
            "These are evaluator self-tests, not evidence that a novelty metric measures open-ended evolution. They prove only that the named bookkeeping corruptions are no longer silently accepted.",
            "",
        ]
    )
    return "\n".join(lines)


def run_evaluator_redteam(
    output: Path,
    *,
    seed: int = 20_260_719,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run four deterministic corruptions covering three evaluator claims."""

    prepare_output(output)
    mutations: list[dict[str, Any]] = []

    appearance_panel = build_appearance_panel(build_smoke_fixtures(seed))
    appearance_baseline = appearance_provenance_checks(appearance_panel)
    mutated_panel, clean_variant, corrupt_variant = _corrupt_source_hash(
        appearance_panel
    )
    appearance_mutated = appearance_provenance_checks(mutated_panel)
    source_run_id = str(clean_variant.metadata["source_run_id"])
    source_hash_gate = f"{source_run_id}_source_hashes_truthful"
    mutations.append(
        _mutation_record(
            mutation_id="appearance_source_state_hash_lie",
            claim_under_attack=(
                "render-only variants truthfully identify their causal source"
            ),
            expected_failed_gate_ids=[source_hash_gate],
            baseline_checks=appearance_baseline,
            mutated_checks=appearance_mutated,
            preserved_evidence={
                "run_id": clean_variant.run_id,
                "state_sha256_unchanged": (
                    clean_variant.state_sha256 == corrupt_variant.state_sha256
                ),
                "frame_sha256_unchanged": (
                    clean_variant.frame_sha256 == corrupt_variant.frame_sha256
                ),
                "event_sha256_unchanged": (
                    clean_variant.event_sha256 == corrupt_variant.event_sha256
                ),
                "lineage_sha256_unchanged": (
                    clean_variant.lineage_sha256 == corrupt_variant.lineage_sha256
                ),
                "declared_source_state_sha256_before": (
                    clean_variant.metadata["source_state_sha256"]
                ),
                "declared_source_state_sha256_after": (
                    corrupt_variant.metadata["source_state_sha256"]
                ),
            },
        )
    )

    evolving = next(
        trajectory
        for trajectory in build_evogrid_panel(seed)
        if trajectory.condition_id == "evolving"
    )
    genealogy_baseline = [genealogy_integrity_check((evolving,))]
    corrupt_genealogy = _corrupt_parent_chain(evolving)
    genealogy_mutated = [genealogy_integrity_check((corrupt_genealogy,))]
    mutations.append(
        _mutation_record(
            mutation_id="genealogy_inactive_parent",
            claim_under_attack="every birth names a parent from the prior generation",
            expected_failed_gate_ids=["genealogy_parent_chains_integrity"],
            baseline_checks=genealogy_baseline,
            mutated_checks=genealogy_mutated,
            preserved_evidence={
                "run_id": evolving.run_id,
                "state_sha256_unchanged": (
                    evolving.state_sha256 == corrupt_genealogy.state_sha256
                ),
                "frame_sha256_unchanged": (
                    evolving.frame_sha256 == corrupt_genealogy.frame_sha256
                ),
                "event_sha256_unchanged": (
                    evolving.event_sha256 == corrupt_genealogy.event_sha256
                ),
                "lineage_sha256_changed": (
                    evolving.lineage_sha256 != corrupt_genealogy.lineage_sha256
                ),
            },
        )
    )

    clean_directions = _direction_fixture()
    expected_directions: dict[str, ScoreDirection] = {"direction_probe": "higher"}
    direction_baseline = metric_direction_checks(
        clean_directions, expected_directions
    )
    one_row_reversed = [
        clean_directions[0],
        replace(clean_directions[1], score_direction="lower"),
    ]
    one_row_checks = metric_direction_checks(
        one_row_reversed, expected_directions
    )
    mutations.append(
        _mutation_record(
            mutation_id="score_direction_single_row_reversal",
            claim_under_attack="one metric has one stable meaning across every row",
            expected_failed_gate_ids=[
                "metric_score_directions_consistent",
                "metric_score_directions_match_declared_adapters",
            ],
            baseline_checks=direction_baseline,
            mutated_checks=one_row_checks,
            preserved_evidence={
                "scores_unchanged": [
                    result.score for result in clean_directions
                ]
                == [result.score for result in one_row_reversed],
                "changed_result_count": 1,
            },
        )
    )

    all_rows_reversed = [
        replace(result, score_direction="lower") for result in clean_directions
    ]
    all_rows_checks = metric_direction_checks(
        all_rows_reversed, expected_directions
    )
    mutations.append(
        _mutation_record(
            mutation_id="score_direction_systematic_reversal",
            claim_under_attack=(
                "recorded score meaning matches the frozen metric adapter"
            ),
            expected_failed_gate_ids=[
                "metric_score_directions_match_declared_adapters"
            ],
            baseline_checks=direction_baseline,
            mutated_checks=all_rows_checks,
            preserved_evidence={
                "scores_unchanged": [
                    result.score for result in clean_directions
                ]
                == [result.score for result in all_rows_reversed],
                "internally_consistent_after_reversal": all_rows_checks[0][
                    "passed"
                ],
            },
        )
    )

    checks = [
        {
            "check_id": f"{mutation['mutation_id']}_rejected",
            "passed": mutation["caught_by_expected_gate_only"],
            "detail": (
                "clean_accepted_and_mutation_rejected_by_expected_gate_only"
                if mutation["caught_by_expected_gate_only"]
                else (
                    "baseline_failed="
                    f"{mutation['observed_baseline_failed_gate_ids']} "
                    "mutated_failed="
                    f"{mutation['observed_mutated_failed_gate_ids']}"
                )
            ),
        }
        for mutation in mutations
    ]
    summary = {
        "schema_version": EVALUATOR_REDTEAM_VERSION,
        "environment": environment_record(),
        "seed": seed,
        "mutation_count": len(mutations),
        "passed_mutation_count": sum(
            bool(mutation["caught_by_expected_gate_only"])
            for mutation in mutations
        ),
        "failed_mutation_count": sum(
            not bool(mutation["caught_by_expected_gate_only"])
            for mutation in mutations
        ),
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "mutations.json", mutations)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        _build_report(mutations, checks), encoding="utf-8"
    )
    return mutations, checks
