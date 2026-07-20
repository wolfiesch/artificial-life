from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from amst.experiment import (
    ExperimentDefinition,
    SplitManifest,
    freeze_model_selection,
    write_experiment_plan,
)
from amst.experiment_cli import main

REPOSITORY = Path(__file__).resolve().parents[1]
EXPERIMENT = REPOSITORY / "configs/experiments/evogrid_behavioral_v0.1.json"
DEVELOPMENT_SPLIT = REPOSITORY / "configs/splits/evogrid_development_v0.1.json"
HELD_OUT_SPLIT = REPOSITORY / "configs/splits/evogrid_held_out_v0.1.json"


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def completed_workflow(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    root = tmp_path_factory.mktemp("experiment-workflow")
    development_plan = root / "development-plan.json"
    development_artifact = root / "development"
    selection = root / "selection.json"
    held_out_plan = root / "held-out-plan.json"
    held_out_artifact = root / "held-out"
    repeated_artifact = root / "held-out-repeat"

    assert (
        main(
            [
                "instantiate",
                "--experiment",
                str(EXPERIMENT),
                "--split",
                str(DEVELOPMENT_SPLIT),
                "--output",
                str(development_plan),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "run",
                "--plan",
                str(development_plan),
                "--output",
                str(development_artifact),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "freeze-selection",
                "--development-artifact",
                str(development_artifact),
                "--metric-id",
                "evogrid_adaptive_response",
                "--output",
                str(selection),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "instantiate",
                "--experiment",
                str(EXPERIMENT),
                "--split",
                str(HELD_OUT_SPLIT),
                "--selection",
                str(selection),
                "--output",
                str(held_out_plan),
            ]
        )
        == 0
    )
    for output in (held_out_artifact, repeated_artifact):
        assert (
            main(
                [
                    "run",
                    "--plan",
                    str(held_out_plan),
                    "--output",
                    str(output),
                ]
            )
            == 0
        )
    return {
        "root": root,
        "development": development_artifact,
        "selection": selection,
        "held_out": held_out_artifact,
        "held_out_repeat": repeated_artifact,
    }


def test_cli_workflow_is_reproducible_and_configuration_bound(
    completed_workflow: dict[str, Path],
) -> None:
    first = _read(completed_workflow["held_out"] / "summary.json")
    second = _read(completed_workflow["held_out_repeat"] / "summary.json")
    selection = _read(completed_workflow["selection"])
    scores = _read(completed_workflow["held_out"] / "scores.json")
    runtime = _read(completed_workflow["held_out"] / "runtime_diagnostics.json")

    assert first["evaluation_lane"] == "qualification_hidden"
    assert first["selection_policy"] == "evaluation_only"
    assert first["control_level"] == "tuning_withheld_public_after_freeze"
    assert first["isolation_status"] == "verified_disjoint"
    assert first["selection_sha256"] == selection["selection_sha256"]
    assert first["scientific_payload_sha256"] == second["scientific_payload_sha256"]
    assert first["failed_check_count"] == 0
    assert first["trajectory_count"] == 12
    assert first["metric_result_count"] == 12

    assert {record["metric_id"] for record in scores} == {"evogrid_adaptive_response"}
    assert all(record["evaluation_lane"] == "qualification_hidden" for record in scores)
    assert all(
        record["experiment_sha256"] == first["experiment_sha256"] for record in scores
    )
    assert all(record["split_sha256"] == first["split_sha256"] for record in scores)
    assert all(record["plan_sha256"] == first["plan_sha256"] for record in scores)
    assert all(
        record["selection_sha256"] == first["selection_sha256"] for record in scores
    )
    assert all(record["excluded_from_scientific_payload"] for record in runtime)


def test_held_out_plan_requires_selection() -> None:
    with pytest.raises(ValueError, match="require a frozen development selection"):
        write_experiment_plan(
            EXPERIMENT,
            HELD_OUT_SPLIT,
            Path("unused-held-out-plan.json"),
        )


def test_held_out_plan_rejects_seed_and_renamed_world_leakage(
    completed_workflow: dict[str, Path], tmp_path: Path
) -> None:
    held_out = _read(HELD_OUT_SPLIT)
    held_out["seeds"] = [101]
    seed_overlap = tmp_path / "seed-overlap.json"
    seed_overlap.write_text(json.dumps(held_out), encoding="utf-8")
    with pytest.raises(ValueError, match="seed overlap"):
        write_experiment_plan(
            EXPERIMENT,
            seed_overlap,
            tmp_path / "seed-overlap-plan.json",
            selection_path=completed_workflow["selection"],
        )

    development = _read(DEVELOPMENT_SPLIT)
    held_out["seeds"] = [303]
    held_out["worlds"] = [
        {
            **development["worlds"][0],
            "configuration_id": "renamed_development_world",
        }
    ]
    world_overlap = tmp_path / "world-overlap.json"
    world_overlap.write_text(json.dumps(held_out), encoding="utf-8")
    with pytest.raises(ValueError, match="world parameter overlap"):
        write_experiment_plan(
            EXPERIMENT,
            world_overlap,
            tmp_path / "world-overlap-plan.json",
            selection_path=completed_workflow["selection"],
        )


def test_invalid_and_outcome_filtered_declarations_fail_clearly(
    tmp_path: Path,
) -> None:
    experiment = _read(EXPERIMENT)
    experiment["metrics"] = []
    incomplete = tmp_path / "incomplete-experiment.json"
    incomplete.write_text(json.dumps(experiment), encoding="utf-8")
    with pytest.raises(ValueError, match="experiment.metrics must not be empty"):
        ExperimentDefinition.load(incomplete)

    split = _read(DEVELOPMENT_SPLIT)
    split["performance_based_filtering"] = True
    filtered = tmp_path / "outcome-filtered-split.json"
    filtered.write_text(json.dumps(split), encoding="utf-8")
    with pytest.raises(ValueError, match="cannot depend on observed outcomes"):
        SplitManifest.load(filtered)


def test_tampered_development_artifact_cannot_be_frozen(
    completed_workflow: dict[str, Path], tmp_path: Path
) -> None:
    tampered = tmp_path / "tampered-development"
    shutil.copytree(completed_workflow["development"], tampered)
    scores_path = tampered / "scores.json"
    scores = _read(scores_path)
    scores[0]["score"] = float(scores[0]["score"]) + 1.0
    scores_path.write_text(json.dumps(scores), encoding="utf-8")

    with pytest.raises(ValueError, match="component hash mismatch: scores.json"):
        freeze_model_selection(tampered, tmp_path / "invalid-selection.json")
