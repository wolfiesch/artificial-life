"""Turn searched genomes into tank stock.

The search produces a behaviour archive. The tank needs a world. This converts
selected archive occupants into a runnable multi-species world where several
confirmed movers share one torus, each seeded at its own location.

Multi-species matters for the tank specifically: a single glider on an empty
field is a screensaver, while several that drift into each other produce the
collisions, merges, and divisions the field journal reports.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule

from .genome import Genome


@dataclass(frozen=True, slots=True)
class StockEntry:
    """One searched creature and where it enters the tank."""

    genome: Genome
    center: tuple[float, float]
    path_cells: float
    straightness: float
    # The world seed the body was confirmed under. Multi-attractor stock needs
    # it: which basin a seed falls into is the whole point of the entry, and
    # redrawing the patch risks landing in a neighbouring one. Absent in
    # `alien-garden-tank-stock-v0` files written before this field existed, in
    # which case `stocked_state` keeps its original offset-from-caller
    # behaviour.
    seed: int | None = None
    form: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "genome": self.genome.to_dict(),
            "center": list(self.center),
            "path_cells": self.path_cells,
            "straightness": self.straightness,
            "seed": self.seed,
            "form": self.form,
        }


def load_archive(path: Path) -> list[dict]:
    """Read a behaviour archive written by the expedition."""

    payload = json.loads(path.read_text())
    if payload.get("schema") != "alien-garden-behaviour-archive-v0":
        raise ValueError("unsupported behaviour archive schema")
    return list(payload["cells"])


def select_stock(
    cells: list[dict],
    *,
    count: int = 5,
    minimum_path_cells: float = 1.0,
    minimum_straightness: float = 0.5,
    maximum_components: int = 3,
) -> list[StockEntry]:
    """Replicate one confirmed mover into several placements.

    Flow-Lenia applies a single rule to the whole world, so different genomes
    cannot keep their own physics on one torus. Seeding five genomes' bodies and
    running them under one genome's rule was tried and it froze the tank within
    a few thousand steps: the foreign bodies are not solutions of that rule and
    they collapse into its attractor.

    So the tank stocks **one** searched creature, placed several times with
    rotated seed asymmetry. The rule stays exactly the one that was confirmed to
    travel, every copy is a genuine solution of it, and the varied asymmetry
    angles send them in different directions so they meet.

    The fastest occupant is often a pattern coming apart, so a component ceiling
    is applied before ranking.
    """

    qualified = [
        cell
        for cell in cells
        if cell["motion"]["path_cells"] >= minimum_path_cells
        and cell["motion"]["straightness"] >= minimum_straightness
        and 1 <= cell["motion"]["component_count"] <= maximum_components
    ]
    if not qualified:
        return []
    qualified.sort(key=lambda cell: cell["motion"]["path_cells"], reverse=True)
    best = qualified[0]
    genome = Genome.from_dict(best["genome"])

    golden = 0.5 * (1.0 + math.sqrt(5.0))
    entries = []
    for index in range(count):
        radius = 0.32 * math.sqrt((index + 0.5) / max(1, count))
        angle = 2.0 * math.pi * index / golden
        entries.append(
            StockEntry(
                genome=replace(
                    genome,
                    asymmetry_angle=float(
                        (genome.asymmetry_angle + 2.0 * math.pi * index / count)
                        % (2.0 * math.pi)
                    ),
                ),
                center=(
                    float((0.5 + radius * math.sin(angle)) % 1.0),
                    float((0.5 + radius * math.cos(angle)) % 1.0),
                ),
                path_cells=float(best["motion"]["path_cells"]),
                straightness=float(best["motion"]["straightness"]),
            )
        )
    return entries


def load_attractor_archive(path: Path) -> list[dict]:
    """Read a rule archive written by the multi-attractor search."""

    payload = json.loads(path.read_text())
    if payload.get("schema") != "alien-garden-attractor-archive-v0":
        raise ValueError("unsupported attractor archive schema")
    return list(payload["cells"])


def select_form_stock(
    cells: list[dict],
    config: FlowLeniaConfig,
    *,
    count: int = 4,
    minimum_persistence: float = 0.60,
    measure_steps: int = 768,
) -> list[StockEntry]:
    """Stock several *different* creatures that share one rule.

    `select_stock` above replicates a single confirmed mover, because bodies
    from different genomes are not solutions of whichever rule ends up
    governing the torus and collapse into its attractor. That is the right
    answer when the rule holds one creature, and it is the reason every body in
    the tank is currently the same body.

    The multi-attractor search removes the premise: it retains rules under which
    several initial conditions settle into shapes that are distinct by the
    rotation-invariant measure in `forms.py`. All of those bodies *are*
    solutions of the one retained rule, so they can share a torus.

    One representative per cluster is taken, most persistent first, and each
    entry carries the exact probe seeding and world seed it was confirmed under.
    Travel is then measured per representative rather than inherited, so the
    stock file states what each body actually does instead of repeating a
    number from a different run.
    """

    if count < 1:
        raise ValueError("count must be positive")

    qualified = [
        cell
        for cell in cells
        if cell["attractors"]["distinct_forms"] >= 2
        and cell["attractors"]["persistence"] >= minimum_persistence
    ]
    if not qualified:
        return []
    best = max(
        qualified,
        key=lambda cell: (
            cell["attractors"]["distinct_forms"],
            cell["attractors"]["score"],
        ),
    )
    genome = Genome.from_dict(best["genome"])

    by_cluster: dict[int, dict] = {}
    for probe in best["attractors"]["probes"]:
        cluster = int(probe["cluster"])
        if cluster < 0:
            continue
        resident = by_cluster.get(cluster)
        if resident is None or probe["persistence"] > resident["persistence"]:
            by_cluster[cluster] = probe
    representatives = sorted(
        by_cluster.values(), key=lambda probe: probe["persistence"], reverse=True
    )[:count]
    if len(representatives) < 2:
        return []

    golden = 0.5 * (1.0 + math.sqrt(5.0))
    entries = []
    for index, probe in enumerate(representatives):
        seeded = replace(
            genome,
            patch_size=int(probe["patch_size"]),
            amplitude=float(probe["amplitude"]),
            asymmetry=float(probe["asymmetry"]),
            asymmetry_angle=float(probe["asymmetry_angle"]),
        )
        seed = int(probe["seed"])
        motion = _measure_travel(seeded, config, seed, measure_steps)
        radius = 0.32 * math.sqrt((index + 0.5) / max(1, len(representatives)))
        angle = 2.0 * math.pi * index / golden
        entries.append(
            StockEntry(
                genome=seeded,
                center=(
                    float((0.5 + radius * math.sin(angle)) % 1.0),
                    float((0.5 + radius * math.cos(angle)) % 1.0),
                ),
                path_cells=motion[0],
                straightness=motion[1],
                seed=seed,
                form=str(probe["label"]),
            )
        )
    return entries


def _measure_travel(
    genome: Genome,
    config: FlowLeniaConfig,
    seed: int,
    steps: int,
) -> tuple[float, float]:
    """Return measured travel and straightness for one stocked body.

    The search engine is imported here rather than at module scope because
    `tank/world.py` imports this module to read a stock file and has no use for
    it.
    """

    from .fast_engine import FastFlowLenia
    from .motion import describe_motion

    engine = FastFlowLenia(config=config, rule=genome.rule)
    state = genome.seeded_state(config, seed)
    samples = [state]
    for index in range(steps):
        state = engine.step(state)
        if (index + 1) % 32 == 0:
            samples.append(state)
    run_id = hashlib.sha256(
        repr(genome.to_dict()).encode("utf-8") + str(seed).encode("utf-8")
    ).hexdigest()
    try:
        descriptor = describe_motion(tuple(samples), run_id=run_id)
    except (FloatingPointError, OverflowError, ValueError):
        return 0.0, 0.0
    return descriptor.path_cells, descriptor.straightness


def stock_rule(entries: list[StockEntry]) -> FlowLeniaRule:
    """Return the single confirmed rule every copy in the tank obeys."""

    if not entries:
        raise ValueError("stock must contain at least one entry")
    return entries[0].genome.rule


def stocked_state(
    entries: list[StockEntry], config: FlowLeniaConfig, seed: int
) -> WorldState:
    """Seed every stock entry into one shared world at its own location."""

    fields = np.zeros(
        (config.channels, config.height, config.width), dtype=np.float32
    )
    channel_index = np.arange(config.channels)
    for index, entry in enumerate(entries):
        patch = entry.genome.seeded_state(
            config, entry.seed if entry.seed is not None else seed + index
        ).fields
        size = min(entry.genome.patch_size, config.height, config.width)
        top = config.height // 2 - size // 2
        left = config.width // 2 - size // 2
        block = patch[:, top : top + size, left : left + size]
        target_y = int(entry.center[0] * config.height) - size // 2
        target_x = int(entry.center[1] * config.width) - size // 2
        rows = np.arange(target_y, target_y + size) % config.height
        columns = np.arange(target_x, target_x + size) % config.width
        fields[np.ix_(channel_index, rows, columns)] += block
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def recommended_size(count: int, confirm_height: int, confirm_width: int) -> int:
    """Return the square world size that preserves the confirmed matter density.

    Flow-Lenia conserves mass, so N copies of a creature carry N times the mass
    the genome was confirmed with. Dropping them into a world the size of the
    confirm world multiplies density by N, and the creature that behaved itself
    alone instead grows into a space-filling labyrinth. Observed directly: five
    copies at 128x128 filled the torus edge to edge within a few thousand steps.

    Scaling the world area by the copy count keeps density at the value the
    search actually confirmed.
    """

    if count < 1:
        raise ValueError("count must be positive")
    target_area = count * confirm_height * confirm_width
    return max(32, int(round(math.sqrt(target_area) / 16.0) * 16))


def write_stock(entries: list[StockEntry], path: Path) -> None:
    """Persist a stock list the tank can load."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema": "alien-garden-tank-stock-v0",
                "recommended_size": recommended_size(len(entries), 128, 128),
                "entries": [entry.to_dict() for entry in entries],
            },
            indent=2,
            sort_keys=True,
        )
    )


def read_stock(path: Path) -> list[StockEntry]:
    """Load a persisted stock list."""

    payload = json.loads(path.read_text())
    if payload.get("schema") != "alien-garden-tank-stock-v0":
        raise ValueError("unsupported tank stock schema")
    return [
        StockEntry(
            genome=Genome.from_dict(entry["genome"]),
            center=(float(entry["center"][0]), float(entry["center"][1])),
            path_cells=float(entry["path_cells"]),
            straightness=float(entry["straightness"]),
            seed=None if entry.get("seed") is None else int(entry["seed"]),
            form=None if entry.get("form") is None else str(entry["form"]),
        )
        for entry in payload["entries"]
    ]


__all__ = [
    "StockEntry",
    "load_archive",
    "load_attractor_archive",
    "read_stock",
    "recommended_size",
    "select_form_stock",
    "select_stock",
    "stock_rule",
    "stocked_state",
    "write_stock",
]
