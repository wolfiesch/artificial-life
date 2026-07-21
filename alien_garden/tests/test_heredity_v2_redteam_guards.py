from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from alien_garden.functional_heritage import load_functional_heritage_spec
from alien_garden.heredity import load_heritable_parameter_spec
from alien_garden.heredity_v2_redteam import ATTACK_IDS, run_heredity_v2_redteam
from alien_garden.identity_v2 import load_dominant_identity_tracking_spec
from alien_garden.lineage import LineageObservationSpec
from alien_garden.natural_functional import load_natural_functional_run_spec
from alien_garden.natural_functional_v2 import simulate_natural_functional_case_v2
from alien_garden.natural_functional_v2_artifact import (
    write_natural_functional_v2_artifact,
)


PROJECT = Path(__file__).parents[1]


def test_redteam_requires_real_split_and_rejected_candidate_evidence(
    tmp_path: Path,
) -> None:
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
    parameters = load_heritable_parameter_spec(
        PROJECT / "configs/heritable_parameters_v0.1.json"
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
        parameter_specification=parameters,
        identity_specification=identity,
        lineage_specification=lineage,
    )
    artifact = write_natural_functional_v2_artifact(
        tmp_path / "empty.agheredity2",
        result=result,
        case_document=case_document,
        run_specification=run,
        functional_specification=functional,
        parameter_specification=parameters,
        identity_specification=identity,
        lineage_specification=lineage,
    )

    assert len(ATTACK_IDS) == len(set(ATTACK_IDS)) == 5
    with pytest.raises(ValueError, match="needs a split copy"):
        run_heredity_v2_redteam(artifact, tmp_path / "attacks.json")
    assert not (tmp_path / "attacks.json").exists()
