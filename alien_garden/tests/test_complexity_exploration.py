from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

import alien_garden.complexity_exploration as staged
from alien_garden.cli import main
from alien_garden.complexity import descriptor_from_states
from alien_garden.complexity_exploration import (
    ComplexityExpeditionSpec,
    StageSchedule,
    benchmark_complexity_expedition,
    load_complexity_expedition_spec,
    run_complexity_expedition,
)
from alien_garden.contracts import WorldState
from alien_garden.exploration import NumericRange

PROJECT = Path(__file__).parents[1]
GIANT_WORLD = PROJECT / "configs" / "giant_modular_world_v0.1.json"
GIANT_EXPEDITION = PROJECT / "configs" / "giant_modular_complexity_expedition_v0.2.json"


def _canonical(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _tiny_reference(tmp_path: Path) -> Path:
    values = json.loads(GIANT_WORLD.read_text(encoding="utf-8"))
    values["world"].update({"height": 64, "width": 64, "kernel_radius": 10})
    values["initial_state"].update(
        {"patch_size": 16, "centers": [[0.42, 0.42], [0.58, 0.58]]}
    )
    values["run"] = {
        "steps": 4,
        "checkpoints": [0, 1, 2, 3, 4],
        "expected_sha256": {str(step): "0" * 64 for step in range(5)},
    }
    path = tmp_path / "tiny-reference.json"
    path.write_bytes(_canonical(values))
    return path


def _spec(reference: Path) -> ComplexityExpeditionSpec:
    return ComplexityExpeditionSpec(
        name="tiny-complexity-search",
        reference_case_id="giant_modular_three_channel_v0.1",
        reference_case_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
        seed=77,
        budget=3,
        archive_capacity=2,
        promotion_budget=1,
        parameter_ranges={
            "rule.temperature": NumericRange(0.45, 0.85),
            "rule.kernels.0.growth_center": NumericRange(0.14, 0.30),
        },
        mutation_groups={
            "global": ("rule.temperature",),
            "target_0": ("rule.kernels.0.growth_center",),
        },
        early=StageSchedule(4, (0, 1, 2, 3, 4)),
        long=StageSchedule(8, (0, 2, 4, 6, 8)),
        mutation_scale=0.08,
    )


def _eligible_descriptor(artifact):
    states = []
    for index, source in enumerate(artifact.states):
        fields = np.zeros((3, 64, 64), dtype=np.float32)
        for region_index, (top, left) in enumerate(
            ((10, 10), (10, 34), (34, 10), (34, 34))
        ):
            y = (top + index) % 64
            x = (left + 2 * index) % 64
            fields[region_index % 3, y : y + 7, x : x + 7] = 1.0
        states.append(WorldState(step=source.step, fields=fields))
    return descriptor_from_states(states, source_run_id=artifact.spec.run_id)


def test_committed_rule_only_spec_is_canonical_and_channel_complete() -> None:
    spec = load_complexity_expedition_spec(GIANT_EXPEDITION)

    assert spec.document == GIANT_EXPEDITION.read_bytes()
    assert len(spec.parameter_ranges) == 27
    assert "initial_state.amplitude" not in spec.parameter_ranges
    assert spec.early.normalized_phases == spec.long.normalized_phases
    assert set(spec.mutation_groups) == {"global", "target_0", "target_1", "target_2"}
    for kernel in range(6):
        for name in ("radius_scale", "growth_center", "growth_width", "growth_weight"):
            assert f"rule.kernels.{kernel}.{name}" in spec.parameter_ranges


def test_stage_schedules_must_be_proportional() -> None:
    reference_hash = hashlib.sha256(GIANT_WORLD.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="proportional checkpoints"):
        ComplexityExpeditionSpec(
            name="bad-schedule",
            reference_case_id="giant_modular_three_channel_v0.1",
            reference_case_sha256=reference_hash,
            seed=1,
            budget=1,
            archive_capacity=1,
            promotion_budget=0,
            parameter_ranges={
                "rule.temperature": NumericRange(0.4, 0.9),
                "rule.kernels.0.growth_center": NumericRange(0.14, 0.30),
            },
            mutation_groups={
                "global": ("rule.temperature",),
                "target_0": ("rule.kernels.0.growth_center",),
            },
            early=StageSchedule(4, (0, 1, 2, 3, 4)),
            long=StageSchedule(8, (0, 1, 2, 4, 8)),
        )

    with pytest.raises(ValueError, match="shared early horizon"):
        ComplexityExpeditionSpec(
            name="missing-shared-horizon",
            reference_case_id="giant_modular_three_channel_v0.1",
            reference_case_sha256=reference_hash,
            seed=1,
            budget=1,
            archive_capacity=1,
            promotion_budget=0,
            parameter_ranges={
                "rule.temperature": NumericRange(0.4, 0.9),
                "rule.kernels.0.growth_center": NumericRange(0.14, 0.30),
            },
            mutation_groups={
                "global": ("rule.temperature",),
                "target_0": ("rule.kernels.0.growth_center",),
            },
            early=StageSchedule(4, (0, 1, 2, 3, 4)),
            long=StageSchedule(12, (0, 3, 6, 9, 12)),
        )


def test_search_uses_six_axis_archive_and_freezes_earned_long_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reference = _tiny_reference(tmp_path)
    spec = _spec(reference)
    monkeypatch.setattr(staged, "descriptor_from_artifact", _eligible_descriptor)
    workspace = tmp_path / "guided"

    partial = run_complexity_expedition(workspace, spec, reference, max_candidates=2)
    assert partial.evaluated_count == 2
    assert all(record.long_stage is None for record in partial.records)
    assert len(partial.champion_candidate_ids) <= spec.archive_capacity
    assert all(record.genotype.seed == spec.seed for record in partial.records)
    assert any(record.parent_ids for record in partial.records)
    assert all(
        "differentiation_gain_bin" in record.search_cell for record in partial.records
    )

    complete = run_complexity_expedition(workspace, spec, reference)
    promoted = [record for record in complete.records if record.long_stage is not None]
    plan = json.loads((workspace / "promotion-plan.json").read_text(encoding="utf-8"))
    assert complete.evaluated_count == spec.budget
    assert len(promoted) == spec.promotion_budget
    assert plan["candidate_ids"] == [promoted[0].candidate_id]
    assert plan["policy"]["backfill_after_failure"] is False
    assert promoted[0].long_stage is not None
    assert (
        promoted[0].long_stage.descriptor.phase_schedule_sha256
        == promoted[0].early_descriptor.phase_schedule_sha256
    )

    repeated = run_complexity_expedition(tmp_path / "repeat", spec, reference)
    assert repeated.to_dict() == complete.to_dict()


def test_frozen_promotion_plan_refuses_mismatched_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reference = _tiny_reference(tmp_path)
    spec = _spec(reference)
    monkeypatch.setattr(staged, "descriptor_from_artifact", _eligible_descriptor)
    workspace = tmp_path / "guided"
    run_complexity_expedition(workspace, spec, reference)
    plan_path = workspace / "promotion-plan.json"
    plan_path.write_text("{}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="refusing to overwrite mismatched"):
        run_complexity_expedition(workspace, spec, reference)


def test_archive_search_cells_are_recomputed_from_bound_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reference = _tiny_reference(tmp_path)
    spec = _spec(reference)
    monkeypatch.setattr(staged, "descriptor_from_artifact", _eligible_descriptor)
    workspace = tmp_path / "guided"
    run_complexity_expedition(workspace, spec, reference, max_candidates=1)
    archive_path = workspace / "archive.json"
    archive = json.loads(archive_path.read_text(encoding="utf-8"))
    archive["records"][0]["search_cell"]["cell_id"] = "tampered-cell"
    archive_path.write_bytes(_canonical(archive))

    with pytest.raises(ValueError, match="search cell does not match"):
        run_complexity_expedition(workspace, spec, reference, max_candidates=0)


def test_cli_runs_bounded_complexity_search(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reference = _tiny_reference(tmp_path)
    spec = _spec(reference)
    config = tmp_path / "complexity-expedition.json"
    config.write_bytes(spec.document)
    workspace = tmp_path / "cli-workspace"

    assert (
        main(
            [
                "run-complexity-expedition",
                "--config",
                str(config),
                "--reference-case",
                str(reference),
                "--workspace",
                str(workspace),
                "--max-candidates",
                "1",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["evaluated"] == 1
    assert payload["strategy"] == "complexity_guided"


def test_benchmark_discloses_equal_early_and_earned_long_budgets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reference = _tiny_reference(tmp_path)
    spec = _spec(reference)
    monkeypatch.setattr(staged, "descriptor_from_artifact", _eligible_descriptor)

    partial = benchmark_complexity_expedition(
        tmp_path / "benchmark", spec, reference, max_candidates=1
    )
    assert partial.name == "benchmark-0001.json"
    run_complexity_expedition(
        tmp_path / "benchmark" / "guided",
        spec,
        reference,
        max_candidates=1,
    )
    recovered = benchmark_complexity_expedition(
        tmp_path / "benchmark", spec, reference, max_candidates=1
    )
    assert recovered.name == "benchmark-0002.json"
    path = benchmark_complexity_expedition(tmp_path / "benchmark", spec, reference)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["schema_version"] == "alien-garden-complexity-benchmark-v0.2"
    assert report["evaluation_budget_per_lane"] == spec.budget
    assert report["guided"]["executed_transitions"]["early"] == 12
    assert report["random"]["executed_transitions"]["early"] == 12
    assert report["guided"]["executed_transitions"]["long"] == 8
    assert report["random"]["executed_transitions"]["long"] == 8
