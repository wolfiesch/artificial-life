from __future__ import annotations

import numpy as np
import pytest

from alien_garden import KernelSpec
from alien_garden.flow_lenia.kernels import gaussian_growth, radial_kernel


def _kernel_spec() -> KernelSpec:
    return KernelSpec(
        source_channel=0,
        target_channel=0,
        radius_scale=0.8,
        ring_centers=(0.25, 0.65),
        ring_weights=(1.0, 0.5),
        ring_widths=(0.1, 0.15),
        growth_center=0.2,
        growth_width=0.05,
    )


def test_growth_mapping_peaks_at_declared_center() -> None:
    values = gaussian_growth(np.array([0.0, 0.2, 1.0]), center=0.2, width=0.05)

    assert values[1] == pytest.approx(1.0)
    assert values[0] < -0.99
    assert values[2] == pytest.approx(-1.0)


def test_radial_kernel_is_normalized_symmetric_and_bounded() -> None:
    kernel = radial_kernel(64, 64, max_radius=10, spec=_kernel_spec())

    assert kernel.sum() == pytest.approx(1.0)
    assert kernel[3, 4] == pytest.approx(kernel[-3, -4])
    assert kernel[0, 9] == 0.0
    assert not kernel.flags.writeable


@pytest.mark.parametrize(
    "values, message",
    [
        ({"radius_scale": 0.0}, "radius_scale"),
        ({"ring_weights": (0.0, 0.0)}, "positive"),
        ({"ring_widths": (0.1,)}, "equal lengths"),
        ({"growth_width": 0.0}, "growth_width"),
    ],
)
def test_kernel_spec_rejects_invalid_parameters(
    values: dict[str, float | tuple[float, ...]], message: str
) -> None:
    parameters = {
        "source_channel": 0,
        "target_channel": 0,
        "radius_scale": 0.8,
        "ring_centers": (0.25, 0.65),
        "ring_weights": (1.0, 0.5),
        "ring_widths": (0.1, 0.15),
        "growth_center": 0.2,
        "growth_width": 0.05,
    }
    parameters.update(values)

    with pytest.raises(ValueError, match=message):
        KernelSpec(**parameters)
