from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.experiment_runner import execute_experiment
from alien_garden.experiments import ExperimentSpec
from alien_garden.heritage import (
    TraitFieldState,
    TraitPacketSpec,
    _copy_split_packet,
    _track_identities,
    assess_marker_copy,
    generate_heritage_artifact,
    read_heritage_artifact,
    write_heritage_artifact,
)
from alien_garden.identity import IdentityTrackingSpec
from alien_garden.lineage import (
    LineageObservationSpec,
    observe_lineage_states,
    segment_components,
)
from alien_garden.provenance import RunProvenance
from alien_garden.run_artifact import write_run_artifact
from alien_garden.trajectory import artifact_sha256


PROJECT = Path(__file__).parents[1]
CASE_PATH = PROJECT / "configs/reference_world.json"


def _split_fields(*, children: bool) -> np.ndarray:
    fields = np.zeros((2, 32, 32), dtype=np.float32)
    if children:
        fields[0, 9:14, 5:13] = 0.75
        fields[1, 9:14, 5:13] = 0.25
        fields[0, 18:23, 19:27] = 0.75
        fields[1, 18:23, 19:27] = 0.25
    else:
        fields[0, 10:22, 10:22] = 0.75
        fields[1, 10:22, 10:22] = 0.25
    return fields


def _regions(states: tuple[WorldState, ...], specification: LineageObservationSpec):
    return {
        state.step: {
            item.observation.component_id: item
            for item in segment_components(state, "a" * 64, specification)
        }
        for state in states
    }


def test_controlled_split_copies_packet_with_bounded_variation() -> None:
    parent = WorldState(step=0, fields=_split_fields(children=False))
    children = WorldState(step=16, fields=_split_fields(children=True))
    states = (parent, children)
    lineage_spec = LineageObservationSpec()
    trait_spec = TraitPacketSpec(mutation_seed=19)
    lineage = observe_lineage_states(
        states,
        run_id="a" * 64,
        source_artifact_sha256="b" * 64,
        specification=lineage_spec,
    )
    regions = _regions(states, lineage_spec)
    parent_trait = TraitFieldState(0, parent.state_sha256, parent.fields * 0.5)
    child_trait = TraitFieldState(16, children.state_sha256, children.fields * 0.5)

    mutated, event = _copy_split_packet(
        lineage.split_candidates[0],
        children,
        child_trait,
        parent_trait,
        parent,
        regions[0],
        regions[16],
        trait_spec,
    )

    assert event.marker_copy_observed is True
    assert event.bounded_variation_observed is True
    assert event.child_values_before == pytest.approx((0.5, 0.5))
    assert event.child_values_after != pytest.approx((0.5, 0.5))
    assert all(
        abs(value) <= trait_spec.mutation_scale for value in event.mutation_deltas
    )
    assert mutated.matter_state_sha256 == children.state_sha256
    assert event.to_dict()["supports_functional_heredity"] is False

    identities = _track_identities(
        states,
        regions,
        IdentityTrackingSpec(maximum_shift_cells=16),
    )
    origin = next(item for item in identities if item.transition == "origin")
    split_children = [item for item in identities if item.transition == "split_child"]
    assert len(split_children) == 2
    assert all(
        item.previous_lineage_ids == (origin.lineage_id,) for item in split_children
    )


def test_visual_resemblance_without_an_explicit_packet_is_a_negative_control() -> None:
    assert assess_marker_copy(
        0.5,
        (0.5, 0.5),
        packets_present=(True, True),
        tolerance=1e-6,
    )
    assert not assess_marker_copy(
        0.5,
        (0.5, 0.5),
        packets_present=(True, False),
        tolerance=1e-6,
    )


def test_periodic_motion_keeps_identity_but_merge_is_unresolved() -> None:
    first_fields = np.zeros((2, 32, 32), dtype=np.float32)
    second_fields = np.zeros_like(first_fields)
    first_fields[:, 12:20, 29:32] = 0.5
    first_fields[:, 12:20, 0:3] = 0.5
    second_fields[:, 12:20, 31:32] = 0.5
    second_fields[:, 12:20, 0:5] = 0.5
    states = (
        WorldState(step=0, fields=first_fields),
        WorldState(step=8, fields=second_fields),
    )
    lineage_spec = LineageObservationSpec()
    regions = _regions(states, lineage_spec)
    records = _track_identities(
        states, regions, IdentityTrackingSpec(maximum_shift_cells=5)
    )

    assert [item.transition for item in records] == ["origin", "continued"]
    assert records[0].lineage_id == records[1].lineage_id

    split = WorldState(step=0, fields=_split_fields(children=True))
    merged = WorldState(step=8, fields=_split_fields(children=False))
    merge_states = (split, merged)
    merge_regions = _regions(merge_states, lineage_spec)
    merge_records = _track_identities(
        merge_states, merge_regions, IdentityTrackingSpec(maximum_shift_cells=16)
    )
    assert merge_records[-1].transition == "unresolved_merge"


def test_heritage_artifact_replays_source_and_is_strict_deterministic_no_clobber(
    tmp_path: Path,
) -> None:
    case_document = CASE_PATH.read_bytes()
    spec = ExperimentSpec(
        case_id="two_channel_teardrop_v0.1",
        case_sha256=hashlib.sha256(case_document).hexdigest(),
        condition="passive-trait-test",
        seed=101,
        steps=4,
        checkpoints=(0, 2, 4),
    )
    provenance = RunProvenance(
        run_id=spec.run_id,
        source_revision="heritage-test",
        source_dirty=False,
    )
    run = execute_experiment(spec, CASE_PATH, provenance=provenance)
    source = tmp_path / "source.agrun"
    write_run_artifact(source, run)
    trait_spec = TraitPacketSpec(mutation_seed=31)
    lineage_spec = LineageObservationSpec()

    identity_spec = IdentityTrackingSpec()
    first = generate_heritage_artifact(source, trait_spec, lineage_spec, identity_spec)
    second = generate_heritage_artifact(source, trait_spec, lineage_spec, identity_spec)
    first_path = write_heritage_artifact(tmp_path / "first.agheritage", first)
    second_path = write_heritage_artifact(tmp_path / "second.agheritage", second)
    loaded = read_heritage_artifact(first_path, source)

    assert loaded.source_artifact_sha256 == artifact_sha256(source)
    assert loaded.trait_specification == trait_spec
    assert loaded.inheritance_events == ()
    assert artifact_sha256(first_path) == artifact_sha256(second_path)
    for trait, matter in zip(loaded.trait_states, run.states, strict=True):
        np.testing.assert_allclose(trait.cargo, matter.fields * 0.5, atol=2e-7)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_heritage_artifact(first_path, first)

    tampered = tmp_path / "tampered.agheritage"
    with (
        zipfile.ZipFile(first_path, "r") as original,
        zipfile.ZipFile(tampered, "w") as changed,
    ):
        for name in original.namelist():
            payload = original.read(name)
            if name == "observations.json":
                payload = payload.replace(
                    b'"functional_heredity_supported_count":0',
                    b'"functional_heredity_supported_count":1',
                )
            changed.writestr(name, payload)
    with pytest.raises(ValueError, match="hash does not match"):
        read_heritage_artifact(tampered, source)
