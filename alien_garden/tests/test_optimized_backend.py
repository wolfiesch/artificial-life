from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from alien_garden import load_reference_case
from alien_garden.flow_lenia import (
    FlowLeniaBackend,
    OptimizedNumpyFlowLenia,
    ReferenceFlowLenia,
    seeded_patch_state,
)

PROJECT = Path(__file__).parents[1]
CASE_PATH = PROJECT / "configs/reference_world.json"


def _engines() -> tuple[ReferenceFlowLenia, OptimizedNumpyFlowLenia]:
    case = load_reference_case(CASE_PATH)
    return (
        ReferenceFlowLenia(case.config, case.rule),
        OptimizedNumpyFlowLenia(case.config, case.rule),
    )


def test_backends_share_the_declared_interface() -> None:
    reference, optimized = _engines()

    assert isinstance(reference, FlowLeniaBackend)
    assert isinstance(optimized, FlowLeniaBackend)
    assert reference.backend_name == "numpy_reference"
    assert optimized.backend_name == "numpy_optimized"


def test_optimized_backend_matches_reference_within_float32_precision() -> None:
    case = load_reference_case(CASE_PATH)
    initial = seeded_patch_state(
        case.config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    reference, optimized = _engines()

    reference_states = reference.run(initial, 64)
    optimized_states = optimized.run(initial, 64)

    for expected, actual in zip(reference_states, optimized_states, strict=True):
        np.testing.assert_allclose(actual.fields, expected.fields, rtol=1e-6, atol=1e-7)
        assert actual.state_sha256 == expected.state_sha256
        assert actual.channel_mass == pytest.approx(
            initial.channel_mass, rel=2e-7, abs=2e-5
        )


def test_optimized_backend_is_deterministic() -> None:
    case = load_reference_case(CASE_PATH)
    initial = seeded_patch_state(
        case.config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )

    first = OptimizedNumpyFlowLenia(case.config, case.rule).run(initial, 32)
    second = OptimizedNumpyFlowLenia(case.config, case.rule).run(initial, 32)

    assert [state.state_sha256 for state in first] == [
        state.state_sha256 for state in second
    ]
