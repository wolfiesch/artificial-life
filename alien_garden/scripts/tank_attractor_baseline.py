"""Measure how many distinct creatures a rule already holds.

This is the control for the multi-attractor search. It answers a question the
project had never asked: the tank looks monotonous, but is that because the rule
can only hold one creature, or because `select_stock` replicates one body?

Run it against the unsearched reference case, against the motion-searched rule
the tank runs today, and against a retained rule from an attractor archive.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.reference_case import load_reference_case
from alien_garden.search.attractors import (
    ProbeDesign,
    RuleArchive,
    RuleOccupant,
    evaluate_rule,
)
from alien_garden.search.forms import DEFAULT_THRESHOLD
from alien_garden.search.genome import Genome
from alien_garden.search.stock import read_stock

PROJECT = Path(__file__).resolve().parents[1]
CONFIG_ROOT = PROJECT / "configs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument(
        "--stock",
        type=Path,
        default=CONFIG_ROOT / "tank_stock_v1.json",
        help="motion-searched stock whose rule the tank runs today",
    )
    parser.add_argument(
        "--attractor-archive",
        type=Path,
        default=None,
        help="optional archive whose best rule joins the comparison",
    )
    parser.add_argument("--steps", type=int, default=768)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--target-forms", type=int, default=6)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--emit-archive",
        type=Path,
        default=None,
        help="write the measured rules as an attractor archive, so "
        "tank_build_form_stock.py can stock any of them by basin",
    )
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
    design = ProbeDesign()
    probes = design.probes(root)

    subjects: list[tuple[str, Genome]] = [(f"{case.identifier} (unsearched)", root)]
    if arguments.stock is not None and arguments.stock.exists():
        entries = read_stock(arguments.stock)
        subjects.append(
            (f"{arguments.stock.stem} (motion-searched)", replace(root, rule=entries[0].genome.rule))
        )
    if arguments.attractor_archive is not None:
        payload = json.loads(arguments.attractor_archive.read_text())
        best = max(
            payload["cells"],
            key=lambda cell: (
                cell["attractors"]["distinct_forms"],
                cell["attractors"]["score"],
            ),
        )
        subjects.append(
            (
                f"{arguments.attractor_archive.parent.name} (attractor-searched)",
                Genome.from_dict(best["genome"]),
            )
        )

    print(f"grid {config.height}x{config.width}x{config.channels}  "
          f"{len(probes)} probes  {arguments.steps} steps  "
          f"threshold {arguments.threshold}")
    print(f"probe set: {', '.join(probe.label for probe in probes)}\n")

    header = (
        f"{'rule':>44}{'forms':>7}{'separate':>10}{'spread':>9}"
        f"{'survive':>9}{'persist':>9}{'score':>8}"
    )
    print(header)
    print("-" * len(header))

    records = []
    archive = RuleArchive()
    for name, genome in subjects:
        report = evaluate_rule(
            genome,
            config,
            probes,
            arguments.steps,
            threshold=arguments.threshold,
            target_forms=arguments.target_forms,
        )
        print(
            f"{name[:44]:>44}{report.distinct_forms:>7}{report.separation:>10.4f}"
            f"{report.spread:>9.4f}{report.survival:>9.2f}"
            f"{report.persistence:>9.3f}{report.score:>8.4f}"
        )
        records.append({"rule": name, **report.to_dict()})
        archive.consider(RuleOccupant(genome=genome, report=report, generation=0))

    if arguments.emit_archive is not None:
        # Any rule measured here becomes stockable by basin, without having to
        # have come out of a search. That is the point of the control: the rule
        # the tank already runs is the one most worth stocking this way.
        archive.save(arguments.emit_archive)
        print(f"\nwrote {arguments.emit_archive}")

    if arguments.output is not None:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(
            json.dumps(
                {
                    "schema": "alien-garden-attractor-baseline-v0",
                    "case": case.identifier,
                    "steps": arguments.steps,
                    "threshold": arguments.threshold,
                    "design": design.to_dict(),
                    "rules": records,
                },
                indent=2,
                sort_keys=True,
            )
        )
        print(f"\nwrote {arguments.output}")


if __name__ == "__main__":
    main()
