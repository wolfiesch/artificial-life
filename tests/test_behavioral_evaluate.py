from __future__ import annotations

import json
from pathlib import Path

from amst.artifacts import write_json, write_trajectory
from amst.behavioral_evaluate import run_behavioral_regression
from amst.evogrid import BASELINE_WORLD_CONFIG, build_evogrid_panel
from amst.metrics.behavioral import evogrid_behavioral_metrics_v2
from amst.transforms import build_appearance_panel


def _visual_source(root: Path) -> None:
    root.mkdir()
    fixture_root = root / "fixtures"
    fixture_root.mkdir()
    evolving = build_evogrid_panel(101)[0]
    for trajectory in build_appearance_panel((evolving,)):
        write_trajectory(root, trajectory, revision={"commit": "test", "dirty": False})
    write_json(
        root / "summary.json",
        {
            "schema_version": "visual-qualification-v0.1",
            "failed_check_count": 0,
            "error_metric_result_count": 0,
            "summary_sha256": "test-source-summary",
        },
    )


def test_behavioral_regression_writes_complete_artifact(tmp_path: Path) -> None:
    source = tmp_path / "visual-source"
    output = tmp_path / "behavioral-output"
    _visual_source(source)
    checks, summary = run_behavioral_regression(
        source,
        output,
        causal_seeds=(101,),
        causal_world_configs=(BASELINE_WORLD_CONFIG,),
    )
    assert all(check["passed"] for check in checks)
    assert summary["source_trajectory_count"] == 1
    assert summary["rendered_trajectory_count"] == 12
    assert summary["rendered_metric_result_count"] == 24
    assert summary["invariance_comparison_count"] == 2
    assert summary["causal_trajectory_count"] == 7
    assert summary["causal_metric_result_count"] == 14
    assert summary["failed_check_count"] == 0
    assert (output / "render_invariance_scores.json").exists()
    assert (output / "causal_analysis.json").exists()
    assert (output / "report.md").exists()

    condition_means = json.loads((output / "condition_means.json").read_text())
    assert condition_means["evolving"]["evogrid_adaptive_response"] > max(
        values["evogrid_adaptive_response"]
        for condition, values in condition_means.items()
        if condition != "evolving"
    )


def test_behavioral_regression_refuses_failed_source(tmp_path: Path) -> None:
    source = tmp_path / "failed-source"
    source.mkdir()
    write_json(
        source / "summary.json",
        {"failed_check_count": 1, "error_metric_result_count": 0},
    )
    try:
        run_behavioral_regression(source, tmp_path / "output")
    except ValueError as error:
        assert str(error) == "source visual qualification has failed experiment gates"
    else:
        raise AssertionError("failed visual source should be rejected")


def test_v2_behavioral_regression_uses_defended_versions(tmp_path: Path) -> None:
    source = tmp_path / "visual-source-v2"
    output = tmp_path / "behavioral-output-v2"
    _visual_source(source)
    checks, summary = run_behavioral_regression(
        source,
        output,
        causal_seeds=(101,),
        causal_world_configs=(BASELINE_WORLD_CONFIG,),
        metrics=evogrid_behavioral_metrics_v2(),
        schema_version="behavioral-regression-v0.2",
    )
    assert all(check["passed"] for check in checks)
    assert summary["schema_version"] == "behavioral-regression-v0.2"
    assert summary["metric_versions"] == {
        "evogrid_adaptive_response": "0.2.0-development",
        "evogrid_state_dynamics_novelty": "0.2.0-development",
    }
