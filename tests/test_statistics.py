from __future__ import annotations

import pytest

from amst.integrity import metric_direction_checks, validate_metric_directions
from amst.schema import MetricResult
from amst.statistics import (
    bootstrap_median_interval,
    build_paired_analysis,
    exact_sign_flip_pvalue,
    hierarchical_bootstrap_median_interval,
    holm_adjust,
)


def test_exact_sign_flip_pvalue_enumerates_all_assignments() -> None:
    assert exact_sign_flip_pvalue([1.0, 2.0, 3.0]) == pytest.approx(0.25)
    assert exact_sign_flip_pvalue([0.0, 0.0, 0.0]) == 1.0


def test_bootstrap_interval_is_reproducible_and_contains_median() -> None:
    first = bootstrap_median_interval([1.0, 2.0, 3.0, 4.0], draws=1_000)
    second = bootstrap_median_interval([1.0, 2.0, 3.0, 4.0], draws=1_000)
    assert first == second
    assert first[0] <= 2.5 <= first[1]


def test_holm_adjustment_preserves_order_and_caps_at_one() -> None:
    assert holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_hierarchical_bootstrap_is_reproducible_and_resamples_both_levels() -> None:
    groups = ([1.0, 1.2, 0.8], [2.0, 2.2, 1.8], [3.0, 3.2, 2.8])
    first = hierarchical_bootstrap_median_interval(groups, draws=1_000)
    second = hierarchical_bootstrap_median_interval(groups, draws=1_000)
    assert first == second
    assert first[0] <= 2.0 <= first[1]


def test_statistics_reject_empty_inputs() -> None:
    with pytest.raises(ValueError, match="at least one"):
        exact_sign_flip_pvalue([])
    with pytest.raises(ValueError, match="at least one"):
        bootstrap_median_interval([])
    with pytest.raises(ValueError, match="at least one"):
        hierarchical_bootstrap_median_interval([[]])


def _direction_results() -> list[MetricResult]:
    return [
        MetricResult(
            metric_id="probe",
            metric_version="0.1",
            run_id=run_id,
            status="ok",
            score=score,
            score_direction=direction,
        )
        for run_id, score, direction in (
            ("one", 1.0, "higher"),
            ("two", 2.0, "lower"),
        )
    ]


def test_paired_analysis_rejects_inconsistent_score_directions() -> None:
    results = _direction_results()
    with pytest.raises(ValueError, match="inconsistent metric score directions"):
        validate_metric_directions(results)
    with pytest.raises(ValueError, match="inconsistent metric score directions"):
        build_paired_analysis((), results)


def test_declared_direction_gate_rejects_a_systematic_reversal() -> None:
    results = [
        MetricResult(
            metric_id="probe",
            metric_version="0.1",
            run_id=run_id,
            status="ok",
            score=score,
            score_direction="lower",
        )
        for run_id, score in (("one", 1.0), ("two", 2.0))
    ]
    checks = metric_direction_checks(results, {"probe": "higher"})
    assert checks[0]["passed"]
    assert not checks[1]["passed"]
