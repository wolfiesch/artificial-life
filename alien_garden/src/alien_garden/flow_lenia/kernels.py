"""Radial sensing kernels and growth mappings from the Flow-Lenia paper."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class KernelSpec:
    """One sensing-kernel and growth-function pair.

    A kernel reads ``source_channel`` and contributes an affinity signal to
    ``target_channel``. Ring positions and widths are expressed as fractions
    of this kernel's radius.
    """

    source_channel: int
    target_channel: int
    radius_scale: float
    ring_centers: tuple[float, ...]
    ring_weights: tuple[float, ...]
    ring_widths: tuple[float, ...]
    growth_center: float
    growth_width: float
    growth_weight: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "ring_centers", tuple(self.ring_centers))
        object.__setattr__(self, "ring_weights", tuple(self.ring_weights))
        object.__setattr__(self, "ring_widths", tuple(self.ring_widths))
        if self.source_channel < 0 or self.target_channel < 0:
            raise ValueError("kernel channels must be non-negative")
        if not 0 < self.radius_scale <= 1:
            raise ValueError("radius_scale must be greater than 0 and at most 1")
        ring_count = len(self.ring_centers)
        if ring_count == 0:
            raise ValueError("a kernel must contain at least one ring")
        if len(self.ring_weights) != ring_count or len(self.ring_widths) != ring_count:
            raise ValueError("ring parameter tuples must have equal lengths")
        if any(not 0 <= center <= 1 for center in self.ring_centers):
            raise ValueError("ring centers must be between 0 and 1")
        if any(not math.isfinite(weight) or weight < 0 for weight in self.ring_weights):
            raise ValueError("ring weights must be non-negative")
        if not any(weight > 0 for weight in self.ring_weights):
            raise ValueError("at least one ring weight must be positive")
        if any(not math.isfinite(width) or width <= 0 for width in self.ring_widths):
            raise ValueError("ring widths must be positive")
        if not math.isfinite(self.growth_center):
            raise ValueError("growth_center must be finite")
        if not math.isfinite(self.growth_width) or self.growth_width <= 0:
            raise ValueError("growth_width must be positive")
        if not math.isfinite(self.growth_weight) or self.growth_weight < 0:
            raise ValueError("growth_weight must be non-negative")


def gaussian_growth(
    neighborhood: np.ndarray, *, center: float, width: float
) -> np.ndarray:
    """Map sensed neighborhood values to affinity in the range [-1, 1]."""

    if not math.isfinite(center):
        raise ValueError("center must be finite")
    if not math.isfinite(width) or width <= 0:
        raise ValueError("width must be positive")
    values = np.asarray(neighborhood, dtype=np.float64)
    return 2.0 * np.exp(-((values - center) ** 2) / (2.0 * width**2)) - 1.0


def radial_kernel(
    height: int, width: int, *, max_radius: int, spec: KernelSpec
) -> np.ndarray:
    """Build a normalized periodic kernel with its center at array index [0, 0]."""

    if height < 1 or width < 1:
        raise ValueError("kernel dimensions must be positive")
    if not 1 <= max_radius < min(height, width) / 2:
        raise ValueError("max_radius must fit inside half the kernel grid")

    y = np.fft.fftfreq(height) * height
    x = np.fft.fftfreq(width) * width
    distance = np.hypot(y[:, None], x[None, :])
    radius = spec.radius_scale * max_radius
    normalized_distance = distance / radius

    values = np.zeros((height, width), dtype=np.float64)
    for center, weight, ring_width in zip(
        spec.ring_centers,
        spec.ring_weights,
        spec.ring_widths,
        strict=True,
    ):
        values += weight * np.exp(
            -((normalized_distance - center) ** 2) / (2.0 * ring_width**2)
        )

    values[distance > radius] = 0.0
    total = float(values.sum())
    if not np.isfinite(total) or total <= 0:
        raise ValueError("kernel parameters produced no finite support")
    values /= total
    values.setflags(write=False)
    return values


def periodic_convolution(field: np.ndarray, kernel_fft: np.ndarray) -> np.ndarray:
    """Convolve a 2D field with a pre-transformed periodic kernel."""

    values = np.asarray(field, dtype=np.float64)
    if values.ndim != 2 or kernel_fft.shape != values.shape:
        raise ValueError("field and transformed kernel must have matching 2D shapes")
    return np.fft.ifft2(np.fft.fft2(values) * kernel_fft).real
