from __future__ import annotations

from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.identity import _best_periodic_shift, root_identities
from alien_garden.identity_v2 import (
    DominantIdentityTrackingSpec,
    _best_periodic_shifts_for_children,
    load_dominant_identity_tracking_spec,
    track_dominant_identity_transition,
)
from alien_garden.lineage import LineageObservationSpec, segment_components


RUN_ID = "b" * 64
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


def test_dominant_parent_rejects_weaker_cross_matches() -> None:
    boxes = (
        (slice(10, 18), slice(2, 10)),
        (slice(10, 18), slice(14, 22)),
    )
    parents = _segments(_state(0, boxes))
    children = _segments(_state(1, boxes))

    audited = track_dominant_identity_transition(
        parents,
        children,
        root_identities(parents),
        DominantIdentityTrackingSpec(
            maximum_shift_cells=8,
            minimum_dominant_overlap_margin=0.2,
        ),
    )

    assert len(audited.candidate_edges) == 4
    assert len(audited.rejected_edges) == 2
    assert len(audited.transition.edges) == 2
    assert {edge.relation for edge in audited.transition.edges} == {"continuation"}
    assert {decision.resolution for decision in audited.decisions} == {
        "dominant_parent"
    }
    assert all(
        decision.observed_overlap_margin == 0.5 for decision in audited.decisions
    )


def test_close_competing_parents_remain_an_explicit_merge() -> None:
    parents = _segments(
        _state(
            0,
            (
                (slice(10, 18), slice(2, 10)),
                (slice(10, 18), slice(14, 22)),
            ),
        )
    )
    children = _segments(_state(1, ((slice(10, 18), slice(8, 16)),)))

    audited = track_dominant_identity_transition(
        parents,
        children,
        root_identities(parents),
        DominantIdentityTrackingSpec(
            maximum_shift_cells=8,
            minimum_dominant_overlap_margin=0.2,
        ),
    )

    assert audited.rejected_edges == ()
    assert len(audited.transition.edges) == 2
    assert {edge.relation for edge in audited.transition.edges} == {"merge"}
    assert audited.decisions[0].resolution == "ambiguous_parents"
    assert audited.transition.child_identities[0].relation == "merge_child"


def test_v2_spec_and_audit_round_trip_strictly() -> None:
    specification = load_dominant_identity_tracking_spec(
        Path(__file__).parents[1] / "configs/identity_tracking_v0.2.json"
    )
    boxes = (
        (slice(10, 18), slice(2, 10)),
        (slice(10, 18), slice(14, 22)),
    )
    parents = _segments(_state(0, boxes))
    children = _segments(_state(1, boxes))
    audited = track_dominant_identity_transition(
        parents, children, root_identities(parents), specification
    )

    assert (
        DominantIdentityTrackingSpec.from_dict(specification.to_dict()) == specification
    )
    assert type(audited).from_dict(audited.to_dict()) == audited


def test_batched_periodic_matching_is_exactly_equivalent_to_reference() -> None:
    random = np.random.default_rng(20260720)
    for maximum_shift in (0, 1, 3):
        parent = random.random((12, 12)) > 0.72
        children = tuple(
            random.random((12, 12)) > threshold for threshold in (0.6, 0.75, 0.9)
        )
        expected = tuple(
            _best_periodic_shift(parent, child, maximum_shift) for child in children
        )
        assert (
            _best_periodic_shifts_for_children(parent, children, maximum_shift)
            == expected
        )
