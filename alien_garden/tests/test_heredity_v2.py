from __future__ import annotations

import numpy as np
import pytest
from dataclasses import replace
from pathlib import Path

from alien_garden.contracts import WorldState
from alien_garden.heredity import (
    HeritableParameterSpec,
    ParameterBound,
    component_packet,
    initialize_parameter_state,
)
from alien_garden.heredity_v2 import (
    SplitChild,
    SplitCopyRecord,
    copy_parent_packet_to_split_children,
)
from alien_garden.functional_heritage import load_functional_heritage_spec
from alien_garden.identity_v2 import load_dominant_identity_tracking_spec
from alien_garden.lineage import LineageObservationSpec
from alien_garden.natural_functional import load_natural_functional_run_spec
from alien_garden.natural_functional_v2 import simulate_natural_functional_case_v2
from alien_garden.natural_functional_v2_artifact import (
    artifact_sha256,
    read_natural_functional_v2_artifact,
    write_natural_functional_v2_artifact,
)


PROJECT = Path(__file__).parents[1]


SPECIFICATION = HeritableParameterSpec(
    parameters=(
        ParameterBound("mobility", 0.0, 1.0),
        ParameterBound("resource_affinity", -1.0, 1.0),
    ),
    maximum_mutation_delta=(0.1, 0.25),
)


def _matter(step: int, boxes: tuple[tuple[slice, slice], ...]) -> WorldState:
    fields = np.zeros((2, 16, 16), dtype=np.float32)
    for y, x in boxes:
        fields[0, y, x] = 0.75
        fields[1, y, x] = 0.25
    return WorldState(step=step, fields=fields)


def _mask(box: tuple[slice, slice]) -> np.ndarray:
    result = np.zeros((16, 16), dtype=np.bool_)
    result[box] = True
    return result


def test_split_copy_sets_every_child_to_the_hash_bound_parent_packet() -> None:
    parent_box = (slice(4, 12), slice(4, 12))
    child_boxes = (
        (slice(4, 12), slice(2, 6)),
        (slice(4, 12), slice(10, 14)),
    )
    parent_matter = _matter(0, (parent_box,))
    child_matter = _matter(1, child_boxes)
    parent_parameters = initialize_parameter_state(
        parent_matter, (0.4, 0.1), SPECIFICATION
    )
    child_parameters = initialize_parameter_state(
        child_matter, (0.2, -0.3), SPECIFICATION
    )
    children = tuple(
        SplitChild(
            component_id=str(index + 2) * 64,
            persistent_id=str(index + 4) * 64,
            mask=_mask(box),
        )
        for index, box in enumerate(child_boxes)
    )

    copied, record = copy_parent_packet_to_split_children(
        parent_parameters=parent_parameters,
        parent_matter=parent_matter,
        parent_mask=_mask(parent_box),
        parent_component_id="a" * 64,
        parent_persistent_id="b" * 64,
        child_parameters=child_parameters,
        child_matter=child_matter,
        children=children,
        specification=SPECIFICATION,
    )

    assert record.parent_packet == pytest.approx((0.4, 0.1))
    assert np.allclose(record.child_packets_before_copy, ((0.2, -0.3),) * 2)
    assert np.allclose(record.child_packets_after_copy, ((0.4, 0.1),) * 2)
    assert record.maximum_pre_copy_error == pytest.approx(0.4)
    assert record.maximum_post_copy_error < 1e-7
    assert record.before_state_sha256 == child_parameters.state_sha256
    assert record.after_state_sha256 == copied.state_sha256
    assert record.parent_state_sha256 == parent_parameters.state_sha256
    assert len(record.record_sha256) == 64
    assert SplitCopyRecord.from_dict(record.to_dict()) == record
    for child in children:
        assert component_packet(
            copied, child_matter, child.mask, SPECIFICATION
        ) == pytest.approx((0.4, 0.1))


def test_split_copy_rejects_overlapping_child_masks() -> None:
    parent_box = (slice(4, 12), slice(4, 12))
    child_box = (slice(4, 12), slice(2, 8))
    parent_matter = _matter(0, (parent_box,))
    child_matter = _matter(1, (child_box,))
    parent_parameters = initialize_parameter_state(
        parent_matter, (0.4, 0.1), SPECIFICATION
    )
    child_parameters = initialize_parameter_state(
        child_matter, (0.2, -0.3), SPECIFICATION
    )
    overlap = _mask(child_box)

    with pytest.raises(ValueError, match="child masks must not overlap"):
        copy_parent_packet_to_split_children(
            parent_parameters=parent_parameters,
            parent_matter=parent_matter,
            parent_mask=_mask(parent_box),
            parent_component_id="a" * 64,
            parent_persistent_id="b" * 64,
            child_parameters=child_parameters,
            child_matter=child_matter,
            children=(
                SplitChild("c" * 64, "d" * 64, overlap),
                SplitChild("e" * 64, "f" * 64, overlap),
            ),
            specification=SPECIFICATION,
        )


def test_step_resolved_runner_retains_empty_component_steps_as_data() -> None:
    run = replace(
        load_natural_functional_run_spec(
            PROJECT / "configs/natural_functional_run_v0.1.json"
        ),
        steps=2,
        checkpoints=(0, 1, 2),
    )
    arguments = {
        "case_document": (PROJECT / "configs/reference_world.json").read_bytes(),
        "run_specification": run,
        "functional_specification": load_functional_heritage_spec(
            PROJECT / "configs/natural_functional_heritage_v0.1.json"
        ),
        "parameter_specification": SPECIFICATION,
        "identity_specification": load_dominant_identity_tracking_spec(
            PROJECT / "configs/identity_tracking_v0.2.json"
        ),
        "lineage_specification": LineageObservationSpec(
            threshold_fraction=0.5,
            minimum_component_cells=100_000,
            minimum_component_mass_fraction=0.01,
        ),
    }

    first = simulate_natural_functional_case_v2(**arguments)
    second = simulate_natural_functional_case_v2(**arguments)

    assert first.to_dict() == second.to_dict()
    assert first.empty_component_steps == (0, 1, 2)
    assert first.summary["split_event_count"] == 0
    assert first.summary["natural_reproduction_or_heredity_supported"] is False


def test_v2_artifact_replays_strictly_and_refuses_to_clobber(tmp_path: Path) -> None:
    run = replace(
        load_natural_functional_run_spec(
            PROJECT / "configs/natural_functional_run_v0.1.json"
        ),
        steps=2,
        checkpoints=(0, 1, 2),
    )
    case_document = (PROJECT / "configs/reference_world.json").read_bytes()
    functional = load_functional_heritage_spec(
        PROJECT / "configs/natural_functional_heritage_v0.1.json"
    )
    identity = load_dominant_identity_tracking_spec(
        PROJECT / "configs/identity_tracking_v0.2.json"
    )
    lineage = LineageObservationSpec(
        threshold_fraction=0.5,
        minimum_component_cells=100_000,
        minimum_component_mass_fraction=0.01,
    )
    result = simulate_natural_functional_case_v2(
        case_document=case_document,
        run_specification=run,
        functional_specification=functional,
        parameter_specification=SPECIFICATION,
        identity_specification=identity,
        lineage_specification=lineage,
    )
    output = tmp_path / "empty.agheredity2"
    write_natural_functional_v2_artifact(
        output,
        result=result,
        case_document=case_document,
        run_specification=run,
        functional_specification=functional,
        parameter_specification=SPECIFICATION,
        identity_specification=identity,
        lineage_specification=lineage,
    )

    replayed = read_natural_functional_v2_artifact(output)

    assert replayed.to_dict() == result.to_dict()
    assert len(artifact_sha256(output)) == 64
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_natural_functional_v2_artifact(
            output,
            result=result,
            case_document=case_document,
            run_specification=run,
            functional_specification=functional,
            parameter_specification=SPECIFICATION,
            identity_specification=identity,
            lineage_specification=lineage,
        )
