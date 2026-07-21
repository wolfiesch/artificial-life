from __future__ import annotations

import hashlib
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.controlled_pedigree import build_controlled_functional_pedigree
from alien_garden.functional_heritage import (
    FunctionalHeritageSpec,
    build_functional_heritage_artifact,
    load_functional_heritage_spec,
    read_functional_heritage_artifact,
    write_functional_heritage_artifact,
)
from alien_garden.heredity import (
    HeritableParameterSpec,
    LocalizedParameterState,
    ParameterBound,
    mutate_component_packet,
)
from alien_garden.identity import IdentityTrackingSpec
from alien_garden.lineage import LineageObservationSpec, segment_components
from alien_garden.trajectory import artifact_sha256


PROJECT = Path(__file__).parents[1]
BEHAVIOR_CASE = (PROJECT / "configs/reference_world.json").read_bytes()
RUN_ID = hashlib.sha256(b"controlled-functional-pedigree-v0.1").hexdigest()
PARAMETER_SPEC = HeritableParameterSpec(
    parameters=(
        ParameterBound("mobility", 0.0, 1.0),
        ParameterBound("resource_affinity", -1.0, 1.0),
    ),
    maximum_mutation_delta=(0.1, 0.25),
)
IDENTITY_SPEC = IdentityTrackingSpec(
    maximum_shift_cells=0,
    minimum_shifted_overlap=0.5,
    minimum_composition_similarity=0.99,
)
LINEAGE_SPEC = LineageObservationSpec(
    threshold_fraction=0.5,
    minimum_component_cells=4,
    minimum_component_mass_fraction=0.002,
)
FUNCTIONAL_SPEC = FunctionalHeritageSpec(
    copy_tolerance=2e-6,
    minimum_generation_depth=3,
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


def _states() -> tuple[WorldState, ...]:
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


def _parameter_state(
    matter: WorldState, packets: tuple[tuple[float, float], ...]
) -> LocalizedParameterState:
    components = sorted(
        segment_components(matter, RUN_ID, LINEAGE_SPEC),
        key=lambda item: (item.observation.center_y, item.observation.center_x),
    )
    assert len(components) == len(packets)
    numerators = np.zeros((2, *matter.fields.shape), dtype=np.float32)
    for component, packet in zip(components, packets, strict=True):
        for parameter_index, value in enumerate(packet):
            numerators[parameter_index][:, component.mask] = matter.fields[
                :, component.mask
            ] * np.float32(value)
    return LocalizedParameterState(
        step=matter.step,
        matter_sha256=matter.state_sha256,
        numerators=numerators,
        specification_sha256=PARAMETER_SPEC.sha256,
    )


def _mutate(
    matter: WorldState,
    parameters: LocalizedParameterState,
    requests: tuple[tuple[int, tuple[float, float]], ...],
):
    components = sorted(
        segment_components(matter, RUN_ID, LINEAGE_SPEC),
        key=lambda item: (item.observation.center_y, item.observation.center_x),
    )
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
            PARAMETER_SPEC,
        )
        records.append(record)
    return result, tuple(records)


def _pedigree_artifact():
    return build_controlled_functional_pedigree(
        functional_specification=FUNCTIONAL_SPEC,
        parameter_specification=PARAMETER_SPEC,
        identity_specification=IDENTITY_SPEC,
        lineage_specification=LINEAGE_SPEC,
        behavior_case_document=BEHAVIOR_CASE,
    )


def test_three_generation_functional_pedigree_passes_every_gate() -> None:
    artifact = _pedigree_artifact()

    assert artifact.passed is True
    assert artifact.evidence["summary"] == {
        "checkpoint_count": 5,
        "split_event_count": 3,
        "mutation_record_count": 6,
        "maximum_generation_depth": 3,
        "passed_gate_count": 9,
        "failed_gate_count": 0,
        "controlled_functional_inheritance_supported": True,
        "natural_reproduction_or_heredity_supported": False,
    }
    behavior = artifact.evidence["behavior_probe"]
    assert (
        behavior["control_next_matter_sha256"]
        != behavior["treatment_next_matter_sha256"]
    )
    assert behavior["l1_difference"] >= FUNCTIONAL_SPEC.minimum_behavior_l1_difference
    assert all(
        event["all_children_persist"]
        for event in artifact.evidence["inheritance_events"]
    )
    assert (
        max(
            event["maximum_copy_error"]
            for event in artifact.evidence["inheritance_events"]
        )
        <= FUNCTIONAL_SPEC.copy_tolerance
    )


def test_functional_specification_loads_canonically() -> None:
    loaded = load_functional_heritage_spec(
        PROJECT / "configs/functional_heritage_v0.1.json"
    )

    assert loaded == FUNCTIONAL_SPEC
    assert loaded.document == FUNCTIONAL_SPEC.document


def test_functional_artifact_is_exact_replayable_and_no_clobber(tmp_path: Path) -> None:
    artifact = _pedigree_artifact()
    first = write_functional_heritage_artifact(
        tmp_path / "first.agfunctional", artifact
    )
    second = write_functional_heritage_artifact(
        tmp_path / "second.agfunctional", artifact
    )
    loaded = read_functional_heritage_artifact(first)

    assert loaded.evidence == artifact.evidence
    assert loaded.passed is True
    assert artifact_sha256(first) == artifact_sha256(second)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_functional_heritage_artifact(first, artifact)


def test_functional_artifact_rejects_changed_array_bytes(tmp_path: Path) -> None:
    source = write_functional_heritage_artifact(
        tmp_path / "source.agfunctional", _pedigree_artifact()
    )
    tampered = tmp_path / "tampered.agfunctional"
    with (
        zipfile.ZipFile(source, "r") as original,
        zipfile.ZipFile(tampered, "w") as changed,
    ):
        for name in original.namelist():
            payload = original.read(name)
            if name == "matter.npy":
                payload = payload[:-1] + bytes([payload[-1] ^ 1])
            changed.writestr(name, payload)

    with pytest.raises(ValueError, match="matter.npy hash does not match"):
        read_functional_heritage_artifact(tampered)


def test_resemblance_with_wrong_packet_preserves_a_failed_copy_gate() -> None:
    artifact = _pedigree_artifact()
    pre = list(artifact.pre_mutation_parameters)
    wrong = pre[2].numerators.copy()
    components = sorted(
        segment_components(artifact.matter_states[2], RUN_ID, LINEAGE_SPEC),
        key=lambda item: (item.observation.center_y, item.observation.center_x),
    )
    wrong[0][:, components[1].mask] = (
        artifact.matter_states[2].fields[:, components[1].mask] * 0.8
    )
    pre[2] = LocalizedParameterState(
        step=2,
        matter_sha256=artifact.matter_states[2].state_sha256,
        numerators=wrong,
        specification_sha256=PARAMETER_SPEC.sha256,
    )

    failed = build_functional_heritage_artifact(
        run_id=RUN_ID,
        functional_specification=FUNCTIONAL_SPEC,
        parameter_specification=PARAMETER_SPEC,
        identity_specification=IDENTITY_SPEC,
        lineage_specification=LINEAGE_SPEC,
        behavior_case_document=BEHAVIOR_CASE,
        matter_states=artifact.matter_states,
        pre_mutation_parameters=tuple(pre),
        post_mutation_parameters=artifact.post_mutation_parameters,
        mutation_records=artifact.mutation_records,
    )

    assert failed.passed is False
    copy_gate = next(
        gate
        for gate in failed.evidence["gates"]
        if gate["gate_id"] == "all_child_packets_copy_parent_before_mutation"
    )
    assert copy_gate["passed"] is False


def test_out_of_policy_mutation_is_preserved_as_a_failed_gate() -> None:
    artifact = _pedigree_artifact()
    forged = replace(artifact.mutation_records[0], requested_delta=(0.2, 0.0))

    failed = build_functional_heritage_artifact(
        run_id=RUN_ID,
        functional_specification=FUNCTIONAL_SPEC,
        parameter_specification=PARAMETER_SPEC,
        identity_specification=IDENTITY_SPEC,
        lineage_specification=LINEAGE_SPEC,
        behavior_case_document=BEHAVIOR_CASE,
        matter_states=artifact.matter_states,
        pre_mutation_parameters=artifact.pre_mutation_parameters,
        post_mutation_parameters=artifact.post_mutation_parameters,
        mutation_records=(forged, *artifact.mutation_records[1:]),
    )

    assert failed.passed is False
    bound_gate = next(
        gate
        for gate in failed.evidence["gates"]
        if gate["gate_id"] == "all_mutations_are_bounded_and_mask_bound"
    )
    assert bound_gate["passed"] is False


def test_shallow_pedigree_fails_depth_and_child_persistence_gates() -> None:
    artifact = _pedigree_artifact()

    failed = build_functional_heritage_artifact(
        run_id=RUN_ID,
        functional_specification=FUNCTIONAL_SPEC,
        parameter_specification=PARAMETER_SPEC,
        identity_specification=IDENTITY_SPEC,
        lineage_specification=LINEAGE_SPEC,
        behavior_case_document=BEHAVIOR_CASE,
        matter_states=artifact.matter_states[:3],
        pre_mutation_parameters=artifact.pre_mutation_parameters[:3],
        post_mutation_parameters=artifact.post_mutation_parameters[:3],
        mutation_records=tuple(
            record for record in artifact.mutation_records if record.step <= 2
        ),
    )

    failed_gates = {
        gate["gate_id"] for gate in failed.evidence["gates"] if not gate["passed"]
    }
    assert "minimum_multigeneration_depth_reached" in failed_gates
    assert "every_split_child_persists_independently" in failed_gates


def test_merge_after_split_is_preserved_as_a_failed_identity_gate() -> None:
    artifact = _pedigree_artifact()
    prior_matter = artifact.matter_states[-1]
    merged_fields = prior_matter.fields.copy()
    merged_fields[:, 42, 42] = (0.75, 0.25)
    merged_fields[:, 43, 43] = (0.75, 0.25)
    merged_matter = WorldState(step=prior_matter.step, fields=merged_fields)
    merged_numerators = artifact.pre_mutation_parameters[-1].numerators.copy()
    merged_numerators[0, :, 42, 42] = merged_fields[:, 42, 42] * 0.43
    merged_numerators[0, :, 43, 43] = merged_fields[:, 43, 43] * 0.43
    merged_parameters = LocalizedParameterState(
        step=merged_matter.step,
        matter_sha256=merged_matter.state_sha256,
        numerators=merged_numerators,
        specification_sha256=PARAMETER_SPEC.sha256,
    )

    failed = build_functional_heritage_artifact(
        run_id=RUN_ID,
        functional_specification=FUNCTIONAL_SPEC,
        parameter_specification=PARAMETER_SPEC,
        identity_specification=IDENTITY_SPEC,
        lineage_specification=LINEAGE_SPEC,
        behavior_case_document=BEHAVIOR_CASE,
        matter_states=(*artifact.matter_states[:-1], merged_matter),
        pre_mutation_parameters=(
            *artifact.pre_mutation_parameters[:-1],
            merged_parameters,
        ),
        post_mutation_parameters=(
            *artifact.post_mutation_parameters[:-1],
            merged_parameters,
        ),
        mutation_records=artifact.mutation_records,
    )

    merge_gate = next(
        gate
        for gate in failed.evidence["gates"]
        if gate["gate_id"] == "identity_graph_has_no_merge_or_complex_edges"
    )
    assert failed.passed is False
    assert merge_gate["passed"] is False


def test_packet_that_does_not_change_motion_fails_the_causal_gate() -> None:
    ineffective = replace(
        FUNCTIONAL_SPEC,
        behavior_control_packet=(0.5, 0.0),
        behavior_treatment_packet=(0.500000001, 0.0),
    )

    failed = build_controlled_functional_pedigree(
        functional_specification=ineffective,
        parameter_specification=PARAMETER_SPEC,
        identity_specification=IDENTITY_SPEC,
        lineage_specification=LINEAGE_SPEC,
        behavior_case_document=BEHAVIOR_CASE,
    )

    behavior_gate = next(
        gate
        for gate in failed.evidence["gates"]
        if gate["gate_id"] == "declared_packet_changes_actual_flow_lenia_state"
    )
    assert failed.passed is False
    assert behavior_gate["passed"] is False


def test_same_packet_without_parent_edge_fails_the_split_gate() -> None:
    parent = _matter(0, (_mask((slice(5, 13), slice(5, 13))),))
    lookalike = _matter(1, (_mask((slice(40, 48), slice(40, 48))),))
    parent_parameters = _parameter_state(parent, ((0.5, 0.0),))
    lookalike_parameters = _parameter_state(lookalike, ((0.5, 0.0),))

    failed = build_functional_heritage_artifact(
        run_id=RUN_ID,
        functional_specification=FUNCTIONAL_SPEC,
        parameter_specification=PARAMETER_SPEC,
        identity_specification=IDENTITY_SPEC,
        lineage_specification=LINEAGE_SPEC,
        behavior_case_document=BEHAVIOR_CASE,
        matter_states=(parent, lookalike),
        pre_mutation_parameters=(parent_parameters, lookalike_parameters),
        post_mutation_parameters=(parent_parameters, lookalike_parameters),
        mutation_records=(),
    )

    split_gate = next(
        gate
        for gate in failed.evidence["gates"]
        if gate["gate_id"] == "at_least_one_qualified_split"
    )
    assert failed.passed is False
    assert split_gate["passed"] is False
