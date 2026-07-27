"""A behaviour grid that keeps diverse movers rather than one best mover.

The previous archive scored a single composite and kept the top N, which
collapses toward whatever the objective happens to favour. Here the behaviour
space is binned on travel and straightness, and each cell keeps its own best
occupant. Filling cells is the goal, so a slow wanderer and a fast straight
glider both survive instead of competing.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .genome import Genome
from .motion import MotionDescriptor

TRAVEL_EDGES: tuple[float, ...] = (0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0)
STRAIGHTNESS_EDGES: tuple[float, ...] = (0.25, 0.5, 0.7, 0.85, 0.95)


def behaviour_cell(descriptor: MotionDescriptor) -> tuple[int, int]:
    """Return the discrete behaviour bin for one candidate."""

    travel = int(np.searchsorted(TRAVEL_EDGES, descriptor.path_cells, side="right"))
    straight = int(
        np.searchsorted(STRAIGHTNESS_EDGES, descriptor.straightness, side="right")
    )
    return travel, straight


@dataclass(frozen=True, slots=True)
class Occupant:
    """One retained candidate and the evidence that earned its cell."""

    genome: Genome
    descriptor: MotionDescriptor
    score: float
    seed: int
    generation: int
    horizon: int

    def to_dict(self) -> dict[str, object]:
        return {
            "genome": self.genome.to_dict(),
            "score": self.score,
            "seed": self.seed,
            "generation": self.generation,
            "horizon": self.horizon,
            "motion": {
                "path_cells": self.descriptor.path_cells,
                "net_cells": self.descriptor.net_cells,
                "straightness": self.descriptor.straightness,
                "occupied_fraction": self.descriptor.occupied_fraction,
                "density_contrast": self.descriptor.density_contrast,
                "mass_ratio": self.descriptor.mass_ratio,
                "component_count": self.descriptor.component_count,
            },
        }


@dataclass
class BehaviourArchive:
    """Best-per-cell archive over the travel and straightness grid."""

    cells: dict[tuple[int, int], Occupant] = field(default_factory=dict)
    considered: int = 0
    survived: int = 0

    def consider(self, occupant: Occupant) -> bool:
        """Insert the occupant if its cell is empty or it beats the resident."""

        self.considered += 1
        if not occupant.descriptor.alive or occupant.score <= 0.0:
            return False
        self.survived += 1
        key = behaviour_cell(occupant.descriptor)
        resident = self.cells.get(key)
        if resident is None or occupant.score > resident.score:
            self.cells[key] = occupant
            return True
        return False

    def parents(
        self, generator: np.random.Generator, count: int
    ) -> list[Occupant]:
        """Sample parents, biased toward cells that already travel."""

        occupants = list(self.cells.values())
        if not occupants:
            return []
        weights = np.array(
            [1.0 + occupant.descriptor.path_cells for occupant in occupants],
            dtype=np.float64,
        )
        weights /= weights.sum()
        picks = generator.choice(len(occupants), size=count, p=weights)
        return [occupants[int(index)] for index in picks]

    def best(self, limit: int = 10) -> list[Occupant]:
        return sorted(
            self.cells.values(),
            key=lambda occupant: occupant.descriptor.path_cells,
            reverse=True,
        )[:limit]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": "alien-garden-behaviour-archive-v0",
            "considered": self.considered,
            "survived": self.survived,
            "travel_edges": list(TRAVEL_EDGES),
            "straightness_edges": list(STRAIGHTNESS_EDGES),
            "cells": [
                {"cell": list(key), **occupant.to_dict()}
                for key, occupant in sorted(self.cells.items())
            ],
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True))


__all__ = [
    "BehaviourArchive",
    "Occupant",
    "STRAIGHTNESS_EDGES",
    "TRAVEL_EDGES",
    "behaviour_cell",
]
