from __future__ import annotations

import pytest

from alien_garden import FlowLeniaConfig


def test_reference_world_configuration_is_valid() -> None:
    config = FlowLeniaConfig()

    assert (config.height, config.width) == (128, 128)
    assert config.channels == 2
    assert config.time_step == 0.2
    assert config.seed == 101


@pytest.mark.parametrize(
    "values, message",
    [
        ({"height": 16}, "dimensions"),
        ({"channels": 0}, "channels"),
        ({"time_step": 0}, "time_step"),
        ({"kernel_radius": 64}, "kernel_radius"),
        ({"seed": -1}, "seed"),
    ],
)
def test_world_configuration_rejects_unsafe_bounds(
    values: dict[str, int | float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        FlowLeniaConfig(**values)
