"""Select tank stock from a motion-expedition archive.

The fastest occupant is often a pattern coming apart rather than a creature, so
selection applies a component ceiling first and then spreads the picks across
straightness. A tank wants a fast straight glider and a slow wanderer, not five
copies of the same behaviour.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from alien_garden.search.stock import (
    load_archive,
    recommended_size,
    select_stock,
    write_stock,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--min-path-cells", type=float, default=1.0)
    parser.add_argument("--min-straightness", type=float, default=0.5)
    parser.add_argument("--max-components", type=int, default=3)
    arguments = parser.parse_args()

    cells = load_archive(arguments.archive)
    entries = select_stock(
        cells,
        count=arguments.count,
        minimum_path_cells=arguments.min_path_cells,
        minimum_straightness=arguments.min_straightness,
        maximum_components=arguments.max_components,
    )
    if not entries:
        raise SystemExit(
            f"no archive cell met the bar "
            f"(path >= {arguments.min_path_cells}, "
            f"straightness >= {arguments.min_straightness}, "
            f"components <= {arguments.max_components}) "
            f"among {len(cells)} cells"
        )
    write_stock(entries, arguments.output)

    print(f"{len(cells)} archive cells -> {len(entries)} stocked")
    header = f"{'#':>3}{'path_cells':>12}{'straight':>10}{'center':>18}"
    print(header)
    print("-" * len(header))
    for index, entry in enumerate(entries, start=1):
        center = f"({entry.center[0]:.2f}, {entry.center[1]:.2f})"
        print(
            f"{index:>3}{entry.path_cells:>12.2f}"
            f"{entry.straightness:>10.3f}{center:>18}"
        )
    size = recommended_size(len(entries), 128, 128)
    print(f"\nwrote {arguments.output}")
    print(
        f"run the tank at --size {size} to preserve the confirmed density; "
        f"{len(entries)} copies in a smaller world will overgrow"
    )


if __name__ == "__main__":
    main()
