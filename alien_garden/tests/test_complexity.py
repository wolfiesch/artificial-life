from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from alien_garden.cli import main
from alien_garden.complexity import (
    COMPLEXITY_COMPONENTS,
    COMPLEXITY_DESCRIPTOR_SCHEMA,
    COMPLEXITY_GATES,
    COMPLEXITY_INDEX_SCHEMA,
    build_complexity_index,
    descriptor_from_states,
)
from alien_garden.contracts import WorldState
from alien_garden.exploration import (
    ExpeditionSpec,
    NumericRange,
    SteeringWeights,
    run_expedition,
)


PROJECT = Path(__file__).parents[1]
REFERENCE = PROJECT / "configs" / "reference_world.json"
RUN_ID = "a" * 64


def _states(
    *,
    moving: bool = True,
    channel_separated: bool = True,
    scale: float = 1.0,
    step_scale: int = 1,
) -> tuple[WorldState, ...]:
    sequence = []
    for index, step in enumerate((0, 8, 16, 24, 32, 40)):
        fields = np.zeros((3, 64, 64), dtype=np.float32)
        offset_y = index if moving else 0
        offset_x = index * 2 if moving else 0
        regions = ((10, 10), (10, 34), (34, 10), (34, 34))
        for region_index, (top, left) in enumerate(regions):
            channel = region_index % 3 if channel_separated else 0
            fields[
                channel,
                (top + offset_y) % 64 : (top + offset_y) % 64 + 7,
                (left + offset_x) % 64 : (left + offset_x) % 64 + 7,
            ] = scale
        if not channel_separated:
            fields[1] = fields[0]
            fields[2] = fields[0]
        sequence.append(WorldState(step=step * step_scale, fields=fields))
    return tuple(sequence)


def _uniform_states() -> tuple[WorldState, ...]:
    return tuple(
        WorldState(step=step, fields=np.ones((3, 64, 64), dtype=np.float32))
        for step in (0, 8, 16, 24, 32, 40)
    )


def _canonical(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _tiny_reference(tmp_path: Path) -> Path:
    values = json.loads(REFERENCE.read_text(encoding="utf-8"))
    values["world"].update({"height": 64, "width": 64, "kernel_radius": 10})
    values["initial_state"].update({"patch_size": 20, "amplitude": 0.35})
    values["run"] = {
        "steps": 4,
        "checkpoints": [0, 1, 2, 3, 4],
        "expected_sha256": {str(step): "0" * 64 for step in range(5)},
    }
    path = tmp_path / "tiny-reference.json"
    path.write_bytes(_canonical(values))
    return path


def test_complexity_descriptor_is_deterministic_normalized_and_invariant() -> None:
    baseline = descriptor_from_states(_states(), source_run_id=RUN_ID)
    repeated = descriptor_from_states(_states(), source_run_id=RUN_ID)
    scaled = descriptor_from_states(_states(scale=2.0), source_run_id=RUN_ID)
    slower_clock = descriptor_from_states(_states(step_scale=2), source_run_id=RUN_ID)
    rolled = descriptor_from_states(
        tuple(
            WorldState(
                step=state.step,
                fields=np.roll(state.fields, (11, -7), axis=(1, 2)),
            )
            for state in _states()
        ),
        source_run_id=RUN_ID,
    )

    assert baseline.document == repeated.document
    assert baseline.to_dict()["schema_version"] == COMPLEXITY_DESCRIPTOR_SCHEMA
    assert tuple(baseline.components) == COMPLEXITY_COMPONENTS
    assert tuple(baseline.gates) == COMPLEXITY_GATES
    assert all(0.0 <= value <= 1.0 for value in baseline.components.values())
    assert scaled.components == pytest.approx(baseline.components, abs=1e-12)
    assert slower_clock.components == pytest.approx(baseline.components, abs=1e-12)
    assert slower_clock.phase_schedule_sha256 == baseline.phase_schedule_sha256
    assert rolled.components == pytest.approx(baseline.components, abs=1e-12)


def test_descriptor_separates_structure_roles_motion_and_uniform_fields() -> None:
    moving = descriptor_from_states(_states(), source_run_id=RUN_ID)
    static = descriptor_from_states(_states(moving=False), source_run_id=RUN_ID)
    mixed_channels = descriptor_from_states(
        _states(channel_separated=False), source_run_id=RUN_ID
    )
    uniform = descriptor_from_states(_uniform_states(), source_run_id=RUN_ID)

    assert moving.components["module_diversity"] >= 0.4
    assert moving.components["coordinated_dynamics"] >= 0.8
    assert moving.components["temporal_sustainment"] >= 0.9
    assert moving.components["regional_channel_differentiation"] >= 0.5
    assert static.components["coordinated_dynamics"] == 0.0
    assert static.gates["organized_activity"] is False
    assert (
        mixed_channels.components["regional_channel_differentiation"]
        < moving.components["regional_channel_differentiation"]
    )
    assert uniform.gates["non_uniform"] is False
    assert uniform.gates["meaningful_structure"] is False
    assert uniform.gates["organized_activity"] is False
    assert uniform.eligible is False


def test_complexity_index_is_hash_bound_no_clobber_and_available_from_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reference = _tiny_reference(tmp_path)
    specification = ExpeditionSpec(
        name="complexity-index-test",
        reference_case_id="two_channel_teardrop_v0.1",
        reference_case_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
        seed=31,
        budget=1,
        archive_capacity=1,
        parameter_ranges={
            "initial_state.amplitude": NumericRange(0.25, 0.45),
        },
        steering=SteeringWeights(),
    )
    workspace = tmp_path / "workspace"
    archive = run_expedition(workspace, specification, reference)
    output = tmp_path / "complexity-index.json"

    assert build_complexity_index(workspace, output) == output
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["schema_version"] == COMPLEXITY_INDEX_SCHEMA
    assert document["expedition_id"] == archive.expedition_id
    assert document["indexed_count"] == 1
    assert len(document["records"]) == 1
    assert len(document["champion_candidate_ids"]) == 1
    assert "not biological modules" in document["proof_boundary"]
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        build_complexity_index(workspace, output)

    cli_output = tmp_path / "cli-complexity-index.json"
    assert (
        main(
            [
                "index-complexity",
                str(workspace),
                "--output",
                str(cli_output),
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == COMPLEXITY_INDEX_SCHEMA
    assert payload["indexed"] == 1
    assert payload["champions"] == 1
