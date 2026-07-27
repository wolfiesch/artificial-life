"""Heritable traits must survive a long run and reach the viewer intact.

Three failures made the trait system look like it worked when it did not, and
each is covered here: the packet raising and taking the whole world with it, the
mutation path silently ceasing, and the display normalising against the live
population so a colour stopped meaning a fixed value.
"""

from __future__ import annotations

import struct

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule, KernelSpec
from alien_garden.lineage import LineageObservationSpec, segment_components
from alien_garden.search.fast_engine import FastFlowLenia
from alien_garden.tank.traits import DEFAULT_SPEC, TraitField
from alien_garden.tank.world import LivingTank, TankConfig


def _rule() -> FlowLeniaRule:
    kernels = tuple(
        KernelSpec(
            source_channel=source,
            target_channel=target,
            radius_scale=0.4 + 0.2 * ((source + target) % 3),
            ring_centers=(0.28, 0.62, 0.88),
            ring_weights=(0.9, 0.45, 0.7),
            ring_widths=(0.08, 0.12, 0.07),
            growth_center=0.22,
            growth_width=0.075,
            growth_weight=0.28,
        )
        for source in range(2)
        for target in range(2)
    )
    return FlowLeniaRule(kernels=kernels)


def _world(size: int = 96) -> WorldState:
    generator = np.random.default_rng(5)
    fields = np.zeros((2, size, size), dtype=np.float32)
    span = size // 4
    top = size // 2 - span // 2
    fields[:, top : top + span, top : top + span] = generator.uniform(
        0.0, 0.4, size=(2, span, span)
    ).astype(np.float32)
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def test_survives_a_long_run_without_raising() -> None:
    """The packet must not blow up and take the world with it.

    Stored as `value * matter` and recovered by dividing, a cell holding a
    vanishing amount of matter recovers an enormous value from ordinary
    transport rounding. That raised within a few thousand steps and the tank
    answered by resetting, erasing every inherited value.
    """

    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    engine = FastFlowLenia(config=config, rule=_rule())
    field = TraitField(_world(), seed=3)
    state = _world()
    for _ in range(400):
        state = field.advance(engine, state)
    summary = field.summary(state)
    bound = DEFAULT_SPEC.parameters[0]
    assert bound.minimum <= summary.minimum <= summary.maximum <= bound.maximum


def test_values_stay_inside_declared_bounds() -> None:
    """Recovery clips rather than raising, so the bounds are always honoured."""

    config = FlowLeniaConfig(height=96, width=96, channels=2, kernel_radius=13, seed=1)
    engine = FastFlowLenia(config=config, rule=_rule())
    field = TraitField(_world(), seed=3)
    state = _world()
    bound = DEFAULT_SPEC.parameters[0]
    for _ in range(120):
        state = field.advance(engine, state)
        plane = field.trait_plane(state)
        assert plane.min() >= bound.minimum - 1e-6
        assert plane.max() <= bound.maximum + 1e-6


def test_division_introduces_variation() -> None:
    """Mutation must actually apply; a silently skipped path looks identical."""

    state = _world()
    field = TraitField(state, seed=11)
    assert field.summary(state).variance == pytest.approx(0.0)

    components = segment_components(
        state, "0" * 64, LineageObservationSpec(threshold_fraction=0.10)
    )
    assert components, "fixture must produce at least one component to mutate"
    applied = field.mutate_children(state, components)
    assert applied >= 1
    assert field.summary(state).variance > 0.0


def test_mutation_is_bounded() -> None:
    """A single division may not move the trait further than declared."""

    state = _world()
    field = TraitField(state, initial=0.70, seed=4)
    components = segment_components(
        state, "0" * 64, LineageObservationSpec(threshold_fraction=0.10)
    )
    field.mutate_children(state, components)
    summary = field.summary(state)
    limit = DEFAULT_SPEC.maximum_mutation_delta[0]
    assert abs(summary.maximum - 0.70) <= limit + 1e-6
    assert abs(summary.minimum - 0.70) <= limit + 1e-6


def test_frame_carries_the_trait_plane_against_fixed_bounds() -> None:
    """The viewer needs a stable mapping, not one that rescales as life evolves.

    Normalising against the live population range would make a colour mean
    something different every frame, which reads as change where there is none.
    """

    tank = LivingTank(
        TankConfig(
            height=64,
            width=64,
            channels=2,
            kernel_radius=13,
            case_name="reference_world.json",
            season_depth=0.0,
            patch_count=1,
            patch_size=24,
            heritable_traits=True,
        )
    )
    payload = tank.frame()
    assert payload is not None
    header = struct.Struct("<4sHHHHIIfHHff")
    magic, version, channels, height, width, _, _, _, planes, _, low, high = (
        header.unpack_from(payload, 0)
    )
    assert magic == b"AGTF"
    assert version == 1
    assert planes == 1
    assert len(payload) == header.size + (channels + planes) * height * width
    bound = DEFAULT_SPEC.parameters[0]
    assert low == pytest.approx(bound.minimum)
    assert high == pytest.approx(bound.maximum)


def test_traits_can_be_disabled() -> None:
    """A tank without traits still publishes a valid frame."""

    tank = LivingTank(
        TankConfig(
            height=64,
            width=64,
            channels=2,
            kernel_radius=13,
            case_name="reference_world.json",
            season_depth=0.0,
            patch_count=1,
            patch_size=24,
            heritable_traits=False,
        )
    )
    payload = tank.frame()
    assert payload is not None
    planes = struct.unpack_from("<H", payload, 24)[0]
    assert planes == 0
    assert tank.snapshot()["trait"] is None
