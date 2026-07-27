"""Non-stationary environment that keeps a conserved world in motion.

Flow-Lenia conserves mass exactly, so a world with a fixed rule relaxes to a
static attractor and stays there. Measured at 192x192 over 400 steps, every
curated case reached ``mass_ratio`` 1.000 with per-step activity near ``5e-5``:
visually a photograph.

A tank that must stay interesting for weeks therefore needs a non-stationary
environment. This module supplies three mechanisms, all presentation-side and
none of them part of the scientific reference path:

* a slow seasonal cycle over growth parameters, so the attractor itself moves;
* nutrient plumes that add matter at a point rather than uniformly;
* evaporation weighted toward thin haze, which removes matter while sharpening
  contrast instead of flattening it.
"""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule
from alien_garden.reference_case import load_reference_case

CONFIG_ROOT = Path(__file__).resolve().parents[3] / "configs"
DEFAULT_CASE = "giant_modular_world_v0.1.json"

_GROWTH_CENTER_BOUNDS = (0.05, 0.45)
_GROWTH_WIDTH_BOUNDS = (0.02, 0.20)
_TEMPERATURE_BOUNDS = (0.20, 1.40)


def load_tank_rule(case_name: str = DEFAULT_CASE) -> tuple[FlowLeniaRule, int, str]:
    """Return a curated rule, its channel count, and its case identifier.

    Randomly sampled Flow-Lenia rules land in dead or frozen regimes almost
    every time, which is why the project has a discovery search at all. The tank
    starts from parameters that were already searched for and kept.
    """

    candidate = Path(case_name)
    path = candidate if candidate.is_absolute() else CONFIG_ROOT / case_name
    case = load_reference_case(path)
    return case.rule, case.config.channels, case.identifier


def seasoned_rule(base: FlowLeniaRule, phase: float, depth: float) -> FlowLeniaRule:
    """Return the base rule nudged along a slow cyclic environmental phase.

    Each kernel is offset around the cycle so channels drift out of step with
    one another rather than breathing in unison.
    """

    if depth <= 0.0:
        return base
    kernels = []
    for index, spec in enumerate(base.kernels):
        offset = 2.0 * math.pi * index / max(1, len(base.kernels))
        kernels.append(
            replace(
                spec,
                growth_center=_clamp(
                    spec.growth_center * (1.0 + depth * math.sin(phase + offset)),
                    _GROWTH_CENTER_BOUNDS,
                ),
                growth_width=_clamp(
                    spec.growth_width
                    * (1.0 + depth * 0.6 * math.cos(phase + offset)),
                    _GROWTH_WIDTH_BOUNDS,
                ),
            )
        )
    return replace(
        base,
        kernels=tuple(kernels),
        temperature=_clamp(
            base.temperature * (1.0 + depth * 0.5 * math.sin(phase)),
            _TEMPERATURE_BOUNDS,
        ),
    )


def season_phase(step: int, period_steps: int) -> float:
    """Return the cyclic environmental phase in radians for one step."""

    return 2.0 * math.pi * (step % max(1, period_steps)) / max(1, period_steps)


def multi_patch_state(
    config: FlowLeniaConfig,
    seed: int,
    patch_size: int,
    amplitude: float,
    centers: tuple[tuple[float, float], ...],
) -> WorldState:
    """Seed several independent matter patches so the tank starts populated.

    A single central patch produces one blob. Several separated patches produce
    neighbours that can collide, merge, and divide, which is what a tank needs.
    """

    generator = np.random.default_rng(seed)
    fields = np.zeros(
        (config.channels, config.height, config.width), dtype=np.float32
    )
    channel_index = np.arange(config.channels)
    for center_y, center_x in centers:
        top = int(center_y * config.height) - patch_size // 2
        left = int(center_x * config.width) - patch_size // 2
        patch = generator.uniform(
            0.0, amplitude, size=(config.channels, patch_size, patch_size)
        ).astype(np.float32)
        rows = np.arange(top, top + patch_size) % config.height
        columns = np.arange(left, left + patch_size) % config.width
        fields[np.ix_(channel_index, rows, columns)] += patch
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def scatter_centers(
    generator: np.random.Generator, count: int
) -> tuple[tuple[float, float], ...]:
    """Return well-separated normalized seeding centers on the torus."""

    if count <= 1:
        return ((0.5, 0.5),)
    golden = 0.5 * (1.0 + math.sqrt(5.0))
    centers = []
    for index in range(count):
        radius = 0.32 * math.sqrt((index + 0.5) / count)
        angle = 2.0 * math.pi * index / golden
        jitter = generator.uniform(-0.02, 0.02, size=2)
        centers.append(
            (
                float((0.5 + radius * math.sin(angle) + jitter[0]) % 1.0),
                float((0.5 + radius * math.cos(angle) + jitter[1]) % 1.0),
            )
        )
    return tuple(centers)


def nutrient_plume(
    state: WorldState,
    generator: np.random.Generator,
    inflow: float,
    radius_fraction: float,
    channel: int | None = None,
) -> tuple[WorldState, float, float, int]:
    """Add a localized gaussian plume and report where it landed."""

    channels, height, width = state.fields.shape
    target = int(generator.integers(0, channels)) if channel is None else channel
    center_y = float(generator.uniform(0.0, height))
    center_x = float(generator.uniform(0.0, width))
    radius = max(2.0, min(height, width) * radius_fraction)
    rows = np.arange(height, dtype=np.float32)[:, None]
    columns = np.arange(width, dtype=np.float32)[None, :]
    delta_y = np.minimum(np.abs(rows - center_y), height - np.abs(rows - center_y))
    delta_x = np.minimum(
        np.abs(columns - center_x), width - np.abs(columns - center_x)
    )
    plume = np.exp(-(delta_y**2 + delta_x**2) / (2.0 * radius * radius))
    fields = state.fields.copy()
    fields[target] += (plume * inflow).astype(np.float32)
    return (
        WorldState(step=state.step, fields=np.ascontiguousarray(fields)),
        center_x / width,
        center_y / height,
        target,
    )


def evaporate(state: WorldState, drain: float, peak: float) -> WorldState:
    """Remove matter, taking thin haze faster than dense tissue.

    A uniform proportional drain removes contrast along with mass and leaves a
    flat soup. Weighting the drain by how far a cell sits below the current peak
    clears the haze between organisms and keeps their bodies legible.
    """

    if drain <= 0.0:
        return state
    normalized = np.clip(state.fields / max(peak, 1e-6), 0.0, 1.0)
    retention = (1.0 - drain * (1.0 - normalized)).astype(np.float32)
    return WorldState(
        step=state.step,
        fields=np.ascontiguousarray(state.fields * retention),
    )


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return float(min(max(value, low), high))
