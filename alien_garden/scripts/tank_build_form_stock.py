"""Select tank stock from a multi-attractor archive.

`tank_build_stock.py` takes the fastest mover out of a motion archive and
replicates it, because a motion archive holds one creature per rule. This takes
the rule that holds the *most* distinct creatures and stocks one representative
from each of its basins, so the bodies in the tank differ in shape rather than
only in placement and heading.

Every entry shares the retained rule, which is what makes the world legal: each
body is a solution of the physics the whole torus runs.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.reference_case import load_reference_case
from alien_garden.search.stock import (
    load_attractor_archive,
    recommended_size,
    select_form_stock,
    write_stock,
)

CONFIG_ROOT = Path(__file__).resolve().parents[1] / "configs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--min-persistence", type=float, default=0.60)
    parser.add_argument("--measure-steps", type=int, default=768)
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

    cells = load_attractor_archive(arguments.archive)
    entries = select_form_stock(
        cells,
        config,
        count=arguments.count,
        minimum_persistence=arguments.min_persistence,
        measure_steps=arguments.measure_steps,
    )
    if not entries:
        raise SystemExit(
            f"no archived rule held two or more forms at persistence "
            f">= {arguments.min_persistence} among {len(cells)} cells"
        )
    write_stock(entries, arguments.output)

    print(f"{len(cells)} archived rules -> {len(entries)} distinct forms stocked")
    header = (
        f"{'#':>3}{'form':>12}{'patch':>7}{'asym':>7}"
        f"{'path_cells':>12}{'straight':>10}{'center':>18}"
    )
    print(header)
    print("-" * len(header))
    for index, entry in enumerate(entries, start=1):
        center = f"({entry.center[0]:.2f}, {entry.center[1]:.2f})"
        print(
            f"{index:>3}{str(entry.form):>12}{entry.genome.patch_size:>7}"
            f"{entry.genome.asymmetry:>7.2f}{entry.path_cells:>12.2f}"
            f"{entry.straightness:>10.3f}{center:>18}"
        )
    size = recommended_size(len(entries), config.height, config.width)
    print(f"\nwrote {arguments.output}")
    print(
        f"run the tank at --size {size} to preserve the confirmed density; "
        f"{len(entries)} bodies in a smaller world will overgrow"
    )


if __name__ == "__main__":
    main()
