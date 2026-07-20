from __future__ import annotations

import json
from pathlib import Path

import pytest

from amst.evaluator_redteam import run_evaluator_redteam


def test_evaluator_redteam_catches_each_corruption_and_writes_artifact(
    tmp_path: Path,
) -> None:
    output = tmp_path / "evaluator-redteam"
    mutations, checks = run_evaluator_redteam(output, seed=101)
    assert len(mutations) == 4
    assert all(mutation["caught_by_expected_gate_only"] for mutation in mutations)
    assert all(check["passed"] for check in checks)
    assert {mutation["mutation_id"] for mutation in mutations} == {
        "appearance_source_state_hash_lie",
        "genealogy_inactive_parent",
        "score_direction_single_row_reversal",
        "score_direction_systematic_reversal",
    }
    summary = json.loads((output / "summary.json").read_text())
    assert summary["mutation_count"] == 4
    assert summary["passed_mutation_count"] == 4
    assert summary["failed_mutation_count"] == 0
    assert summary["failed_check_count"] == 0
    assert (output / "mutations.json").exists()
    assert (output / "checks.json").exists()
    assert (output / "report.md").exists()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_evaluator_redteam(output, seed=101)
