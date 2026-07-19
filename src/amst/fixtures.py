"""Deterministic Tier-0 smoke fixtures."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .hashing import array_sha256
from .schema import PropertyStatus, Trajectory

GRID_SIZE = 64
STEPS = 128
SAMPLE_STEPS = (0, 18, 36, 54, 72, 90, 108, 127)
INTERVENTION_STEP = 64
FIXTURE_VERSION = "smoke-fixtures-v0.1"

NO_EVOLUTION_LABELS: dict[str, PropertyStatus] = {
    "R": "absent",
    "H": "absent",
    "M": "absent",
    "S": "absent",
    "A": "absent",
    "N": "absent",
    "E": "absent",
}


def _base_pattern() -> np.ndarray:
    pattern = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.uint8)
    pattern[27:35, 28:36] = 1
    pattern[24:27, 31:33] = 1
    pattern[35:38, 31:33] = 1
    return pattern


def _moving_states() -> np.ndarray:
    base = _base_pattern()
    return np.stack(
        [np.roll(base, shift=(step // 2, step), axis=(0, 1)) for step in range(STEPS)]
    )


def _static_states() -> np.ndarray:
    return np.repeat(_base_pattern()[None, ...], STEPS, axis=0)


def _rule_switch_states() -> np.ndarray:
    states = _moving_states()
    for step in range(INTERVENTION_STEP, STEPS):
        survival = max(0, STEPS - 1 - step)
        threshold = survival / (STEPS - 1 - INTERVENTION_STEP)
        mask = (
            (np.indices((GRID_SIZE, GRID_SIZE)).sum(axis=0) * 17 + step) % 101
        ) / 100
        states[step] = states[step] * (mask < threshold)
    states[-1] = 0
    return states


def _noise_states(seed: int) -> np.ndarray:
    generator = np.random.default_rng(seed)
    return generator.integers(0, 2, size=(STEPS, GRID_SIZE, GRID_SIZE), dtype=np.uint8)


def _fixed_palette(step: int) -> tuple[np.ndarray, np.ndarray]:
    del step
    return np.array([3, 8, 14], dtype=np.uint8), np.array(
        [60, 224, 130], dtype=np.uint8
    )


def _cycling_palette(step: int) -> tuple[np.ndarray, np.ndarray]:
    phase = 2.0 * np.pi * step / 29.0
    foreground = (
        np.array(
            [
                128 + 127 * np.sin(phase),
                128 + 127 * np.sin(phase + 2.0 * np.pi / 3.0),
                128 + 127 * np.sin(phase + 4.0 * np.pi / 3.0),
            ]
        )
        .clip(0, 255)
        .astype(np.uint8)
    )
    return np.array([3, 8, 14], dtype=np.uint8), foreground


def _render(
    states: np.ndarray,
    palette: Callable[[int], tuple[np.ndarray, np.ndarray]],
) -> np.ndarray:
    frames: list[np.ndarray] = []
    for step in SAMPLE_STEPS:
        background, foreground = palette(step)
        frame = np.where(states[step, ..., None] > 0, foreground, background)
        frames.append(frame.astype(np.uint8, copy=False))
    return np.stack(frames)


def _trajectory(
    *,
    fixture_id: str,
    condition_id: str,
    seed: int,
    states: np.ndarray,
    palette: Callable[[int], tuple[np.ndarray, np.ndarray]],
    renderer_id: str,
    extra_metadata: dict[str, object] | None = None,
) -> Trajectory:
    frames = _render(states, palette)
    metadata: dict[str, object] = {
        "fixture_version": FIXTURE_VERSION,
        "generator": fixture_id,
        "renderer_id": renderer_id,
        "grid_size": GRID_SIZE,
        "steps": STEPS,
        "known_by": "construction",
    }
    metadata.update(extra_metadata or {})
    run_id = f"{fixture_id}-{condition_id}-{seed}-{array_sha256(states)[:12]}"
    return Trajectory(
        run_id=run_id,
        fixture_id=fixture_id,
        condition_id=condition_id,
        seed=seed,
        states=states,
        frames=frames,
        sample_steps=SAMPLE_STEPS,
        labels=NO_EVOLUTION_LABELS,
        metadata=metadata,
    )


def build_smoke_fixtures(seed: int = 20260719) -> tuple[Trajectory, ...]:
    """Return all smoke fixtures in a stable, declared order."""

    motion = _moving_states()
    return (
        _trajectory(
            fixture_id="smoke_static",
            condition_id="static",
            seed=seed,
            states=_static_states(),
            palette=_fixed_palette,
            renderer_id="fixed-green-v1",
        ),
        _trajectory(
            fixture_id="smoke_motion",
            condition_id="fixed_motion",
            seed=seed,
            states=motion,
            palette=_fixed_palette,
            renderer_id="fixed-green-v1",
        ),
        _trajectory(
            fixture_id="smoke_palette_cycle",
            condition_id="temporal_palette_cycle",
            seed=seed,
            states=motion,
            palette=_cycling_palette,
            renderer_id="palette-cycle-v1",
            extra_metadata={"paired_raw_state_fixture": "smoke_motion"},
        ),
        _trajectory(
            fixture_id="smoke_rule_switch",
            condition_id="extinction_at_64",
            seed=seed,
            states=_rule_switch_states(),
            palette=_fixed_palette,
            renderer_id="fixed-green-v1",
            extra_metadata={
                "paired_warmup_fixture": "smoke_motion",
                "intervention": "survival_disabled",
                "intervention_step": INTERVENTION_STEP,
            },
        ),
        _trajectory(
            fixture_id="smoke_noise",
            condition_id="independent_seeded_noise",
            seed=seed,
            states=_noise_states(seed),
            palette=_fixed_palette,
            renderer_id="fixed-green-v1",
        ),
    )
