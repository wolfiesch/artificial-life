"""Track visible form diversity across a parameter-embedded long run.

`legacy_2212_multispecies_longrun.py` measures the parameter field, which is
where homogenization happens first. This measures what a viewer would actually
see, using the same rotation-invariant descriptor and the same calibrated
threshold the tank work uses, so the two tracks are directly comparable.

The two can disagree in a way that matters. Parameter spread staying high while
form diversity collapses means the rules stayed different but stopped producing
different bodies, which is a worse outcome for a tank than plain homogenization
because it looks identical and is harder to diagnose.

Run in the main environment against the long run's matter checkpoints:

    uv run --active python scripts/multispecies_form_timeline.py \
      artifacts/multispecies-longrun-v0.1 --render output/multispecies
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from alien_garden.capture import render_cinematic_frame
from alien_garden.contracts import WorldState
from alien_garden.raw_preview import write_rgb_png
from alien_garden.search.forms import (
    DEFAULT_THRESHOLD,
    cluster_forms,
    describe_components,
    separation,
)

TILE = 420
BORDER = 5


def _world(array: np.ndarray, step: int) -> WorldState:
    """Convert an upstream [height, width, channel] frame into a WorldState."""

    fields = np.ascontiguousarray(
        np.transpose(np.asarray(array, dtype=np.float32), (2, 0, 1))
    )
    return WorldState(step=step, fields=np.maximum(fields, 0.0))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="long-run output directory")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--render", type=Path, default=None)
    parser.add_argument(
        "--render-steps",
        type=int,
        nargs="+",
        default=None,
        help="checkpoints to draw; defaults to first, two middles, and last",
    )
    parser.add_argument("--output", type=Path, default=None)
    arguments = parser.parse_args()

    matter = np.load(arguments.run / "matter.npz")
    keys = sorted(matter.files, key=lambda name: int(name.split("_")[1]))
    steps = [int(name.split("_")[1]) for name in keys]

    print(f"{len(keys)} checkpoints from {arguments.run}")
    header = f"{'step':>9}{'bodies':>8}{'forms':>7}{'separate':>10}{'mass':>12}"
    print(header)
    print("-" * len(header))

    records = []
    for key, step in zip(keys, steps, strict=True):
        state = _world(matter[key], step)
        run_id = hashlib.sha256(f"{arguments.run}:{step}".encode()).hexdigest()
        forms = [
            form for form in describe_components(state, run_id=run_id) if form.alive
        ]
        groups = cluster_forms(forms, arguments.threshold) if forms else []
        spread = separation(forms, groups) if len(groups) > 1 else 0.0
        mass = float(np.sum(state.fields, dtype=np.float64))
        print(
            f"{step:>9}{len(forms):>8}{len(groups):>7}{spread:>10.4f}{mass:>12.1f}"
        )
        records.append(
            {
                "step": step,
                "bodies": len(forms),
                "distinct_forms": len(groups),
                "separation": spread,
                "mass": mass,
            }
        )

    first, last = records[0], records[-1]
    print(
        f"\nstart: {first['bodies']} bodies in {first['distinct_forms']} forms"
        f"  ->  end: {last['bodies']} bodies in {last['distinct_forms']} forms"
    )
    peak = max(records, key=lambda row: row["distinct_forms"])
    print(
        f"peak diversity: {peak['distinct_forms']} forms at step {peak['step']}"
    )

    if arguments.render is not None:
        chosen = arguments.render_steps or [
            steps[0],
            steps[len(steps) // 3],
            steps[2 * len(steps) // 3],
            steps[-1],
        ]
        tiles = []
        for step in chosen:
            key = f"step_{step:06d}"
            if key not in matter.files:
                continue
            image = render_cinematic_frame(
                _world(matter[key], step).fields, width=TILE, height=TILE
            )
            framed = np.full(
                (TILE + 2 * BORDER, TILE + 2 * BORDER, 3), 24, dtype=np.uint8
            )
            framed[BORDER:-BORDER, BORDER:-BORDER] = image
            tiles.append(framed)
        if tiles:
            arguments.render.mkdir(parents=True, exist_ok=True)
            columns = min(len(tiles), 2)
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
            path = arguments.render / "multispecies-timeline.png"
            write_rgb_png(path, sheet)
            print(f"wrote {path} (steps {', '.join(str(s) for s in chosen)})")

    if arguments.output is not None:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(
            json.dumps(
                {
                    "schema": "alien-garden-multispecies-forms-v0",
                    "run": str(arguments.run),
                    "threshold": arguments.threshold,
                    "checkpoints": records,
                },
                indent=2,
                sort_keys=True,
            )
        )
        print(f"wrote {arguments.output}")


if __name__ == "__main__":
    main()
