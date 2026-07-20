"""Readable deterministic NumPy reference engine for Flow-Lenia."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from alien_garden.contracts import WorldState

from .config import FlowLeniaConfig
from .kernels import KernelSpec, gaussian_growth, periodic_convolution, radial_kernel
from .transport import periodic_sobel, reintegrate


@dataclass(frozen=True, slots=True)
class FlowLeniaRule:
    """A complete, fixed set of update-rule parameters for one world."""

    kernels: tuple[KernelSpec, ...]
    concentration_threshold: float = 1.0
    concentration_power: float = 2.0
    temperature: float = 0.65

    def __post_init__(self) -> None:
        object.__setattr__(self, "kernels", tuple(self.kernels))
        if not self.kernels:
            raise ValueError("a rule must contain at least one kernel")
        if (
            not math.isfinite(self.concentration_threshold)
            or self.concentration_threshold <= 0
        ):
            raise ValueError("concentration_threshold must be positive")
        if not math.isfinite(self.concentration_power) or self.concentration_power <= 0:
            raise ValueError("concentration_power must be positive")
        if not math.isfinite(self.temperature) or self.temperature <= 0:
            raise ValueError("temperature must be positive")


class ReferenceFlowLenia:
    """Source-of-truth engine that favors inspectability over speed."""

    backend_name = "numpy_reference"

    def __init__(self, config: FlowLeniaConfig, rule: FlowLeniaRule) -> None:
        self.config = config
        self.rule = rule
        for spec in rule.kernels:
            if max(spec.source_channel, spec.target_channel) >= config.channels:
                raise ValueError("kernel channel falls outside the configured world")
        self._kernel_ffts = tuple(
            np.fft.fft2(
                radial_kernel(
                    config.height,
                    config.width,
                    max_radius=config.kernel_radius,
                    spec=spec,
                )
            )
            for spec in rule.kernels
        )

    def affinity(self, fields: np.ndarray) -> np.ndarray:
        """Compute the per-channel landscape that drives matter movement."""

        values = self._validated_fields(fields)
        affinity = np.zeros_like(values, dtype=np.float64)
        for spec, kernel_fft in zip(self.rule.kernels, self._kernel_ffts, strict=True):
            neighborhood = periodic_convolution(values[spec.source_channel], kernel_fft)
            affinity[spec.target_channel] += spec.growth_weight * gaussian_growth(
                neighborhood,
                center=spec.growth_center,
                width=spec.growth_width,
            )
        return affinity

    def flow(
        self, fields: np.ndarray, affinity: np.ndarray | None = None
    ) -> np.ndarray:
        """Combine attraction and crowding pressure into a velocity field."""

        values = self._validated_fields(fields)
        if affinity is None:
            affinity_values = self.affinity(values)
        else:
            affinity_values = np.asarray(affinity, dtype=np.float64)
            if (
                affinity_values.shape != values.shape
                or not np.isfinite(affinity_values).all()
            ):
                raise ValueError("affinity must be finite and match fields")

        total_matter = values.sum(axis=0)
        alpha = np.clip(
            (total_matter / self.rule.concentration_threshold)
            ** self.rule.concentration_power,
            0.0,
            1.0,
        )
        crowding_y, crowding_x = periodic_sobel(total_matter)
        velocity = np.empty(
            (self.config.channels, 2, self.config.height, self.config.width),
            dtype=np.float64,
        )
        for channel in range(self.config.channels):
            affinity_y, affinity_x = periodic_sobel(affinity_values[channel])
            velocity[channel, 0] = (1.0 - alpha) * affinity_y - alpha * crowding_y
            velocity[channel, 1] = (1.0 - alpha) * affinity_x - alpha * crowding_x
        return velocity

    def step(self, state: WorldState) -> WorldState:
        """Advance one deterministic step."""

        next_state, _ = self.advance(state)
        return next_state

    def advance(self, state: WorldState) -> tuple[WorldState, np.ndarray]:
        """Advance matter and return the exact velocity used for transport."""

        values = self._validated_fields(state.fields)
        affinity = self.affinity(values)
        velocity = self.flow(values, affinity)
        next_fields = self.transport(values, velocity)
        return WorldState(step=state.step + 1, fields=next_fields), velocity

    def transport(self, fields: np.ndarray, velocity: np.ndarray) -> np.ndarray:
        """Move a matter-shaped extensive field through the declared flow."""

        values = self._validated_fields(fields)
        return reintegrate(
            values,
            velocity,
            time_step=self.config.time_step,
            temperature=self.rule.temperature,
        )

    def run(self, initial: WorldState, steps: int) -> tuple[WorldState, ...]:
        """Return the initial state followed by every requested simulation step."""

        if steps < 0:
            raise ValueError("steps must be non-negative")
        trajectory = [initial]
        for _ in range(steps):
            trajectory.append(self.step(trajectory[-1]))
        return tuple(trajectory)

    def _validated_fields(self, fields: np.ndarray) -> np.ndarray:
        values = np.asarray(fields, dtype=np.float64)
        expected_shape = (
            self.config.channels,
            self.config.height,
            self.config.width,
        )
        if values.shape != expected_shape:
            raise ValueError(f"fields must have shape {expected_shape}")
        if not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError("fields must contain finite non-negative values")
        return values


def seeded_patch_state(
    config: FlowLeniaConfig,
    *,
    patch_size: int = 40,
    amplitude: float = 1.0,
) -> WorldState:
    """Create the centered random patch used by the paper's search experiments."""

    if not 1 <= patch_size <= min(config.height, config.width):
        raise ValueError("patch_size must fit inside the world")
    if not math.isfinite(amplitude) or amplitude <= 0:
        raise ValueError("amplitude must be positive")
    random = np.random.default_rng(config.seed)
    fields = np.zeros((config.channels, config.height, config.width), dtype=np.float32)
    top = (config.height - patch_size) // 2
    left = (config.width - patch_size) // 2
    fields[:, top : top + patch_size, left : left + patch_size] = random.uniform(
        0.0,
        amplitude,
        size=(config.channels, patch_size, patch_size),
    )
    return WorldState(step=0, fields=fields)
