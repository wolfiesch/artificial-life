"""Check that several distinct forms survive together in one world.

This is the test the multi-attractor claim actually rests on, and it is the one
the project already failed once. From `stock.select_stock`:

    Seeding five genomes' bodies and running them under one genome's rule was
    tried and it froze the tank within a few thousand steps: the foreign bodies
    are not solutions of that rule and they collapse into its attractor.

Multi-attractor stock is supposed to escape that, because every body is a
solution of the one rule the torus runs. "Supposed to" is not evidence, so this
seeds a stock file into a single world, runs it, and reports how many distinct
shapes are still present at each checkpoint.

Distinctness between coexisting bodies is a conservative lower bound: see
`forms.describe_components` for why.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from alien_garden.capture import render_cinematic_frame
from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.raw_preview import write_rgb_png
from alien_garden.reference_case import load_reference_case
from alien_garden.search.fast_engine import FastFlowLenia
from alien_garden.search.forms import (
    DEFAULT_THRESHOLD,
    cluster_forms,
    describe_components,
    separation,
)
from alien_garden.search.stock import (
    read_stock,
    recommended_size,
    stock_rule,
    stocked_state,
)

PROJECT = Path(__file__).resolve().parents[1]
CONFIG_ROOT = PROJECT / "configs"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument("--steps", type=int, default=6000)
    parser.add_argument("--checkpoint-every", type=int, default=500)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--seed", type=int, default=101)
    parser.add_argument("--size", type=int, default=None)
    parser.add_argument("--render", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    arguments = parser.parse_args()

    entries = read_stock(arguments.stock)
    case = load_reference_case(CONFIG_ROOT / arguments.case)
    size = arguments.size or recommended_size(
        len(entries), case.config.height, case.config.width
    )
    config = FlowLeniaConfig(
        height=size,
        width=size,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=arguments.seed,
    )
    state = stocked_state(entries, config, arguments.seed)
    engine = FastFlowLenia(config=config, rule=stock_rule(entries))
    run_id = hashlib.sha256(
        f"{arguments.stock}:{arguments.seed}:{size}".encode("utf-8")
    ).hexdigest()

    print(
        f"{len(entries)} stocked bodies  world {size}x{size}x{config.channels}  "
        f"{arguments.steps} steps  threshold {arguments.threshold}"
    )
    header = f"{'step':>7}{'bodies':>8}{'forms':>7}{'separate':>10}{'mass':>12}"
    print(header)
    print("-" * len(header))

    if arguments.render is not None:
        arguments.render.mkdir(parents=True, exist_ok=True)
        write_rgb_png(
            arguments.render / "coexistence-step-0.png",
            render_cinematic_frame(state.fields, width=768, height=768),
        )

    records = []

    def checkpoint(step: int) -> tuple[int, int, float]:
        forms = [
            form
            for form in describe_components(state, run_id=run_id)
            if form.alive
        ]
        groups = cluster_forms(forms, arguments.threshold) if forms else []
        spread = separation(forms, groups) if len(groups) > 1 else 0.0
        mass = float(np.sum(state.fields, dtype=np.float64))
        print(
            f"{step:>7}{len(forms):>8}{len(groups):>7}{spread:>10.4f}{mass:>12.2f}"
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
        return len(forms), len(groups), spread

    checkpoint(0)
    for index in range(arguments.steps):
        try:
            state = engine.step(state)
        except (FloatingPointError, OverflowError, ValueError) as error:
            print(f"\nworld broke at step {index + 1}: {error}")
            break
        step = index + 1
        if step % arguments.checkpoint_every == 0:
            checkpoint(step)
            if arguments.render is not None and step == arguments.steps:
                write_rgb_png(
                    arguments.render / f"coexistence-step-{step}.png",
                    render_cinematic_frame(state.fields, width=768, height=768),
                )

    if arguments.render is not None:
        write_rgb_png(
            arguments.render / "coexistence-final.png",
            render_cinematic_frame(state.fields, width=768, height=768),
        )

    first, last = records[0], records[-1]
    print(
        f"\nstart: {first['bodies']} bodies in {first['distinct_forms']} forms"
        f"  ->  end: {last['bodies']} bodies in {last['distinct_forms']} forms"
    )
    print(f"mass {first['mass']:.2f} -> {last['mass']:.2f}")

    if arguments.output is not None:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(
            json.dumps(
                {
                    "schema": "alien-garden-coexistence-probe-v0",
                    "stock": str(arguments.stock),
                    "world_size": size,
                    "steps": arguments.steps,
                    "threshold": arguments.threshold,
                    "seed": arguments.seed,
                    "checkpoints": records,
                },
                indent=2,
                sort_keys=True,
            )
        )
        print(f"wrote {arguments.output}")


if __name__ == "__main__":
    main()
