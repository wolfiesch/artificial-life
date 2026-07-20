from __future__ import annotations

import numpy as np
import pytest

from alien_garden import WorldState


def test_world_state_is_immutable_and_hashes_scientific_values() -> None:
    source = np.array(
        [
            [[0.0, 0.25], [0.5, 1.0]],
            [[1.0, 0.5], [0.25, 0.0]],
        ],
        dtype=np.float64,
    )
    first = WorldState(step=4, fields=source)
    second = WorldState(step=4, fields=source.copy())

    assert first.fields.dtype == np.float32
    assert first.channel_mass == pytest.approx((1.75, 1.75))
    assert first.state_sha256 == second.state_sha256
    assert not first.fields.flags.writeable
    with pytest.raises(ValueError, match="read-only"):
        first.fields[0, 0, 0] = 1.0


@pytest.mark.parametrize(
    "fields, message",
    [
        (np.zeros((2, 2)), "shape"),
        (np.array([[[np.nan]]]), "finite"),
        (np.array([[[-0.1]]]), "non-negative"),
    ],
)
def test_world_state_rejects_invalid_scientific_state(
    fields: np.ndarray, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        WorldState(step=0, fields=fields)
