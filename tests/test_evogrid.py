from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from amst.evogrid import (
    ADAPTATION_IMPROVEMENT_MIN,
    BASELINE_WORLD_CONFIG,
    CONDITIONS,
    DEVELOPMENT_WORLD_CONFIGS,
    EXPECTED_LABELS,
    GENOME_VALUES,
    GRID_SIZE,
    HEREDITY_ADVANTAGE_MIN,
    SELECTION_CORRELATION_MIN,
    SHIFT_STEP,
    STEPS,
    build_evogrid_panel,
    run_evogrid_condition,
    evogrid_resource_field,
    evogrid_reward,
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


def test_public_reward_helpers_reproduce_logged_scientific_reward() -> None:
    evolving = build_evogrid_panel(101)[0]
    assert evolving.events is not None
    world_config = evolving.metadata["world_config"]
    for step in (0, SHIFT_STEP, STEPS - 1):
        target = int(evolving.events[step]["environment_target"])
        field = evogrid_resource_field(target)
        reward = evogrid_reward(
            evolving.states[step], field, float(world_config["reward_sigma"])
        )
        assert float(evolving.events[step]["mean_reward"]) == pytest.approx(
            float(reward.mean()), abs=1e-6
        )


def test_machine_readable_configs_match_the_engine() -> None:
    root = Path(__file__).resolve().parents[1]
    fixture = json.loads((root / "configs/fixtures/evogrid.json").read_text())
    labels = json.loads((root / "configs/labels/evogrid.json").read_text())
    assert fixture["grid_size"] == GRID_SIZE
    assert fixture["steps"] == STEPS
    assert fixture["genome_values"] == GENOME_VALUES
    assert fixture["world_configurations"] == [
        asdict(configuration) for configuration in DEVELOPMENT_WORLD_CONFIGS
    ]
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


def test_step_observer_does_not_change_scientific_trajectory() -> None:
    observed: list[tuple[int, bytes, int]] = []

    def observe(time: int, state, event) -> None:
        observed.append((time, state.tobytes(), int(event[0]["time"])))

    condition = CONDITIONS[0]
    baseline = run_evogrid_condition(condition, 101)
    instrumented = run_evogrid_condition(condition, 101, on_step=observe)

    assert len(observed) == STEPS
    assert [item[0] for item in observed] == list(range(STEPS))
    assert [item[2] for item in observed] == list(range(STEPS))
    assert observed[0][1] == baseline.states[0].tobytes()
    assert observed[-1][1] == baseline.states[-1].tobytes()
    assert instrumented.state_sha256 == baseline.state_sha256
    assert instrumented.event_sha256 == baseline.event_sha256
    assert instrumented.lineage_sha256 == baseline.lineage_sha256


@pytest.mark.parametrize("world_config", DEVELOPMENT_WORLD_CONFIGS)
def test_development_worlds_keep_the_positive_anchor(world_config) -> None:
    panel = build_evogrid_panel(101, world_config)
    for trajectory in panel:
        for label, expected in EXPECTED_LABELS[trajectory.condition_id].items():
            assert trajectory.labels[label] == expected, (
                world_config.configuration_id,
                trajectory.condition_id,
                label,
                trajectory.metadata["label_diagnostics"],
            )
    evolving = panel[0]
    assert evolving.labels == {
        **EXPECTED_LABELS["evolving"],
        "N": "unknown",
        "E": "not_applicable",
    }
    assert evolving.metadata["configuration_id"] == world_config.configuration_id


def test_world_mutation_multiplier_does_not_redefine_high_churn_control() -> None:
    higher_mutation = next(
        config
        for config in DEVELOPMENT_WORLD_CONFIGS
        if config.configuration_id == "higher_mutation"
    )
    high_churn = next(
        trajectory
        for trajectory in build_evogrid_panel(101, higher_mutation)
        if trajectory.condition_id == "high_churn"
    )
    assert high_churn.metadata["effective_mutation_rate"] == 0.8
    assert high_churn.labels["H"] == "present"
    assert high_churn.labels["M"] == "present"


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
    assert summary["world_configuration_ids"] == [
        BASELINE_WORLD_CONFIG.configuration_id
    ]
    assert (output / "scores.json").exists()
    assert len(list((output / "fixtures").glob("*/events.npz"))) == 14
    assert len(list((output / "fixtures").glob("*/lineage.npz"))) == 12
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_evogrid_qualification(output, (101, 202))


def test_multiworld_qualification_writes_paired_analysis(tmp_path: Path) -> None:
    output = tmp_path / "evogrid-development"
    trajectories, checks = run_evogrid_qualification(
        output,
        (101,),
        world_configs=DEVELOPMENT_WORLD_CONFIGS[:2],
    )
    assert len(trajectories) == 14
    assert all(item["passed"] for item in checks)
    analysis = json.loads((output / "paired_analysis.json").read_text())
    assert analysis["independent_unit"] == "world_configuration"
    assert analysis["configuration_ids"] == ["baseline", "early_shift"]
    assert len(analysis["comparisons"]) == 3
    assert all(
        measure["configuration_count"] == 2
        for comparison in analysis["comparisons"]
        for measure in comparison["measures"]
    )


def test_modes_qualification_writes_auditable_time_series(tmp_path: Path) -> None:
    output = tmp_path / "evogrid-modes"
    trajectories, checks = run_evogrid_qualification(
        output,
        (101,),
        include_modes=True,
    )
    assert len(trajectories) == 7
    assert all(item["passed"] for item in checks)
    profiles = json.loads((output / "modes_profiles.json").read_text())
    assert len(profiles) == 6
    assert all(len(profile["observation_times"]) == 120 for profile in profiles)
    assert all(
        len(profile["persistent_component_counts"]) == 120 for profile in profiles
    )
    summary = json.loads((output / "summary.json").read_text())
    assert summary["modes_profile_count"] == 6
