"""Tank health signals must mean the same thing at every world size.

Stewardship compares `activity` against a fixed threshold and mass against fixed
limits. If either reading depends on grid size, the self-healing that keeps an
unattended tank alive is silently disarmed on a larger world: a frozen 512x512
tank can read healthier than a thriving 128x128 one.
"""

from __future__ import annotations

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.tank.world import LivingTank, TankConfig


def _config(size: int, **overrides: object) -> TankConfig:
    return TankConfig(
        height=size,
        width=size,
        channels=2,
        kernel_radius=13,
        case_name="reference_world.json",
        season_depth=0.0,
        patch_count=1,
        patch_size=min(30, size),
        **overrides,  # type: ignore[arg-type]
    )


def _drifting_blob(size: int, offset: int) -> WorldState:
    """One fixed-size blob on a variable-size grid, shifted by `offset` cells."""

    fields = np.zeros((2, size, size), dtype=np.float32)
    axis = np.arange(size, dtype=np.float32)
    center = size // 2
    for channel in range(2):
        dy = np.minimum(np.abs(axis - center - offset), size - np.abs(axis - center - offset))
        dx = np.minimum(np.abs(axis - center), size - np.abs(axis - center))
        blob = np.exp(-(dy[:, None] ** 2 + dx[None, :] ** 2) / (2.0 * 6.0**2))
        fields[channel] = blob.astype(np.float32)
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def _activity_for(size: int) -> float:
    tank = LivingTank(_config(size))
    tank._publish(_drifting_blob(size, 0))
    tank._publish(WorldState(step=10, fields=_drifting_blob(size, 3).fields))
    return float(tank.snapshot()["activity"])


def test_activity_is_independent_of_grid_size() -> None:
    """The same blob moving the same distance reads the same at any world size.

    This is the contract stewardship depends on. Before the fix a 512x512 world
    read roughly four times calmer than a 128x128 one running identical
    dynamics, so a fixed inactivity threshold could never fire on a large tank.
    """

    readings = {size: _activity_for(size) for size in (128, 256, 512)}
    assert min(readings.values()) > 0.0, readings
    spread = max(readings.values()) / min(readings.values())
    assert spread < 1.01, readings


def test_activity_is_independent_of_steps_between_frames() -> None:
    """Publishing less often must not make a lively world look calm."""

    readings = []
    for steps in (1, 4, 16):
        tank = LivingTank(_config(256))
        tank._publish(_drifting_blob(256, 0))
        # Same total displacement, spread over a different number of steps.
        tank._publish(WorldState(step=steps, fields=_drifting_blob(256, 3).fields))
        readings.append(float(tank.snapshot()["activity"]) * steps)

    # Scaling back by the step count must recover one consistent per-frame rate.
    assert max(readings) / min(readings) < 1.05, readings


@pytest.mark.parametrize("size", [128, 512])
def test_mass_limits_are_densities_not_totals(size: int) -> None:
    """A world at the same mean density must be judged the same at any size."""

    tank = LivingTank(_config(size))
    cells = 2 * size * size

    over = WorldState(
        step=1,
        fields=np.full((2, size, size), 0.30, dtype=np.float32),
    )
    stewarded = tank._steward(over, step_activity=1.0)
    density = float(stewarded.fields.sum(dtype=np.float64)) / cells
    assert density <= tank.config.mass_ceiling_density, size

    under = WorldState(
        step=2,
        fields=np.full((2, size, size), 1.0e-5, dtype=np.float32),
    )
    rescued = tank._steward(under, step_activity=1.0)
    rescued_density = float(rescued.fields.sum(dtype=np.float64)) / cells
    assert rescued_density > tank.config.mass_floor_density, size


def test_frozen_world_trips_the_inactivity_gate() -> None:
    """A world that stops moving must eventually be noticed and nudged."""

    tank = LivingTank(_config(256, inactivity_window_steps=3))
    still = _drifting_blob(256, 0)
    baseline = float(still.fields.sum())
    masses = [
        float(tank._steward(still, step_activity=0.0).fields.sum()) for _ in range(4)
    ]
    assert any(mass > baseline for mass in masses), masses


def test_lively_world_is_left_alone() -> None:
    """Healthy activity must never trigger an intervention."""

    tank = LivingTank(_config(256, inactivity_window_steps=3))
    still = _drifting_blob(256, 0)
    baseline = float(still.fields.sum())
    for _ in range(12):
        result = tank._steward(still, step_activity=1.0e-2)
        assert float(result.fields.sum()) == pytest.approx(baseline)
