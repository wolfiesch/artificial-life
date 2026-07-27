"""Render a rule's probe outcomes as one contact sheet, for eye verification.

The distinctness threshold is calibrated against shapes with known appearance,
but the claim it supports is "a viewer would call these different creatures".
That claim is only checkable by looking. This runs every probe under one rule,
renders each final world, and tiles them with a border colour per cluster.

Read it as a test: tiles sharing a border colour should look like the same
animal, and tiles with different border colours should not.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from alien_garden.capture import render_cinematic_frame
from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.raw_preview import write_rgb_png
from alien_garden.reference_case import load_reference_case
from alien_garden.search.attractors import ProbeDesign, evaluate_rule, run_probe
from alien_garden.search.forms import DEFAULT_THRESHOLD
from alien_garden.search.genome import Genome
from alien_garden.search.motion import periodic_centroid
from alien_garden.search.stock import read_stock

PROJECT = Path(__file__).resolve().parents[1]
CONFIG_ROOT = PROJECT / "configs"

TILE = 384
BORDER = 6
# Distinguishable at a glance without being confused for creature colour.
CLUSTER_COLOURS = (
    (255, 92, 122),
    (96, 214, 255),
    (255, 206, 84),
    (140, 255, 168),
    (198, 140, 255),
    (255, 148, 74),
    (120, 255, 236),
    (240, 240, 240),
)
DEAD_COLOUR = (58, 58, 58)


def _load_rule(arguments: argparse.Namespace, root: Genome) -> tuple[str, Genome]:
    if arguments.attractor_archive is not None:
        payload = json.loads(arguments.attractor_archive.read_text())
        best = max(
            payload["cells"],
            key=lambda cell: (
                cell["attractors"]["score"],
                cell["attractors"]["distinct_forms"],
            ),
        )
        return arguments.attractor_archive.parent.name, Genome.from_dict(
            best["genome"]
        )
    if arguments.stock is not None:
        entries = read_stock(arguments.stock)
        return arguments.stock.stem, entries[0].genome
    return "reference", root


def _framing(fields: np.ndarray) -> tuple[tuple[float, float], float]:
    """Return the torus centre and zoom that make one body fill the tile.

    At zoom 1 a tile shows the whole torus, and the bodies this search produces
    span 11 to 25 cells out of 128. That renders them 30 to 60 pixels wide,
    which is far too coarse to read shape from: an early sheet drawn that way
    was read back as "the same square blob at eight sizes" for outcomes the
    segmenter had measured as one body and as seven. Framing the body is what
    makes the sheet able to answer the question it is for.
    """

    density = np.asarray(fields, dtype=np.float64).sum(axis=0)
    centre = periodic_centroid(density)
    total = float(density.sum())
    if total <= 0.0:
        return (0.5, 0.5), 1.0
    height, width = density.shape
    rows = np.arange(height, dtype=np.float64) / height - centre[0]
    columns = np.arange(width, dtype=np.float64) / width - centre[1]
    rows -= np.round(rows)
    columns -= np.round(columns)
    radius = np.hypot(rows[:, None], columns[None, :])
    order = np.argsort(radius, axis=None)
    weights = density.reshape(-1)[order]
    enclosed = np.cumsum(weights) / total
    extent = float(radius.reshape(-1)[order][int(np.searchsorted(enclosed, 0.98))])
    # The body should occupy roughly the middle 55 percent of the tile. An
    # earlier value of 0.42 filled 84 percent, which left the glow touching the
    # frame and made every outcome read back as "a square slab" regardless of
    # its measured shape.
    return centre, float(min(16.0, max(1.0, 0.28 / max(extent, 1.0e-6))))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument("--attractor-archive", type=Path, default=None)
    parser.add_argument("--stock", type=Path, default=None)
    parser.add_argument("--steps", type=int, default=768)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--columns", type=int, default=4)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()

    case = load_reference_case(CONFIG_ROOT / arguments.case)
    config = FlowLeniaConfig(
        height=case.config.height,
        width=case.config.width,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    root = Genome.from_case(case)
    name, genome = _load_rule(arguments, root)
    probes = ProbeDesign().probes(root)

    report = evaluate_rule(
        genome,
        config,
        probes,
        arguments.steps,
        threshold=arguments.threshold,
        target_forms=6,
    )
    print(
        f"{name}: {report.distinct_forms} distinct forms, "
        f"separation {report.separation:.4f}, persistence {report.persistence:.3f}"
    )

    # `run_probe` re-runs to capture the fields themselves, because
    # `evaluate_rule` returns measurements rather than states.
    tiles = []
    for probe, cluster, form in zip(
        report.probes, report.clusters, report.forms, strict=True
    ):
        seeded = probe.applied_to(genome)
        try:
            _, final = run_probe(seeded, config, probe.seed, arguments.steps)
            centre, zoom = _framing(final.fields)
            image = render_cinematic_frame(
                final.fields,
                width=TILE,
                height=TILE,
                center_y=centre[0],
                center_x=centre[1],
                zoom=zoom,
            )
        except (FloatingPointError, OverflowError, ValueError):
            image = np.zeros((TILE, TILE, 3), dtype=np.uint8)
            zoom = 1.0
        colour = (
            CLUSTER_COLOURS[cluster % len(CLUSTER_COLOURS)]
            if cluster >= 0
            else DEAD_COLOUR
        )
        framed = np.empty((TILE + 2 * BORDER, TILE + 2 * BORDER, 3), dtype=np.uint8)
        framed[:, :] = colour
        framed[BORDER:-BORDER, BORDER:-BORDER] = image
        tiles.append(framed)
        print(
            f"  {probe.label:>10} cluster {cluster:>2}  alive {form.alive}  "
            f"parts {form.component_count}  aniso {form.anisotropy:.3f}  "
            f"comp {form.compactness:.3f}  zoom {zoom:.1f}x"
        )

    columns = max(1, arguments.columns)
    rows = (len(tiles) + columns - 1) // columns
    tile_height, tile_width, _ = tiles[0].shape
    sheet = np.zeros((rows * tile_height, columns * tile_width, 3), dtype=np.uint8)
    for index, tile in enumerate(tiles):
        row, column = divmod(index, columns)
        sheet[
            row * tile_height : (row + 1) * tile_height,
            column * tile_width : (column + 1) * tile_width,
        ] = tile

    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    write_rgb_png(arguments.output, sheet)
    print(f"\nwrote {arguments.output}")


if __name__ == "__main__":
    main()
