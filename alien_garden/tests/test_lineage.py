from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.lineage import (
    LineageObservationSpec,
    observe_lineage_states,
    read_lineage_observation,
    write_lineage_observation,
)


def _fields(*, split: bool, wrapped: bool = False) -> np.ndarray:
    fields = np.zeros((2, 32, 32), dtype=np.float32)
    if wrapped:
        fields[0, 12:20, :2] = 0.75
        fields[1, 12:20, :2] = 0.25
        fields[0, 12:20, -2:] = 0.75
        fields[1, 12:20, -2:] = 0.25
    elif split:
        fields[0, 10:14, 5:13] = 0.75
        fields[1, 10:14, 5:13] = 0.25
        fields[0, 18:22, 19:27] = 0.75
        fields[1, 18:22, 19:27] = 0.25
    else:
        fields[0, 12:20, 12:20] = 0.75
        fields[1, 12:20, 12:20] = 0.25
    return fields


def _observe(states: tuple[WorldState, ...]):
    return observe_lineage_states(
        states,
        run_id="a" * 64,
        source_artifact_sha256="b" * 64,
        specification=LineageObservationSpec(),
    )


def test_split_is_recorded_without_reproduction_or_heredity_claim() -> None:
    observation = _observe(
        (
            WorldState(step=0, fields=_fields(split=False)),
            WorldState(step=16, fields=_fields(split=True)),
        )
    )

    assert len(observation.split_candidates) == 1
    assert len(observation.heredity_assessments) == 1
    split = observation.split_candidates[0]
    heredity = observation.heredity_assessments[0]
    assert len(split.child_component_ids) == 2
    assert split.collective_mass_ratio == pytest.approx(1.0)
    assert heredity.phenotypic_resemblance_observed is True
    assert heredity.minimum_similarity == pytest.approx(1.0)
    document = observation.to_dict()
    assert document["split_candidates"][0]["supports_reproduction"] is False
    assert document["heredity_assessments"][0]["supports_heredity"] is False
    assert document["summary"]["reproduction_supported_count"] == 0
    assert document["summary"]["heredity_supported_count"] == 0


def test_no_split_and_periodic_connectivity_are_negative_controls() -> None:
    stable = _observe(
        (
            WorldState(step=0, fields=_fields(split=False)),
            WorldState(step=16, fields=_fields(split=False)),
        )
    )
    wrapped = _observe(
        (
            WorldState(step=0, fields=_fields(split=False, wrapped=True)),
            WorldState(step=16, fields=_fields(split=False, wrapped=True)),
        )
    )

    assert stable.split_candidates == ()
    assert wrapped.split_candidates == ()
    assert [
        len([item for item in wrapped.components if item.step == step])
        for step in wrapped.checkpoint_steps
    ] == [1, 1]


def test_lineage_sidecar_is_strict_source_bound_and_no_clobber(tmp_path: Path) -> None:
    observation = _observe(
        (
            WorldState(step=0, fields=_fields(split=False)),
            WorldState(step=16, fields=_fields(split=True)),
        )
    )
    path = tmp_path / "synthetic.aglineage.json"
    write_lineage_observation(path, observation)

    loaded = read_lineage_observation(path)
    assert loaded.document == observation.document
    assert loaded.sha256 == observation.sha256
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_lineage_observation(path, observation)

    values = json.loads(path.read_text(encoding="utf-8"))
    values["heredity_assessments"][0]["supports_heredity"] = True
    tampered = tmp_path / "tampered.aglineage.json"
    tampered.write_text(json.dumps(values), encoding="utf-8")
    with pytest.raises(ValueError, match="cannot support heredity"):
        read_lineage_observation(tampered)
