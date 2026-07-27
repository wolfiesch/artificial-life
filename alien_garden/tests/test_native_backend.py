"""The native backend must agree with the NumPy reference, or not be used.

`alien_garden.flow_lenia` stays the source of truth. These tests skip cleanly
when the crate has not been built, so the suite passes either way.
"""

from __future__ import annotations

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule, KernelSpec
from alien_garden.search.fast_engine import FastFlowLenia
from alien_garden.search.native_engine import (
    NATIVE_AVAILABLE,
    NativeFlowLenia,
    best_available,
    divergence_report,
)

pytestmark = pytest.mark.skipif(
    not NATIVE_AVAILABLE, reason="alien_garden_native is not built"
)


def _rule(channels: int) -> FlowLeniaRule:
    kernels = []
    for source in range(channels):
        for target in range(channels):
            kernels.append(
                KernelSpec(
                    source_channel=source,
                    target_channel=target,
                    radius_scale=0.4 + 0.2 * ((source + target) % 3),
                    ring_centers=(0.28, 0.62, 0.88),
                    ring_weights=(0.9, 0.45, 0.7),
                    ring_widths=(0.08, 0.12, 0.07),
                    growth_center=0.22,
                    growth_width=0.075,
                    growth_weight=0.55 / channels,
                )
            )
    return FlowLeniaRule(kernels=tuple(kernels))


def _world(size: int, channels: int, seed: int = 3) -> WorldState:
    generator = np.random.default_rng(seed)
    fields = np.zeros((channels, size, size), dtype=np.float32)
    span = size // 8
    for _ in range(4):
        top = int(generator.integers(0, size - span))
        left = int(generator.integers(0, size - span))
        fields[:, top : top + span, left : left + span] = generator.uniform(
            0.0, 0.4, size=(channels, span, span)
        ).astype(np.float32)
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


@pytest.mark.parametrize("channels", [1, 2, 3])
def test_matches_reference_for_one_step(channels: int) -> None:
    """A single step must land on the same float32 state as the reference."""

    config = FlowLeniaConfig(
        height=96, width=96, channels=channels, kernel_radius=13, seed=1
    )
    rule = _rule(channels)
    world = _world(96, channels)
    reference = FastFlowLenia(config=config, rule=rule).step(world)
    native = NativeFlowLenia(config=config, rule=rule).step(world)
    assert native.state_sha256 == reference.state_sha256


def test_stays_bound_over_a_long_run() -> None:
    """Divergence must not accumulate across many steps.

    Both engines quantize to float32 every step, which absorbs the last-bit
    differences an alternative FFT introduces. Observed divergence is exactly
    zero over this horizon; the assertion allows a small margin rather than
    hard-coding an exactness the backend does not formally guarantee.
    """

    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    report = divergence_report(config, _rule(2), _world(96, 2), steps=256)
    assert report["worst_relative_cell"] < 1.0e-5, report
    assert report["mass_relative_difference"] < 1.0e-9, report


def test_conserves_mass() -> None:
    """Flow-Lenia conserves matter; the scatter must not leak it."""

    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    world = _world(96, 2)
    engine = NativeFlowLenia(config=config, rule=_rule(2))
    before = float(world.fields.sum(dtype=np.float64))
    state = world
    for _ in range(24):
        state = engine.step(state)
    after = float(state.fields.sum(dtype=np.float64))
    assert abs(after - before) / before < 1.0e-6


def test_rejects_a_mismatched_world() -> None:
    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    engine = NativeFlowLenia(config=config, rule=_rule(2))
    with pytest.raises(ValueError):
        engine.step(_world(64, 2))


def test_best_available_prefers_the_native_backend() -> None:
    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    engine = best_available(config, _rule(2))
    assert engine.backend_name == "rust_native"


def test_exposes_the_behavioral_transport_surface() -> None:
    """Localized parameter fields drive the engine through three methods.

    `heredity.advance_behavioral_state` needs `affinity`, `flow`, and
    `transport` separately, because it scales the velocity by a per-cell
    mobility packet between the last two. A backend offering only `step` cannot
    serve that path and silently falls back to NumPy.
    """

    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    engine = NativeFlowLenia(config=config, rule=_rule(2))
    for method in ("affinity", "flow", "transport"):
        assert callable(getattr(engine, method, None)), method


def test_protocol_methods_match_the_reference() -> None:
    """Each stage must agree with NumPy, not just the fused step."""

    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    rule = _rule(2)
    reference = FastFlowLenia(config=config, rule=rule)
    native = NativeFlowLenia(config=config, rule=rule)
    fields = np.ascontiguousarray(_world(96, 2).fields, dtype=np.float64)

    reference_affinity = reference.affinity(fields)
    native_affinity = native.affinity(fields)
    assert np.abs(reference_affinity - native_affinity).max() < 1.0e-12

    reference_flow = reference.flow(fields, reference_affinity)
    native_flow = native.flow(fields, native_affinity)
    assert np.abs(reference_flow - native_flow).max() < 1.0e-12

    reference_moved = reference.transport(fields, reference_flow)
    native_moved = native.transport(fields, reference_flow)
    assert np.abs(reference_moved - native_moved).max() < 1.0e-12
    assert abs(float(native_moved.sum()) - float(fields.sum())) / float(
        fields.sum()
    ) < 1.0e-9


def test_drives_localized_parameter_fields() -> None:
    """The whole point of the protocol surface: heritable traits on the fast path."""

    from alien_garden.heredity import (
        HeritableParameterSpec,
        ParameterBound,
        advance_behavioral_state,
        initialize_parameter_state,
    )

    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    rule = _rule(2)
    world = _world(96, 2)
    spec = HeritableParameterSpec(
        parameters=(ParameterBound(name="mobility", minimum=0.1, maximum=1.5),),
        maximum_mutation_delta=(0.05,),
    )
    packet = initialize_parameter_state(world, (0.5,), spec)

    reference_matter, _ = advance_behavioral_state(
        FastFlowLenia(config=config, rule=rule), world, packet, spec
    )
    native_matter, _ = advance_behavioral_state(
        NativeFlowLenia(config=config, rule=rule), world, packet, spec
    )
    assert native_matter.state_sha256 == reference_matter.state_sha256
