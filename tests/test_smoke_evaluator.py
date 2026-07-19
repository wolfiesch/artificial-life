from __future__ import annotations

import json
from pathlib import Path

import pytest

from amst.evaluate import run_smoke


def test_smoke_run_writes_complete_immutable_artifacts(tmp_path: Path) -> None:
    output = tmp_path / "smoke"
    results, checks = run_smoke(output)
    assert len(results) == 20
    assert all(item["passed"] for item in checks)
    assert (output / "report.md").exists()
    summary = json.loads((output / "summary.json").read_text())
    assert summary["fixture_count"] == 5
    assert summary["metric_result_count"] == 20
    assert summary["ok_result_count"] == 15
    assert summary["unsupported_result_count"] == 5
    assert summary["error_result_count"] == 0
    assert summary["failed_check_count"] == 0
    assert set(summary["environment"]) >= {"source_commit", "source_dirty"}
    assert len(list((output / "fixtures").glob("*/manifest.json"))) == 5

    manifests = [
        json.loads(path.read_text())
        for path in (output / "fixtures").glob("*/manifest.json")
    ]
    assert all(
        set(item["source_revision"]) == {"commit", "dirty"} for item in manifests
    )

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_smoke(output)


def test_smoke_run_is_reproducible_across_output_directories(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    run_smoke(first, seed=41)
    run_smoke(second, seed=41)
    first_summary = json.loads((first / "summary.json").read_text())
    second_summary = json.loads((second / "summary.json").read_text())
    assert (
        first_summary["fixture_manifest_hashes"]
        == second_summary["fixture_manifest_hashes"]
    )
