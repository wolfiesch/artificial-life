from __future__ import annotations

from dataclasses import replace

import pytest

from amst.fixtures import build_smoke_fixtures
from amst.integrity import appearance_provenance_checks
from amst.schema import MetricResult
from amst.transforms import build_appearance_panel
from amst.visual_evaluate import (
    build_transform_analysis,
    build_visual_source_cohort,
    spearman_rank_correlation,
)


def test_spearman_rank_correlation_handles_order_reversal_and_ties() -> None:
    assert spearman_rank_correlation([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)
    assert spearman_rank_correlation([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert spearman_rank_correlation([1, 1, 2], [3, 3, 4]) == pytest.approx(1.0)


def test_spearman_rank_correlation_refuses_degenerate_inputs() -> None:
    assert spearman_rank_correlation([1], [1]) is None
    assert spearman_rank_correlation([1, 1], [2, 3]) is None
    assert spearman_rank_correlation([1, 2], [1]) is None


def test_appearance_provenance_rejects_a_false_source_hash() -> None:
    panel = build_appearance_panel(build_smoke_fixtures(17))
    assert all(check["passed"] for check in appearance_provenance_checks(panel))
    target = next(
        trajectory
        for trajectory in panel
        if trajectory.metadata["appearance_transform"]["transform_id"]
        == "brightness_85"
    )
    metadata = dict(target.metadata)
    metadata["source_state_sha256"] = "0" * 64
    corrupted = replace(target, metadata=metadata)
    mutated = tuple(
        corrupted if trajectory is target else trajectory for trajectory in panel
    )
    failed = [
        check["check_id"]
        for check in appearance_provenance_checks(mutated)
        if not check["passed"]
    ]
    assert failed == [
        f"{target.metadata['source_run_id']}_source_hashes_truthful"
    ]


def test_expanded_visual_cohort_has_distinct_smoke_and_evogrid_sources() -> None:
    sources = build_visual_source_cohort(101)
    assert len(sources) == 12
    assert sum(source.fixture_id.startswith("smoke_") for source in sources) == 5
    assert sum(source.fixture_id == "evogrid" for source in sources) == 7
    assert len({source.run_id for source in sources}) == len(sources)
    smoke_only = build_visual_source_cohort(101, "smoke")
    assert [source.run_id for source in smoke_only] == [
        source.run_id for source in sources[:5]
    ]
    with pytest.raises(ValueError, match="unsupported visual source set"):
        build_visual_source_cohort(101, "unknown")  # type: ignore[arg-type]


def test_transform_analysis_reports_every_noncanonical_pair() -> None:
    sources = build_smoke_fixtures(19)[:2]
    panel = build_appearance_panel(sources)
    results = [
        MetricResult(
            metric_id="probe",
            metric_version="0.1",
            run_id=trajectory.run_id,
            status="ok",
            score=float(index),
            score_direction="higher",
        )
        for index, trajectory in enumerate(panel)
    ]
    analysis = build_transform_analysis(panel, results)
    assert analysis["schema_version"] == "visual-transform-analysis-v0.2"
    assert len(analysis["records"]) == len(panel) // len(sources) - 1
    assert all(record["pair_count"] == 2 for record in analysis["records"])
    assert all(
        len(record["pairs"]) == 2
        and all("rank_shift" in pair for pair in record["pairs"])
        and record["maximum_absolute_rank_shift"] is not None
        for record in analysis["records"]
    )
    assert {record["transform_policy_class"] for record in analysis["records"]} == {
        "mild_nuisance",
        "alternate_renderer",
    }


def test_transform_analysis_averages_repeated_sources_inside_units() -> None:
    sources = build_smoke_fixtures(23)[:2]
    panel = build_appearance_panel(sources)
    grouped = tuple(
        replace(
            trajectory,
            metadata={**trajectory.metadata, "qualification_unit": "shared"},
        )
        for trajectory in panel
    )
    results = [
        MetricResult(
            metric_id="probe",
            metric_version="0.1",
            run_id=trajectory.run_id,
            status="ok",
            score=float(index),
            score_direction="higher",
        )
        for index, trajectory in enumerate(grouped)
    ]
    analysis = build_transform_analysis(
        grouped, results, unit_metadata_key="qualification_unit"
    )
    assert analysis["independent_unit_count"] == 1
    assert analysis["source_trajectory_count"] == 2
    assert analysis["source_trajectories_per_unit"] == [2]
    assert all(record["pair_count"] == 1 for record in analysis["records"])
    assert all(
        record["pairs"][0]["source_trajectory_count"] == 2
        for record in analysis["records"]
    )
