from __future__ import annotations

import numpy as np
import pytest

from alien_garden import (
    FlowLeniaConfig,
    FlowLeniaRule,
    KernelSpec,
    ReferenceFlowLenia,
    seeded_patch_state,
)


def _engine() -> ReferenceFlowLenia:
    config = FlowLeniaConfig(
        height=64,
        width=64,
        channels=2,
        time_step=0.2,
        kernel_radius=10,
        seed=17,
    )
    kernels = (
        KernelSpec(0, 0, 0.9, (0.25, 0.6), (1.0, 0.5), (0.12, 0.1), 0.22, 0.06),
        KernelSpec(0, 1, 0.7, (0.35, 0.7), (1.0, 0.6), (0.13, 0.1), 0.18, 0.06),
        KernelSpec(1, 0, 1.0, (0.3, 0.65), (1.0, 0.8), (0.15, 0.12), 0.25, 0.07),
        KernelSpec(1, 1, 0.8, (0.2, 0.5), (0.4, 1.0), (0.1, 0.12), 0.2, 0.05),
    )
    return ReferenceFlowLenia(config, FlowLeniaRule(kernels))


def test_reference_engine_is_deterministic_and_conserves_channel_mass() -> None:
    engine = _engine()
    initial = seeded_patch_state(engine.config, patch_size=20, amplitude=0.4)

    first = engine.run(initial, 32)
    second = engine.run(initial, 32)

    assert first[-1].state_sha256 == second[-1].state_sha256
    assert first[-1].channel_mass == pytest.approx(
        initial.channel_mass, rel=2e-7, abs=2e-5
    )
    assert all(state.step == index for index, state in enumerate(first))


def test_reference_engine_uses_affinity_without_mutating_input() -> None:
    engine = _engine()
    initial = seeded_patch_state(engine.config, patch_size=12, amplitude=0.3)
    original_hash = initial.state_sha256

    affinity = engine.affinity(initial.fields)
    flow = engine.flow(initial.fields, affinity)

    assert affinity.shape == initial.fields.shape
    assert flow.shape == (2, 2, 64, 64)
    assert np.isfinite(affinity).all()
    assert np.isfinite(flow).all()
    assert initial.state_sha256 == original_hash
