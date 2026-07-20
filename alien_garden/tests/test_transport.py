from __future__ import annotations

import numpy as np
import pytest

from alien_garden.flow_lenia.transport import periodic_sobel, reintegrate


def test_reintegration_keeps_stationary_mass_in_place_at_zero_temperature_limit() -> (
    None
):
    fields = np.zeros((1, 8, 8), dtype=np.float64)
    fields[0, 3, 4] = 2.5
    flow = np.zeros((1, 2, 8, 8), dtype=np.float64)

    moved = reintegrate(fields, flow, time_step=0.2, temperature=0.5)

    np.testing.assert_array_equal(moved, fields)


def test_reintegration_wraps_across_edges_and_conserves_each_channel() -> None:
    random = np.random.default_rng(42)
    fields = random.uniform(0.0, 1.0, size=(2, 16, 20))
    flow = random.normal(0.0, 20.0, size=(2, 2, 16, 20))

    moved = reintegrate(fields, flow, time_step=0.2, temperature=0.65)

    assert moved.min() >= 0
    assert moved.sum(axis=(1, 2)) == pytest.approx(
        fields.sum(axis=(1, 2)), rel=1e-12, abs=1e-12
    )


def test_periodic_sobel_points_toward_a_right_hand_peak() -> None:
    field = np.zeros((7, 7), dtype=np.float64)
    field[3, 4] = 1.0

    gradient_y, gradient_x = periodic_sobel(field)

    assert gradient_y[3, 3] == pytest.approx(0.0)
    assert gradient_x[3, 3] > 0
