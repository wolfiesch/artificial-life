"""A tank must survive its own process, or there is nothing to check in on.

Before this, `state_dir` held only the event journal. Matter, the heritable
packet, the step counter, the world's identity and its age lived in memory, so
a deploy or a crash silently replaced a long-running world with a fresh one
reporting DAY 0.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from alien_garden.tank.persistence import SNAPSHOT_NAME
from alien_garden.tank.world import LivingTank, TankConfig


def _config(directory: Path, **overrides: object) -> TankConfig:
    settings: dict[str, object] = {
        "height": 64,
        "width": 64,
        "channels": 2,
        "kernel_radius": 13,
        "case_name": "reference_world.json",
        "season_depth": 0.0,
        "patch_count": 1,
        "patch_size": 24,
        "state_dir": directory,
        "heritable_traits": True,
    }
    settings.update(overrides)
    return TankConfig(**settings)  # type: ignore[arg-type]


def _advance(tank: LivingTank, steps: int) -> None:
    state = tank._state
    for _ in range(steps):
        if tank._traits is not None:
            state = tank._traits.advance(tank._engine, state)
        else:
            state = tank._engine.step(state)
    tank._state = state


def test_a_restart_resumes_the_same_world(tmp_path: Path) -> None:
    first = LivingTank(_config(tmp_path))
    _advance(first, 40)
    saved_step = first._state.step
    saved_matter = first._state.fields.copy()
    saved_world = first.world_id
    saved_birth = first.born_at
    first.save()

    second = LivingTank(_config(tmp_path))
    assert second.resumed_from_step == saved_step
    assert second._state.step == saved_step
    assert second.world_id == saved_world
    assert second.born_at == saved_birth
    np.testing.assert_array_equal(second._state.fields, saved_matter)


def test_a_restart_keeps_the_evolved_trait(tmp_path: Path) -> None:
    """Resuming genetically pristine would erase the measured drift."""

    first = LivingTank(_config(tmp_path))
    assert first._traits is not None
    _advance(first, 40)
    generator = np.random.default_rng(3)
    spread = generator.uniform(0.4, 1.0, size=first._traits.parameters.numerators.shape)
    first._traits.parameters = type(first._traits.parameters)(
        step=first._state.step,
        matter_sha256=first._state.state_sha256,
        numerators=(spread * first._traits.parameters.numerators).astype(np.float32),
        specification_sha256=first._traits.parameters.specification_sha256,
    )
    before = first._traits.summary(first._state)
    first.save()

    second = LivingTank(_config(tmp_path))
    assert second._traits is not None
    after = second._traits.summary(second._state)
    assert after.mean == pytest.approx(before.mean, rel=1e-4)
    assert after.variance == pytest.approx(before.variance, rel=1e-3)
    assert after.variance > 0.0


def test_a_world_of_a_different_shape_is_refused(tmp_path: Path) -> None:
    """Restoring 64x64 matter into a 96x96 tank is not a resumable world."""

    first = LivingTank(_config(tmp_path))
    _advance(first, 20)
    first.save()

    second = LivingTank(_config(tmp_path, height=96, width=96))
    assert second.resumed_from_step is None
    assert second._state.step == 0


def test_resume_can_be_turned_off(tmp_path: Path) -> None:
    first = LivingTank(_config(tmp_path))
    _advance(first, 20)
    first.save()

    second = LivingTank(_config(tmp_path, resume=False))
    assert second.resumed_from_step is None


def test_an_empty_directory_starts_a_new_world(tmp_path: Path) -> None:
    tank = LivingTank(_config(tmp_path))
    assert tank.resumed_from_step is None
    assert not (tmp_path / SNAPSHOT_NAME).exists()


def test_a_damaged_snapshot_does_not_stop_the_tank(tmp_path: Path) -> None:
    """A truncated write must cost the history, never the tank."""

    first = LivingTank(_config(tmp_path))
    _advance(first, 20)
    first.save()
    (tmp_path / SNAPSHOT_NAME).write_bytes(b"not an npz archive")

    second = LivingTank(_config(tmp_path))
    assert second.resumed_from_step is None
    assert second._state.step == 0


def test_writing_is_atomic(tmp_path: Path) -> None:
    """No partial file may be left where a reader would find it."""

    tank = LivingTank(_config(tmp_path))
    _advance(tank, 20)
    tank.save()
    leftovers = [p.name for p in tmp_path.iterdir() if p.name.endswith(".writing")]
    assert leftovers == []


def test_names_survive_a_restart(tmp_path: Path) -> None:
    """Creatures keep the names a viewer last saw them under."""

    first = LivingTank(_config(tmp_path))
    _advance(first, 40)
    first._observe_inhabitants(first._state)
    before = {item.name for item in first._inhabitants.inhabitants}
    first.save()
    if not before:
        pytest.skip("fixture produced no named inhabitants to carry over")

    second = LivingTank(_config(tmp_path))
    after = {item.name for item in second._inhabitants.inhabitants}
    assert after == before
