"""Validated world-level configuration for future Flow-Lenia engines."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FlowLeniaConfig:
    """Numerical world bounds shared by reference and optimized backends."""

    height: int = 128
    width: int = 128
    channels: int = 2
    time_step: float = 0.2
    kernel_radius: int = 13
    seed: int = 101

    def __post_init__(self) -> None:
        if not 32 <= self.height <= 4096 or not 32 <= self.width <= 4096:
            raise ValueError("world dimensions must be between 32 and 4096")
        if not 1 <= self.channels <= 16:
            raise ValueError("channels must be between 1 and 16")
        if not 0 < self.time_step <= 1:
            raise ValueError("time_step must be greater than 0 and at most 1")
        if not 1 <= self.kernel_radius < min(self.height, self.width) // 2:
            raise ValueError("kernel_radius must fit inside half the world")
        if self.seed < 0:
            raise ValueError("seed must be non-negative")
