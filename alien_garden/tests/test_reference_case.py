from __future__ import annotations

from pathlib import Path

import pytest

from alien_garden import ReferenceFlowLenia, load_reference_case, seeded_patch_state


CASE_PATH = Path(__file__).parents[1] / "configs" / "reference_world.json"


def test_declared_reference_case_matches_its_first_dynamic_checkpoint() -> None:
    case = load_reference_case(CASE_PATH)
    engine = ReferenceFlowLenia(case.config, case.rule)
    state = seeded_patch_state(
        case.config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    initial_mass = state.channel_mass

    assert state.state_sha256 == case.expected_sha256[0]
    for _ in range(64):
        state = engine.step(state)

    assert state.state_sha256 == case.expected_sha256[64]
    assert state.channel_mass == pytest.approx(initial_mass, rel=2e-7, abs=4e-5)
