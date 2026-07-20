from __future__ import annotations

import json
from pathlib import Path

import pytest

from alien_garden import __version__
from alien_garden.batch import run_matched_cohort
from alien_garden.ecology_analysis import (
    ECOLOGY_ANALYSIS_SCHEMA,
    analyze_ecology_cohort,
)
from alien_garden.lineage import LineageObservationSpec, read_lineage_observation


PROJECT = Path(__file__).parents[1]
COHORT = PROJECT / "configs/smoke_resource_cohort.json"


def test_ecology_analysis_is_paired_source_bound_and_no_clobber(
    tmp_path: Path,
) -> None:
    cohort = run_matched_cohort(COHORT, tmp_path / "cohort", project_root=PROJECT)
    output = tmp_path / "analysis"
    path = analyze_ecology_cohort(
        cohort.summary_path,
        LineageObservationSpec(),
        output,
    )
    values = json.loads(path.read_text(encoding="utf-8"))

    assert values["schema_version"] == ECOLOGY_ANALYSIS_SCHEMA
    assert values["analysis_implementation"]["alien_garden_version"] == __version__
    assert (
        len(values["analysis_implementation"]["ecology_analysis_source_sha256"]) == 64
    )
    assert len(values["analysis_implementation"]["lineage_source_sha256"]) == 64
    assert values["cohort_id"] == cohort.cohort_id
    assert values["run_count"] == 8
    assert values["pre_coupling_matter_identity"] is True
    assert values["validation"]["all_artifact_hashes_match"] is True
    assert values["validation"]["all_resource_capacities_respected"] is True
    assert values["validation"]["all_matter_equations_present"] is True
    assert values["reproduction_supported"] is False
    assert values["heredity_supported"] is False

    paired = {
        item["condition"]: item for item in values["paired_differences_vs_uncoupled"]
    }
    assert paired["uncoupled_control"]["mean_matter_persistence_ratio"] == 0
    assert paired["dynamic_consumable_resource"]["mean_matter_persistence_ratio"] > 0

    for record in values["runs"]:
        observation = read_lineage_observation(output / record["lineage_artifact"])
        assert observation.run_id == record["run_id"]
        assert observation.source_artifact_sha256 == record["artifact_sha256"]

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        analyze_ecology_cohort(
            cohort.summary_path,
            LineageObservationSpec(),
            output,
        )
