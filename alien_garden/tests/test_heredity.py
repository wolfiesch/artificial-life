from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia.transport import reintegrate
from alien_garden.heredity import (
    HeritableParameterSpec,
    ParameterBound,
    advance_behavioral_state,
    advance_parameter_state,
    apply_mobility_parameter,
    component_packet,
    initialize_parameter_state,
    load_heritable_parameter_spec,
    mutate_component_packet,
)
from alien_garden.flow_lenia import ReferenceFlowLenia, seeded_patch_state
from alien_garden.reference_case import load_reference_case


PROJECT = Path(__file__).parents[1]


def _spec() -> HeritableParameterSpec:
    return HeritableParameterSpec(
        parameters=(
            ParameterBound("mobility", 0.0, 1.0),
            ParameterBound("resource_affinity", -1.0, 1.0),
        ),
        maximum_mutation_delta=(0.1, 0.25),
    )


def _matter(step: int = 0) -> WorldState:
    fields = np.zeros((2, 32, 32), dtype=np.float32)
    fields[0, 8:16, 27:31] = 0.75
    fields[1, 8:16, 27:31] = 0.25
    return WorldState(step=step, fields=fields)


def test_packet_is_directly_bound_to_matter_and_not_appearance() -> None:
    matter = _matter()
    state = initialize_parameter_state(matter, (0.7, -0.2), _spec())

    values = state.values(matter, _spec())
    assert np.all(values[0][matter.fields > 0] == pytest.approx(0.7))
    assert np.all(values[1][matter.fields > 0] == pytest.approx(-0.2))
    with pytest.raises(ValueError, match="do not bind"):
        state.values(WorldState(step=1, fields=matter.fields), _spec())


def test_parameter_packet_uses_the_exact_periodic_matter_transport() -> None:
    specification = _spec()
    previous_matter = _matter()
    previous = initialize_parameter_state(previous_matter, (0.75, 0.25), specification)
    velocity = np.zeros((2, 2, 32, 32), dtype=np.float64)
    velocity[:, 1] = 10.0

    def transport(fields: np.ndarray, flow: np.ndarray) -> np.ndarray:
        return reintegrate(fields, flow, time_step=0.5, temperature=0.5)

    transported = WorldState(step=1, fields=transport(previous_matter.fields, velocity))
    zeros = np.zeros_like(transported.fields)
    result = advance_parameter_state(
        previous,
        previous_matter,
        transported,
        transported,
        velocity,
        transport,
        zeros,
        zeros,
        specification,
    )

    occupied = transported.fields > 1e-8
    values = result.values(transported, specification)
    assert np.all(values[0][occupied] == pytest.approx(0.75, abs=1e-6))
    assert np.all(values[1][occupied] == pytest.approx(0.25, abs=1e-6))
    assert transported.fields[:, :, :4].sum() > 0  # crossed the periodic edge


def test_growth_copies_local_packet_and_cost_does_not_change_it() -> None:
    specification = _spec()
    previous_matter = _matter()
    previous = initialize_parameter_state(previous_matter, (0.4, -0.5), specification)
    transported = WorldState(step=1, fields=previous_matter.fields)
    cost = transported.fields * np.float32(0.1)
    growth = transported.fields * np.float32(0.25)
    next_matter = WorldState(step=1, fields=transported.fields - cost + growth)

    def identity_transport(fields: np.ndarray, velocity: np.ndarray) -> np.ndarray:
        return np.asarray(fields, dtype=np.float64).copy()

    result = advance_parameter_state(
        previous,
        previous_matter,
        transported,
        next_matter,
        np.zeros((2, 2, 32, 32)),
        identity_transport,
        growth,
        cost,
        specification,
    )
    packet = component_packet(
        result,
        next_matter,
        next_matter.fields.sum(axis=0) > 0,
        specification,
    )
    assert packet == pytest.approx((0.4, -0.5), abs=1e-6)


def test_mobility_parameter_changes_local_behavior_without_changing_empty_space() -> (
    None
):
    matter = _matter()
    parameters = initialize_parameter_state(matter, (1.0, 0.0), _spec())
    velocity = np.ones((2, 2, 32, 32), dtype=np.float64)
    result = apply_mobility_parameter(velocity, matter, parameters, _spec())

    occupied = np.broadcast_to(matter.fields[:, None, :, :] > 0, result.shape)
    assert np.all(result[occupied] == 1.5)
    empty = np.broadcast_to((matter.fields == 0)[:, None, :, :], result.shape)
    assert np.all(result[empty] == 1.0)


def test_localized_mobility_packet_changes_the_actual_next_world_state() -> None:
    case = load_reference_case(PROJECT / "configs/reference_world.json")
    engine = ReferenceFlowLenia(case.config, case.rule)
    matter = seeded_patch_state(
        case.config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    specification = _spec()
    slow = initialize_parameter_state(matter, (0.0, 0.0), specification)
    fast = initialize_parameter_state(matter, (1.0, 0.0), specification)

    slow_matter, slow_parameters = advance_behavioral_state(
        engine, matter, slow, specification
    )
    fast_matter, fast_parameters = advance_behavioral_state(
        engine, matter, fast, specification
    )

    assert slow_matter.state_sha256 != fast_matter.state_sha256
    assert slow_parameters.matter_sha256 == slow_matter.state_sha256
    assert fast_parameters.matter_sha256 == fast_matter.state_sha256
    assert component_packet(
        slow_parameters,
        slow_matter,
        slow_matter.fields.sum(axis=0) > 0,
        specification,
    )[0] == pytest.approx(0.0, abs=1e-7)
    assert component_packet(
        fast_parameters,
        fast_matter,
        fast_matter.fields.sum(axis=0) > 0,
        specification,
    )[0] == pytest.approx(1.0, abs=1e-6)


def test_negative_parameter_value_survives_real_engine_transport() -> None:
    case = load_reference_case(PROJECT / "configs/reference_world.json")
    engine = ReferenceFlowLenia(case.config, case.rule)
    matter = seeded_patch_state(
        case.config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    specification = _spec()
    parameters = initialize_parameter_state(matter, (0.5, -0.2), specification)

    next_matter, next_parameters = advance_behavioral_state(
        engine, matter, parameters, specification
    )

    packet = component_packet(
        next_parameters,
        next_matter,
        next_matter.fields.sum(axis=0) > 0,
        specification,
    )
    assert packet == pytest.approx((0.5, -0.2), abs=1e-6)


def test_mutation_is_bounded_local_and_hash_bound() -> None:
    specification = _spec()
    matter = _matter()
    parameters = initialize_parameter_state(matter, (0.95, 0.0), specification)
    child_mask = np.zeros((32, 32), dtype=np.bool_)
    child_mask[8:12, 27:31] = True

    mutated, record = mutate_component_packet(
        parameters,
        matter,
        child_mask,
        "a" * 64,
        (0.1, -0.2),
        specification,
    )

    assert component_packet(
        mutated, matter, child_mask, specification
    ) == pytest.approx((1.0, -0.2), abs=1e-6)
    other_mask = (matter.fields.sum(axis=0) > 0) & ~child_mask
    assert component_packet(
        mutated, matter, other_mask, specification
    ) == pytest.approx((0.95, 0.0), abs=1e-6)
    assert record.requested_delta == (0.1, -0.2)
    assert record.realized_delta == pytest.approx((0.05, -0.2), abs=1e-6)
    assert record.before_state_sha256 != record.after_state_sha256
    with pytest.raises(ValueError, match="exceeds"):
        mutate_component_packet(
            parameters,
            matter,
            child_mask,
            "a" * 64,
            (0.2, 0.0),
            specification,
        )


def test_lookalike_components_can_carry_different_information() -> None:
    specification = _spec()
    matter = _matter()
    first = initialize_parameter_state(matter, (0.2, -0.5), specification)
    second = initialize_parameter_state(matter, (0.8, 0.5), specification)
    mask = matter.fields.sum(axis=0) > 0

    assert np.array_equal(matter.fields, matter.fields.copy())
    assert component_packet(first, matter, mask, specification) == pytest.approx(
        (0.2, -0.5), abs=1e-6
    )
    assert component_packet(second, matter, mask, specification) == pytest.approx(
        (0.8, 0.5), abs=1e-6
    )


def test_versioned_parameter_declaration_loads_canonically() -> None:
    loaded = load_heritable_parameter_spec(
        PROJECT / "configs/heritable_parameters_v0.1.json"
    )

    assert loaded.names == ("mobility", "resource_affinity")
    assert loaded.maximum_mutation_delta == (0.1, 0.25)
    assert (
        loaded.document
        == load_heritable_parameter_spec(
            PROJECT / "configs/heritable_parameters_v0.1.json"
        ).document
    )
