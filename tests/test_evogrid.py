from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from amst.evogrid import (
    ADAPTATION_IMPROVEMENT_MIN,
    CONDITIONS,
    EXPECTED_LABELS,
    GENOME_VALUES,
    GRID_SIZE,
    HEREDITY_ADVANTAGE_MIN,
    SELECTION_CORRELATION_MIN,
    SHIFT_STEP,
    STEPS,
    build_evogrid_panel,
)
from amst.evogrid_evaluate import run_evogrid_qualification


def test_panel_shares_initial_population_and_records_evidence() -> None:
    panel = build_evogrid_panel(101)
    assert len(panel) == 7
    first_states = {trajectory.states[0].tobytes() for trajectory in panel}
    assert len(first_states) == 1
    for trajectory in panel:
        assert trajectory.events is not None
        assert len(trajectory.events) == 128
        assert trajectory.frames is not None
        assert trajectory.frames.shape == (16, 24, 24, 3)
        if trajectory.condition_id == "frozen":
            assert trajectory.lineage is None
        else:
            assert trajectory.lineage is not None
            assert len(trajectory.lineage) == 127 * 24 * 24


def test_causal_labels_match_declared_ablation_matrix() -> None:
    for trajectory in build_evogrid_panel(101):
        for label, expected in EXPECTED_LABELS[trajectory.condition_id].items():
            assert trajectory.labels[label] == expected, (
                trajectory.condition_id,
                label,
                trajectory.metadata["label_diagnostics"],
            )


def test_evolving_condition_improves_in_common_garden() -> None:
    evolving = build_evogrid_panel(101)[0]
    diagnostics = evolving.metadata["label_diagnostics"]
    assert diagnostics["common_garden_improvement"] > 0.05
    assert evolving.events is not None
    assert evolving.events[SHIFT_STEP - 1]["environment_target"] == 3
    assert evolving.events[SHIFT_STEP]["environment_target"] == 12


def test_machine_readable_configs_match_the_engine() -> None:
    root = Path(__file__).resolve().parents[1]
    fixture = json.loads((root / "configs/fixtures/evogrid.json").read_text())
    labels = json.loads((root / "configs/labels/evogrid.json").read_text())
    assert fixture["grid_size"] == GRID_SIZE
    assert fixture["steps"] == STEPS
    assert fixture["environment_shift_step"] == SHIFT_STEP
    assert fixture["genome_values"] == GENOME_VALUES
    assert fixture["conditions"] == [asdict(condition) for condition in CONDITIONS]
    assert labels["heredity_parent_advantage_min"] == HEREDITY_ADVANTAGE_MIN
    assert (
        labels["selection_reward_descendant_correlation_min"]
        == SELECTION_CORRELATION_MIN
    )
    assert (
        labels["adaptation_common_garden_improvement_min"] == ADAPTATION_IMPROVEMENT_MIN
    )


def test_evogrid_is_reproducible() -> None:
    first = build_evogrid_panel(77)
    second = build_evogrid_panel(77)
    assert [item.state_sha256 for item in first] == [
        item.state_sha256 for item in second
    ]
    assert [item.event_sha256 for item in first] == [
        item.event_sha256 for item in second
    ]
    assert [item.lineage_sha256 for item in first] == [
        item.lineage_sha256 for item in second
    ]


def test_qualification_writes_immutable_artifacts(tmp_path: Path) -> None:
    output = tmp_path / "evogrid"
    trajectories, checks = run_evogrid_qualification(output, (101, 202))
    assert len(trajectories) == 14
    assert all(item["passed"] for item in checks)
    summary = json.loads((output / "summary.json").read_text())
    assert summary["trajectory_count"] == 14
    assert summary["metric_result_count"] == 56
    assert summary["ok_metric_result_count"] == 54
    assert summary["unsupported_metric_result_count"] == 2
    assert summary["error_metric_result_count"] == 0
    assert summary["failed_check_count"] == 0
    assert (output / "scores.json").exists()
    assert len(list((output / "fixtures").glob("*/events.npz"))) == 14
    assert len(list((output / "fixtures").glob("*/lineage.npz"))) == 12
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_evogrid_qualification(output, (101, 202))
