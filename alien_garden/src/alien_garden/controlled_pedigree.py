"""Deterministic three-generation pedigree used to develop heredity gates."""

from __future__ import annotations

import hashlib

import numpy as np

from .contracts import WorldState
from .functional_heritage import (
    FunctionalHeritageArtifact,
    FunctionalHeritageSpec,
    build_functional_heritage_artifact,
)
from .heredity import (
    HeritableParameterSpec,
    LocalizedParameterState,
    mutate_component_packet,
)
from .identity import IdentityTrackingSpec
from .lineage import LineageObservationSpec, segment_components

CONTROLLED_PEDIGREE_RUN_ID = hashlib.sha256(
    b"controlled-functional-pedigree-v0.1"
).hexdigest()


def build_controlled_functional_pedigree(
    *,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: IdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
    behavior_case_document: bytes,
) -> FunctionalHeritageArtifact:
    """Build a transparent root-child-grandchild-great-grandchild fixture.

    The matter shapes are intentionally simple rectangles.  This fixture proves
    the evidence machinery, not natural reproduction or evolved behavior.
    """

    if len(parameter_specification.parameters) != 2:
        raise ValueError("controlled pedigree v0.1 requires two parameters")
    states = _matter_states()
    pre = (
        _parameter_state(
            states[0], ((0.5, 0.0),), parameter_specification, lineage_specification
        ),
        _parameter_state(
            states[1],
            ((0.5, 0.0), (0.5, 0.0)),
            parameter_specification,
            lineage_specification,
        ),
        _parameter_state(
            states[2],
            ((0.55, 0.0), (0.45, 0.0), (0.45, 0.0)),
            parameter_specification,
            lineage_specification,
        ),
        _parameter_state(
            states[3],
            ((0.55, 0.0), (0.47, 0.0), (0.43, 0.0), (0.43, 0.0)),
            parameter_specification,
            lineage_specification,
        ),
        _parameter_state(
            states[4],
            ((0.55, 0.0), (0.47, 0.0), (0.44, 0.0), (0.42, 0.0)),
            parameter_specification,
            lineage_specification,
        ),
    )
    post1, records1 = _mutate(
        states[1],
        pre[1],
        ((0, (0.05, 0.0)), (1, (-0.05, 0.0))),
        parameter_specification,
        lineage_specification,
    )
    post2, records2 = _mutate(
        states[2],
        pre[2],
        ((1, (0.02, 0.0)), (2, (-0.02, 0.0))),
        parameter_specification,
        lineage_specification,
    )
    post3, records3 = _mutate(
        states[3],
        pre[3],
        ((2, (0.01, 0.0)), (3, (-0.01, 0.0))),
        parameter_specification,
        lineage_specification,
    )
    return build_functional_heritage_artifact(
        run_id=CONTROLLED_PEDIGREE_RUN_ID,
        functional_specification=functional_specification,
        parameter_specification=parameter_specification,
        identity_specification=identity_specification,
        lineage_specification=lineage_specification,
        behavior_case_document=behavior_case_document,
        matter_states=states,
        pre_mutation_parameters=pre,
        post_mutation_parameters=(pre[0], post1, post2, post3, pre[4]),
        mutation_records=records1 + records2 + records3,
    )


def _mask(*boxes: tuple[slice, slice], corridor: bool = False) -> np.ndarray:
    result = np.zeros((64, 64), dtype=np.bool_)
    for y, x in boxes:
        result[y, x] = True
    if corridor:
        for index in range(13, 31):
            result[index, index] = True
    return result


def _matter(step: int, masks: tuple[np.ndarray, ...]) -> WorldState:
    occupied = np.logical_or.reduce(masks)
    fields = np.zeros((2, 64, 64), dtype=np.float32)
    fields[0, occupied] = 0.75
    fields[1, occupied] = 0.25
    return WorldState(step=step, fields=fields)


def _matter_states() -> tuple[WorldState, ...]:
    b = _mask((slice(5, 13), slice(5, 13)))
    c = _mask((slice(30, 46), slice(30, 46)))
    parent = _mask(
        (slice(5, 13), slice(5, 13)),
        (slice(30, 46), slice(30, 46)),
        corridor=True,
    )
    d = _mask((slice(30, 36), slice(30, 36)))
    e = _mask((slice(40, 46), slice(40, 46)))
    f = _mask((slice(40, 42), slice(40, 42)))
    g = _mask((slice(44, 46), slice(44, 46)))
    return (
        _matter(0, (parent,)),
        _matter(1, (b, c)),
        _matter(2, (b, d, e)),
        _matter(3, (b, d, f, g)),
        _matter(4, (b, d, f, g)),
    )


def _ordered_components(
    matter: WorldState, lineage_specification: LineageObservationSpec
):
    return sorted(
        segment_components(matter, CONTROLLED_PEDIGREE_RUN_ID, lineage_specification),
        key=lambda item: (item.observation.center_y, item.observation.center_x),
    )


def _parameter_state(
    matter: WorldState,
    packets: tuple[tuple[float, float], ...],
    parameter_specification: HeritableParameterSpec,
    lineage_specification: LineageObservationSpec,
) -> LocalizedParameterState:
    components = _ordered_components(matter, lineage_specification)
    if len(components) != len(packets):
        raise ValueError("controlled pedigree packet count does not match components")
    numerators = np.zeros(
        (len(parameter_specification.parameters), *matter.fields.shape),
        dtype=np.float32,
    )
    for component, packet in zip(components, packets, strict=True):
        for parameter_index, value in enumerate(packet):
            numerators[parameter_index][:, component.mask] = matter.fields[
                :, component.mask
            ] * np.float32(value)
    return LocalizedParameterState(
        step=matter.step,
        matter_sha256=matter.state_sha256,
        numerators=numerators,
        specification_sha256=parameter_specification.sha256,
    )


def _mutate(
    matter: WorldState,
    parameters: LocalizedParameterState,
    requests: tuple[tuple[int, tuple[float, float]], ...],
    parameter_specification: HeritableParameterSpec,
    lineage_specification: LineageObservationSpec,
):
    components = _ordered_components(matter, lineage_specification)
    records = []
    result = parameters
    for component_index, delta in requests:
        component = components[component_index]
        result, record = mutate_component_packet(
            result,
            matter,
            component.mask,
            component.observation.component_id,
            delta,
            parameter_specification,
        )
        records.append(record)
    return result, tuple(records)
