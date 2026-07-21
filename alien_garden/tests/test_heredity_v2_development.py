from __future__ import annotations

import json
from pathlib import Path

import pytest

from alien_garden.functional_heritage import load_functional_heritage_spec
from alien_garden.heredity import load_heritable_parameter_spec
from alien_garden.heredity_v2_development import (
    compare_heredity_v2_development_cohorts,
    run_heredity_v2_development_cohort,
    write_heredity_v2_development_comparison,
)
from alien_garden.identity_v2 import load_dominant_identity_tracking_spec
from alien_garden.lineage import load_lineage_spec
from alien_garden.natural_functional import load_natural_functional_run_spec


PROJECT = Path(__file__).parents[1]


def _arguments(output: Path) -> dict[str, object]:
    return {
        "cohort": {
            "schema_version": "known-test-cohort",
            "configurations": [
                {
                    "configuration_id": "known_case_00",
                    "initial_seed": 123,
                    "mutation_seed": 456,
                    "case_parameters": {
                        "initial_state.amplitude": 0.38,
                        "rule.concentration_threshold": 1.0,
                        "rule.temperature": 0.48,
                    },
                }
            ],
        },
        "base_case_document": (PROJECT / "configs/reference_world.json").read_bytes(),
        "run_specification": load_natural_functional_run_spec(
            PROJECT / "configs/natural_functional_run_v0.1.json"
        ),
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
        "output": output,
        "steps": 2,
    }


def test_development_cohort_is_no_clobber_and_repeats_exactly(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first_report = run_heredity_v2_development_cohort(**_arguments(first))
    second_report = run_heredity_v2_development_cohort(**_arguments(second))

    assert first_report["development_only"] is True
    assert first_report["known_outcome_derived_cases"] is True
    assert first_report["aggregate"]["completed_run_count"] == 1
    assert first_report["aggregate"]["clean_depth_three_run_count"] == 0
    assert first_report["aggregate"]["clean_depth_three_configuration_ids"] == []
    assert (
        first_report["scientific_payload_sha256"]
        == second_report["scientific_payload_sha256"]
    )
    comparison = compare_heredity_v2_development_cohorts(first, second)
    assert comparison["scientific_payloads_match"] is True
    assert comparison["artifact_hashes_match"] is True
    comparison_path = write_heredity_v2_development_comparison(
        tmp_path / "comparison.json", comparison
    )
    assert json.loads(comparison_path.read_bytes()) == comparison
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_heredity_v2_development_comparison(comparison_path, comparison)
    assert json.loads((first / "summary.json").read_bytes()) == first_report
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_heredity_v2_development_cohort(**_arguments(first))
