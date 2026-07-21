from __future__ import annotations

import numpy as np

from alien_garden.heredity_v2_parity import _numeric_comparison


def test_numeric_comparison_reports_tolerance_and_errors() -> None:
    optimized = np.array([[[1.0, 2.0]]])
    reference = np.array([[[1.0, 2.0 + 1e-8]]])
    optimized_parameters = optimized[None, ...]
    reference_parameters = reference[None, ...]
    result = _numeric_comparison(
        optimized,
        reference,
        optimized_parameters,
        reference_parameters,
        relative_tolerance=1e-6,
        absolute_tolerance=1e-7,
    )
    assert result["within_declared_tolerance"] is True
    assert 0 < result["maximum_matter_absolute_error"] < 1e-7
    assert result["matter_l1_error"] == result["maximum_matter_absolute_error"]


def test_numeric_comparison_rejects_large_differences() -> None:
    optimized = np.zeros((1, 2, 2))
    reference = np.ones((1, 2, 2))
    result = _numeric_comparison(
        optimized,
        reference,
        optimized[None, ...],
        reference[None, ...],
        relative_tolerance=1e-6,
        absolute_tolerance=1e-7,
    )
    assert result["within_declared_tolerance"] is False
    assert result["maximum_matter_absolute_error"] == 1.0
    assert result["matter_l1_error"] == 4.0
