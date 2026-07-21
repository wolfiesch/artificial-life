from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from alien_garden.functional_heritage import load_functional_heritage_spec
from alien_garden.heredity import load_heritable_parameter_spec
from alien_garden.identity_v2 import load_dominant_identity_tracking_spec
from alien_garden.lineage import load_lineage_spec
from alien_garden.natural_functional import load_natural_functional_run_spec
from alien_garden.natural_functional_v2 import simulate_natural_functional_case_v2


PROJECT = Path(__file__).parents[1]


def test_step_resolved_runner_tracks_real_components_deterministically() -> None:
    run = replace(
        load_natural_functional_run_spec(
            PROJECT / "configs/natural_functional_run_v0.1.json"
        ),
        steps=4,
        checkpoints=(0, 1, 2, 3, 4),
    )
    arguments = {
        "case_document": (PROJECT / "configs/reference_world.json").read_bytes(),
        "run_specification": run,
        "functional_specification": load_functional_heritage_spec(
            PROJECT / "configs/natural_functional_heritage_v0.1.json"
        ),
        "parameter_specification": load_heritable_parameter_spec(
            PROJECT / "configs/heritable_parameters_v0.1.json"
        ),
        "identity_specification": load_dominant_identity_tracking_spec(
            PROJECT / "configs/identity_tracking_v0.2.json"
        ),
        "lineage_specification": load_lineage_spec(
            PROJECT / "configs/lineage_observation_v0.1.json"
        ),
    }

    first = simulate_natural_functional_case_v2(**arguments)
    second = simulate_natural_functional_case_v2(**arguments)

    assert first.to_dict() == second.to_dict()
    assert first.empty_component_steps == ()
    assert len(first.step_digests) == 5
    assert len(first.root_episodes) == 1
    assert len(first.identity_audits) == 4
    assert all(
        audit.transition.child_step == audit.transition.parent_step + 1
        for audit in first.identity_audits
    )
    assert first.summary["natural_reproduction_or_heredity_supported"] is False
