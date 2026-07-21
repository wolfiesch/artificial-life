from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from alien_garden.capture import (
    CAPTURE_SCHEMA,
    OFFLINE_RENDERER_VERSION,
    CameraShot,
    CinematicTour,
    load_tour,
    render_cinematic_frame,
    render_offline_tour,
    write_tour,
)
from alien_garden.experiment_runner import execute_experiment
from alien_garden.experiments import ExperimentSpec
from alien_garden.reference_case import load_reference_case
from alien_garden.run_artifact import write_run_artifact

PROJECT = Path(__file__).resolve().parents[1]
CASE_PATH = PROJECT / "configs/reference_world.json"


def _artifact(tmp_path: Path) -> Path:
    case = load_reference_case(CASE_PATH)
    document = CASE_PATH.read_bytes()
    spec = ExperimentSpec(
        case_id=case.identifier,
        case_sha256=hashlib.sha256(document).hexdigest(),
        condition="capture-test",
        seed=73,
        steps=2,
        checkpoints=(0, 1, 2),
    )
    return write_run_artifact(
        tmp_path / "capture.agrun",
        execute_experiment(spec, CASE_PATH, project_root=PROJECT),
    )


def _tour() -> CinematicTour:
    return CinematicTour(
        title="Microscope passage",
        fps=24,
        width=96,
        height=64,
        transition_frames=2,
        shots=(
            CameraShot(step=0, hold_frames=2, zoom=1.0, palette="aurora"),
            CameraShot(
                step=2,
                hold_frames=2,
                center_x=0.6,
                center_y=0.4,
                zoom=2.0,
                exposure=3.0,
                palette="abyss",
            ),
        ),
    )


def test_tour_round_trips_and_accepts_human_readable_json(tmp_path: Path) -> None:
    path = write_tour(tmp_path / "tour.json", _tour())

    assert load_tour(path) == _tour()
    with pytest.raises(FileExistsError):
        write_tour(path, _tour())

    pretty = tmp_path / "pretty.json"
    pretty.write_text(json.dumps(_tour().to_dict(), indent=2), encoding="utf-8")
    assert load_tour(pretty) == _tour()


def test_offline_capture_is_deterministic_and_source_bound(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path)

    first = render_offline_tour(artifact, _tour(), tmp_path / "first")
    second = render_offline_tour(artifact, _tour(), tmp_path / "second")
    first_manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
    second_manifest = json.loads((second / "manifest.json").read_text(encoding="utf-8"))

    assert first_manifest == second_manifest
    assert first_manifest["schema_version"] == CAPTURE_SCHEMA
    assert first_manifest["deterministic_png_sequence"] is True
    assert first_manifest["renderer_version"] == OFFLINE_RENDERER_VERSION
    assert first_manifest["frame_count"] == 6
    assert {frame["source_step"] for frame in first_manifest["frames"]} == {0, 2}
    step_zero = next(
        frame for frame in first_manifest["frames"] if frame["source_step"] == 0
    )
    step_two = next(
        frame for frame in first_manifest["frames"] if frame["source_step"] == 2
    )
    assert step_zero["previous_source_step"] is None
    assert step_zero["previous_state_sha256"] is None
    assert step_two["previous_source_step"] == 1
    assert step_two["previous_state_sha256"]
    for left, right in zip(
        sorted((first / "frames").glob("*.png")),
        sorted((second / "frames").glob("*.png")),
        strict=True,
    ):
        assert left.read_bytes() == right.read_bytes()


def test_capture_rejects_unrecorded_simulation_steps(tmp_path: Path) -> None:
    artifact = _artifact(tmp_path)
    invalid = CinematicTour(
        title="Unavailable state",
        fps=30,
        width=64,
        height=64,
        transition_frames=0,
        shots=(CameraShot(step=99),),
    )

    with pytest.raises(ValueError, match="unavailable replay checkpoints"):
        render_offline_tour(artifact, invalid, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()


def test_capture_rejects_excessive_working_memory_before_rendering(
    tmp_path: Path,
) -> None:
    artifact = _artifact(tmp_path)
    excessive = CinematicTour(
        title="Excessive frame",
        fps=30,
        width=7680,
        height=4320,
        transition_frames=0,
        shots=(CameraShot(step=0, hold_frames=1),),
    )

    with pytest.raises(ValueError, match="working-memory estimate"):
        render_offline_tour(artifact, excessive, tmp_path / "excessive")
    assert not (tmp_path / "excessive").exists()


def test_cinematic_frame_motion_is_deterministic_and_previous_state_bound() -> None:
    current = np.zeros((2, 8, 8), dtype=np.float32)
    previous = np.zeros_like(current)
    current[0, 3:5, 4:6] = 0.32
    previous[0, 3:5, 2:4] = 0.32

    without_motion = render_cinematic_frame(current, width=64, height=64)
    first = render_cinematic_frame(
        current, previous_fields=previous, width=64, height=64
    )
    second = render_cinematic_frame(
        current, previous_fields=previous, width=64, height=64
    )

    assert np.array_equal(first, second)
    assert not np.array_equal(first, without_motion)


def test_cinematic_frame_rejects_invalid_previous_state() -> None:
    current = np.zeros((2, 8, 8), dtype=np.float32)

    with pytest.raises(ValueError, match="previous fields"):
        render_cinematic_frame(
            current,
            previous_fields=np.zeros((1, 8, 8), dtype=np.float32),
            width=64,
            height=64,
        )
