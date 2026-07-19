from __future__ import annotations

from amst.fixtures import INTERVENTION_STEP, build_smoke_fixtures


def _fixtures(seed: int = 20260719):
    return {item.fixture_id: item for item in build_smoke_fixtures(seed)}


def test_fixture_set_and_shapes() -> None:
    fixtures = _fixtures()
    assert set(fixtures) == {
        "smoke_static",
        "smoke_motion",
        "smoke_palette_cycle",
        "smoke_rule_switch",
        "smoke_noise",
    }
    for trajectory in fixtures.values():
        assert trajectory.states.shape == (128, 64, 64)
        assert trajectory.frames is not None
        assert trajectory.frames.shape == (8, 64, 64, 3)
        assert set(trajectory.labels.values()) == {"absent"}


def test_palette_cycle_changes_only_rendering() -> None:
    fixtures = _fixtures()
    motion = fixtures["smoke_motion"]
    palette = fixtures["smoke_palette_cycle"]
    assert motion.state_sha256 == palette.state_sha256
    assert motion.frame_sha256 != palette.frame_sha256


def test_rule_switch_preserves_warmup_then_extinguishes() -> None:
    fixtures = _fixtures()
    motion = fixtures["smoke_motion"]
    switched = fixtures["smoke_rule_switch"]
    assert (
        motion.states[:INTERVENTION_STEP] == switched.states[:INTERVENTION_STEP]
    ).all()
    assert switched.states[-1].sum() == 0
    assert motion.states[-1].sum() > 0


def test_noise_is_seed_reproducible() -> None:
    same_a = _fixtures(17)["smoke_noise"]
    same_b = _fixtures(17)["smoke_noise"]
    different = _fixtures(18)["smoke_noise"]
    assert same_a.state_sha256 == same_b.state_sha256
    assert same_a.state_sha256 != different.state_sha256
