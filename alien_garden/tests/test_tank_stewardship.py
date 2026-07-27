"""Stewardship must not be able to fill a tank up and leave it there.

Every long calm used to inject `bloom_density * cells` of new matter regardless
of how much the world already held. Flow-Lenia conserves mass, so nothing took
it back out, and the one removal path sat above the level blooms stopped at and
could never fire. A 288 tank walked that ladder to 0.1425 over 56,000 steps and
arrived with its bodies welded into one mass and nothing left to track.
"""

from __future__ import annotations

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.tank.world import LivingTank, TankConfig


def _tank(**overrides: object) -> LivingTank:
    settings: dict[str, object] = {
        "height": 64,
        "width": 64,
        "channels": 2,
        "kernel_radius": 13,
        "case_name": "reference_world.json",
        "season_depth": 0.0,
        "patch_count": 1,
        "patch_size": 24,
        "inactivity_window_steps": 1,
        "working_density": 0.05,
    }
    settings.update(overrides)
    return LivingTank(TankConfig(**settings))  # type: ignore[arg-type]


def _at_density(tank: LivingTank, density: float) -> WorldState:
    config = tank.config
    cells = config.channels * config.height * config.width
    fields = np.full(
        (config.channels, config.height, config.width),
        np.float32(density),
    )
    state = WorldState(step=1, fields=np.ascontiguousarray(fields))
    assert float(state.fields.sum()) / cells == pytest.approx(density, rel=1e-5)
    return state


def _density(tank: LivingTank, state: WorldState) -> float:
    config = tank.config
    cells = config.channels * config.height * config.width
    return float(np.sum(state.fields, dtype=np.float64)) / cells


def test_a_calm_in_a_full_world_does_not_add_matter() -> None:
    """The ratchet: adding on every calm can only ever fill the tank."""

    tank = _tank()
    state = _at_density(tank, 0.12)
    after = tank._steward(state, step_activity=0.0)
    assert _density(tank, after) < 0.12


def test_repeated_calms_settle_at_the_working_density() -> None:
    """Left calm forever, a tank should sit in its band, not at its ceiling."""

    tank = _tank()
    state = _at_density(tank, 0.14)
    for _ in range(400):
        state = tank._steward(state, step_activity=0.0)
    assert _density(tank, state) == pytest.approx(0.05, abs=0.006)


def test_a_calm_in_a_thin_world_still_feeds_it() -> None:
    """Thinning must not replace feeding; a sparse world still gets a bloom."""

    tank = _tank()
    state = _at_density(tank, 0.01)
    after = tank._steward(state, step_activity=0.0)
    assert _density(tank, after) > 0.01


def test_thinning_preserves_relative_structure() -> None:
    """Scaling takes the same fraction everywhere, so shape is untouched.

    Carving matter out spatially would be stewardship choosing which creatures
    die, which is a far larger claim than keeping a tank in its band.
    """

    tank = _tank()
    generator = np.random.default_rng(7)
    fields = generator.uniform(0.0, 0.4, size=(2, 64, 64)).astype(np.float32)
    fields *= np.float32(0.12 / (fields.sum() / (2 * 64 * 64)))
    state = WorldState(step=1, fields=np.ascontiguousarray(fields))

    after = tank._steward(state, step_activity=0.0)
    before_total = float(state.fields.sum(dtype=np.float64))
    after_total = float(after.fields.sum(dtype=np.float64))
    assert after_total < before_total
    ratio = after.fields.astype(np.float64) / np.maximum(
        state.fields.astype(np.float64), 1e-12
    )
    assert ratio.std() == pytest.approx(0.0, abs=1e-6)


def test_an_active_world_is_left_alone() -> None:
    """Stewardship only intervenes on a calm or outside the bounds."""

    tank = _tank()
    state = _at_density(tank, 0.12)
    after = tank._steward(state, step_activity=1.0)
    assert _density(tank, after) == pytest.approx(0.12, rel=1e-6)


def test_working_density_must_sit_inside_the_bounds() -> None:
    with pytest.raises(ValueError, match="working_density"):
        _tank(working_density=0.4, mass_ceiling_density=0.15)
