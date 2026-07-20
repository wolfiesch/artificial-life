from __future__ import annotations

from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.identity import (
    IdentityTrackingSpec,
    load_identity_tracking_spec,
    root_identities,
    track_identity_transition,
)
from alien_garden.lineage import LineageObservationSpec, segment_components


RUN_ID = "a" * 64
LINEAGE_SPEC = LineageObservationSpec(
    threshold_fraction=0.5,
    minimum_component_cells=4,
    minimum_component_mass_fraction=0.01,
)


def _state(step: int, boxes: tuple[tuple[slice, slice], ...]) -> WorldState:
    fields = np.zeros((2, 32, 32), dtype=np.float32)
    for y, x in boxes:
        fields[0, y, x] = 0.75
        fields[1, y, x] = 0.25
    return WorldState(step=step, fields=fields)


def _segments(state: WorldState):
    return segment_components(state, RUN_ID, LINEAGE_SPEC)


def test_identity_survives_motion_and_periodic_wraparound() -> None:
    parents = _segments(_state(0, ((slice(10, 14), slice(27, 31)),)))
    children = _segments(_state(1, ((slice(10, 14), slice(0, 4)),)))
    roots = root_identities(parents)

    transition = track_identity_transition(
        parents,
        children,
        roots,
        IdentityTrackingSpec(maximum_shift_cells=5),
    )

    assert len(transition.edges) == 1
    assert transition.edges[0].relation == "continuation"
    assert transition.edges[0].shift_x == 5
    assert transition.child_identities[0].persistent_id == roots[0].persistent_id


def test_split_creates_two_children_with_one_direct_parent() -> None:
    parents = _segments(_state(0, ((slice(10, 18), slice(10, 18)),)))
    children = _segments(
        _state(
            1,
            (
                (slice(10, 18), slice(7, 11)),
                (slice(10, 18), slice(17, 21)),
            ),
        )
    )
    roots = root_identities(parents)
    transition = track_identity_transition(
        parents,
        children,
        roots,
        IdentityTrackingSpec(maximum_shift_cells=5),
    )

    assert len(transition.edges) == 2
    assert {edge.relation for edge in transition.edges} == {"split"}
    assert {item.relation for item in transition.child_identities} == {"split_child"}
    assert all(
        item.parent_persistent_ids == (roots[0].persistent_id,)
        for item in transition.child_identities
    )
    assert len({item.persistent_id for item in transition.child_identities}) == 2


def test_merge_is_explicit_and_does_not_silently_keep_one_parent_identity() -> None:
    parents = _segments(
        _state(
            0,
            (
                (slice(10, 18), slice(7, 11)),
                (slice(10, 18), slice(17, 21)),
            ),
        )
    )
    children = _segments(_state(1, ((slice(10, 18), slice(10, 18)),)))
    roots = root_identities(parents)
    transition = track_identity_transition(
        parents,
        children,
        roots,
        IdentityTrackingSpec(maximum_shift_cells=5),
    )

    assert len(transition.edges) == 2
    assert {edge.relation for edge in transition.edges} == {"merge"}
    child = transition.child_identities[0]
    assert child.relation == "merge_child"
    assert child.persistent_id not in {item.persistent_id for item in roots}
    assert set(child.parent_persistent_ids) == {item.persistent_id for item in roots}


def test_unmatched_lookalike_is_a_new_identity_not_a_child() -> None:
    parents = _segments(_state(0, ((slice(2, 6), slice(2, 6)),)))
    children = _segments(_state(1, ((slice(20, 24), slice(20, 24)),)))
    roots = root_identities(parents)
    transition = track_identity_transition(
        parents,
        children,
        roots,
        IdentityTrackingSpec(maximum_shift_cells=3),
    )

    assert transition.edges == ()
    assert transition.child_identities[0].relation == "new"
    assert transition.child_identities[0].parent_persistent_ids == ()


def test_identity_spec_and_transition_round_trip_strictly() -> None:
    specification = load_identity_tracking_spec(
        Path(__file__).parents[1] / "configs/identity_tracking_v0.1.json"
    )
    parents = _segments(_state(0, ((slice(10, 14), slice(10, 14)),)))
    children = _segments(_state(1, ((slice(10, 14), slice(11, 15)),)))
    transition = track_identity_transition(
        parents, children, root_identities(parents), specification
    )

    assert IdentityTrackingSpec.from_dict(specification.to_dict()) == specification
    assert type(transition).from_dict(transition.to_dict()) == transition
