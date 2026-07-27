"""Command-line entry point for the motion expedition.

`cli.py` and `pyproject.toml` are freeze-pinned, so this cannot register a
console script. Run it as `python -m alien_garden.search`.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .expedition import ExpeditionSpec, run_expedition
from .runner import DEFAULT_WORKERS, Horizons


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search for Flow-Lenia creatures that visibly travel."
    )
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument("--waves", type=int, default=12)
    parser.add_argument("--wave-size", type=int, default=64)
    parser.add_argument("--mutation-scale", type=float, default=0.15)
    parser.add_argument("--exploration-fraction", type=float, default=0.25)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--seed", type=int, default=20260726)
    parser.add_argument("--screen-steps", type=int, default=192)
    parser.add_argument("--confirm-steps", type=int, default=1024)
    parser.add_argument("--promote-fraction", type=float, default=0.25)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/motion-expedition-v0")
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    arguments.output.mkdir(parents=True, exist_ok=True)
    spec = ExpeditionSpec(
        case_name=arguments.case,
        waves=arguments.waves,
        wave_size=arguments.wave_size,
        mutation_scale=arguments.mutation_scale,
        exploration_fraction=arguments.exploration_fraction,
        workers=arguments.workers,
        seed=arguments.seed,
        horizons=Horizons(
            screen_steps=arguments.screen_steps,
            confirm_steps=arguments.confirm_steps,
            promote_fraction=arguments.promote_fraction,
        ),
    )
    run_expedition(spec, arguments.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
