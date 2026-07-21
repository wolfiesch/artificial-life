from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from alien_garden.functional_heritage import load_functional_heritage_spec
from alien_garden.heredity import load_heritable_parameter_spec
from alien_garden.identity import load_identity_tracking_spec
from alien_garden.lineage import load_lineage_spec
from alien_garden.natural_functional import (
    NaturalFunctionalRunSpec,
    load_natural_functional_run_spec,
    simulate_natural_functional_case,
)


PROJECT = Path(__file__).parents[1]


def test_natural_run_specification_loads_canonically() -> None:
    loaded = load_natural_functional_run_spec(
        PROJECT / "configs/natural_functional_run_v0.1.json"
    )

    assert loaded.steps == 1024
    assert loaded.checkpoints[0] == 0
    assert loaded.checkpoints[-1] == 1024
    assert loaded.mutation_magnitude == (0.02, 0.0)
    assert NaturalFunctionalRunSpec.from_dict(loaded.to_dict()) == loaded


def test_active_packet_run_is_deterministic_and_self_consistent() -> None:
    declared = load_natural_functional_run_spec(
        PROJECT / "configs/natural_functional_run_v0.1.json"
    )
    run = replace(declared, steps=4, checkpoints=(0, 2, 4))
    arguments = {
        "case_document": (PROJECT / "configs/reference_world.json").read_bytes(),
        "run_specification": run,
        "functional_specification": load_functional_heritage_spec(
            PROJECT / "configs/natural_functional_heritage_v0.1.json"
        ),
        "parameter_specification": load_heritable_parameter_spec(
            PROJECT / "configs/heritable_parameters_v0.1.json"
        ),
        "identity_specification": load_identity_tracking_spec(
            PROJECT / "configs/identity_tracking_v0.1.json"
        ),
        "lineage_specification": load_lineage_spec(
            PROJECT / "configs/lineage_observation_v0.1.json"
        ),
    }

    first = simulate_natural_functional_case(**arguments)
    second = simulate_natural_functional_case(**arguments)

    assert first.run_id == second.run_id
    assert first.evidence == second.evidence
    assert [item.state_sha256 for item in first.matter_states] == [
        item.state_sha256 for item in second.matter_states
    ]
    assert (
        first.evidence["summary"]["natural_reproduction_or_heredity_supported"] is False
    )
    assert first.evidence["gates"][0]["passed"] is True
