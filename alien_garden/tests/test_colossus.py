from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from alien_garden.colossus import COLOSSUS_TRIAL_SCHEMA, prepare_colossus_case
from alien_garden.flow_lenia import ReferenceFlowLenia
from alien_garden.reference_case import load_reference_case, parse_reference_case


PROJECT = Path(__file__).parents[1]
COLOSSUS_PATH = PROJECT / "configs" / "giant_modular_colossus_285a_v0.1.json"


def _canonical(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def test_colossus_case_exactly_scales_its_declared_source_initial_state() -> None:
    values = json.loads(COLOSSUS_PATH.read_text(encoding="utf-8"))
    colossus = load_reference_case(COLOSSUS_PATH)
    assert values["colossus_trial"]["schema_version"] == COLOSSUS_TRIAL_SCHEMA
    assert (
        colossus.config.height,
        colossus.config.width,
        colossus.config.channels,
    ) == (
        512,
        512,
        3,
    )
    assert colossus.patch_cell_scale == 2

    source_values = json.loads(COLOSSUS_PATH.read_text(encoding="utf-8"))
    source_values["world"]["height"] //= 2
    source_values["world"]["width"] //= 2
    source_values["world"]["kernel_radius"] //= 2
    source_values["initial_state"]["patch_size"] //= 2
    source_values["initial_state"]["cell_scale"] = 1
    source_values["run"]["expected_sha256"] = {
        str(step): "0" * 64 for step in source_values["run"]["checkpoints"]
    }
    source = parse_reference_case(_canonical(source_values))
    source_state = source.seeded_state()
    scaled_state = colossus.seeded_state()

    np.testing.assert_array_equal(
        scaled_state.fields,
        source_state.fields.repeat(2, axis=1).repeat(2, axis=2),
    )
    assert (
        source_state.state_sha256 == values["provenance"]["source_initial_state_sha256"]
    )
    assert scaled_state.state_sha256 == colossus.expected_sha256[0]


def test_colossus_case_replays_all_golden_checkpoints() -> None:
    case = load_reference_case(COLOSSUS_PATH)
    engine = ReferenceFlowLenia(case.config, case.rule)
    state = case.seeded_state()
    initial_mass = state.fields.astype(np.float64).sum(axis=(1, 2))

    for step in range(case.steps + 1):
        if step in case.checkpoints:
            assert state.state_sha256 == case.expected_sha256[step]
            np.testing.assert_allclose(
                state.fields.astype(np.float64).sum(axis=(1, 2)),
                initial_mass,
                rtol=0.0,
                atol=1e-4,
            )
        if step < case.steps:
            state = engine.step(state)


def test_colossus_builder_rejects_an_undeclared_scale_before_reading_inputs(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="scale_factor"):
        prepare_colossus_case(
            tmp_path / "missing",
            tmp_path / "missing-index.json",
            "a" * 64,
            tmp_path / "output.json",
            scale_factor=1,
        )
