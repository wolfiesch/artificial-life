"""Does form diversity depend on resolution rather than on the rule?

The multi-attractor search moved the measured form count from 5 to 6 and the
visible kind count from 3 to 3. Before spending more compute on rule search, it
is worth knowing whether the ceiling is the rule at all.

The suspicion is resolution. At 128x128 with `kernel_radius=13` these bodies
span roughly 10 to 25 cells, which may be too few to carry a silhouette a viewer
can tell apart, no matter how the rule is tuned.

Testing that needs care. Enlarging the grid alone does **not** enlarge the
creature: Flow-Lenia's structure size is set by the kernel radius, so a 256x256
world at radius 13 holds the same 10-to-25-cell body with more empty water
around it. A genuine resolution refinement scales the grid, the kernel radius,
and the seed patch together, which keeps the physics approximately fixed and
spends the extra cells on the body.

Two confounds are unavoidable and are reported rather than hidden:

* `compactness` is perimeter over equal-area-disc perimeter, and a finer grid
  resolves a smooth boundary with less pixel staircase, so it drifts down with
  scale independently of shape.
* Thin bridges that fall below one cell at 1x can resolve at 2x, which moves
  `parts` in the other direction.

The visual comparison is therefore the decision input; the numbers are context.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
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
from alien_garden.lineage import LineageObservationSpec, segment_components

PROJECT = Path(__file__).resolve().parents[1]
CONFIG_ROOT = PROJECT / "configs"

TILE = 384
BORDER = 6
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


def _framing(fields: np.ndarray) -> tuple[tuple[float, float], float]:
    """Return the torus centre and zoom that frame one body in a tile."""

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
    enclosed = np.cumsum(density.reshape(-1)[order]) / total
    extent = float(radius.reshape(-1)[order][int(np.searchsorted(enclosed, 0.98))])
    return centre, float(min(16.0, max(1.0, 0.28 / max(extent, 1.0e-6))))


def _body_cells(state, run_id: str) -> int:
    """Return the dominant body's area in cells, the quantity under test."""

    components = segment_components(
        state, run_id, LineageObservationSpec(threshold_fraction=0.10)
    )
    if not components:
        return 0
    return int(max(components, key=lambda item: item.observation.mass).mask.sum())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument(
        "--stock",
        type=Path,
        default=CONFIG_ROOT / "tank_stock_v1.json",
        help="take the rule under test from this stock file",
    )
    parser.add_argument("--scales", type=int, nargs="+", default=[1, 2])
    parser.add_argument(
        "--steps",
        type=int,
        default=768,
        help="steps at scale 1; scaled runs get proportionally more",
    )
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--render-dir", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    arguments = parser.parse_args()

    case = load_reference_case(CONFIG_ROOT / arguments.case)
    base = Genome.from_case(case)
    if arguments.stock is not None and arguments.stock.exists():
        rule = read_stock(arguments.stock)[0].genome.rule
        label = arguments.stock.stem
    else:
        rule = base.rule
        label = case.identifier

    records = []
    for scale in arguments.scales:
        config = FlowLeniaConfig(
            height=case.config.height * scale,
            width=case.config.width * scale,
            channels=case.config.channels,
            time_step=case.config.time_step,
            kernel_radius=case.config.kernel_radius * scale,
            seed=case.config.seed,
        )
        genome = replace(base, rule=rule, patch_size=base.patch_size * scale)
        probes = ProbeDesign().probes(genome)
        # Transport is a length-scale process, so a body twice as wide needs
        # more steps to settle. Persistence in the report says whether it did.
        steps = arguments.steps * scale

        report = evaluate_rule(
            genome,
            config,
            probes,
            steps,
            threshold=arguments.threshold,
            target_forms=6,
        )
        print(
            f"\nscale {scale}x  grid {config.height}x{config.width}  "
            f"kernel_radius {config.kernel_radius}  steps {steps}"
        )
        print(
            f"  forms {report.distinct_forms}  separation {report.separation:.4f}  "
            f"spread {report.spread:.4f}  persistence {report.persistence:.3f}"
        )

        tiles = []
        cells = []
        for probe, cluster, form in zip(
            report.probes, report.clusters, report.forms, strict=True
        ):
            seeded = probe.applied_to(genome)
            _, final = run_probe(seeded, config, probe.seed, steps)
            run_id = f"{scale:064d}"
            area = _body_cells(final, run_id)
            cells.append(area)
            print(
                f"    {probe.label:>10} cluster {cluster:>2}  body {area:>6} cells  "
                f"aniso {form.anisotropy:.3f}  comp {form.compactness:.3f}  "
                f"parts {form.component_count}"
            )
            if arguments.render_dir is not None:
                centre, zoom = _framing(final.fields)
                image = render_cinematic_frame(
                    final.fields,
                    width=TILE,
                    height=TILE,
                    center_y=centre[0],
                    center_x=centre[1],
                    zoom=zoom,
                )
                colour = (
                    CLUSTER_COLOURS[cluster % len(CLUSTER_COLOURS)]
                    if cluster >= 0
                    else DEAD_COLOUR
                )
                framed = np.empty(
                    (TILE + 2 * BORDER, TILE + 2 * BORDER, 3), dtype=np.uint8
                )
                framed[:, :] = colour
                framed[BORDER:-BORDER, BORDER:-BORDER] = image
                tiles.append(framed)

        widths = [int(round(area**0.5)) for area in cells]
        print(
            f"  body size: {min(widths)} to {max(widths)} cells across "
            f"(equivalent square), median {int(np.median(widths))}"
        )

        if arguments.render_dir is not None and tiles:
            arguments.render_dir.mkdir(parents=True, exist_ok=True)
            columns = 4
            rows = (len(tiles) + columns - 1) // columns
            tile_height, tile_width, _ = tiles[0].shape
            sheet = np.zeros(
                (rows * tile_height, columns * tile_width, 3), dtype=np.uint8
            )
            for index, tile in enumerate(tiles):
                row, column = divmod(index, columns)
                sheet[
                    row * tile_height : (row + 1) * tile_height,
                    column * tile_width : (column + 1) * tile_width,
                ] = tile
            path = arguments.render_dir / f"resolution-{label}-{scale}x.png"
            write_rgb_png(path, sheet)
            print(f"  wrote {path}")

        records.append(
            {
                "scale": scale,
                "height": config.height,
                "kernel_radius": config.kernel_radius,
                "steps": steps,
                "distinct_forms": report.distinct_forms,
                "separation": report.separation,
                "spread": report.spread,
                "persistence": report.persistence,
                "body_cells": cells,
                "body_width_cells": widths,
            }
        )

    if arguments.output is not None:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(
            json.dumps(
                {
                    "schema": "alien-garden-resolution-probe-v0",
                    "rule": label,
                    "case": case.identifier,
                    "threshold": arguments.threshold,
                    "scales": records,
                },
                indent=2,
                sort_keys=True,
            )
        )
        print(f"\nwrote {arguments.output}")


if __name__ == "__main__":
    main()
