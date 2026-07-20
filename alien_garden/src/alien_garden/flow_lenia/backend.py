"""Shared interface implemented by every Flow-Lenia simulation backend."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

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

    def run(self, initial: WorldState, steps: int) -> tuple[WorldState, ...]:
        """Return the initial state and every requested simulation step."""
        ...
