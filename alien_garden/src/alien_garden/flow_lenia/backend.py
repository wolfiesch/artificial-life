"""Shared interface implemented by every Flow-Lenia simulation backend."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np

from alien_garden.contracts import WorldState

from .config import FlowLeniaConfig
from .reference import FlowLeniaRule


@runtime_checkable
class FlowLeniaBackend(Protocol):
    """Minimum behavior needed to run and compare simulation engines."""

    backend_name: str
    config: FlowLeniaConfig
    rule: FlowLeniaRule

    def step(self, state: WorldState) -> WorldState:
        """Advance a world by one simulation step."""
        ...

    def advance(self, state: WorldState) -> tuple[WorldState, np.ndarray]:
        """Advance a world and expose its exact transport velocity."""
        ...

    def transport(self, fields: np.ndarray, velocity: np.ndarray) -> np.ndarray:
        """Move a matter-shaped extensive field through the same flow."""
        ...

    def run(self, initial: WorldState, steps: int) -> tuple[WorldState, ...]:
        """Return the initial state and every requested simulation step."""
        ...
