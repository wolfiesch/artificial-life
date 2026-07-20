"""Generate immutable continuous reaction-diffusion replay artifacts."""

from __future__ import annotations

import argparse
from pathlib import Path

from .reaction_diffusion import DEFAULT_SIZE, DEFAULT_STEPS
from .reaction_diffusion import write_reaction_diffusion_artifact


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a continuous reaction-diffusion ALife Lab cohort"
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seeds", nargs="+", type=int, default=[101, 202, 303])
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS)
    arguments = parser.parse_args()
    trajectories = write_reaction_diffusion_artifact(
        arguments.output,
        tuple(arguments.seeds),
        size=arguments.size,
        steps=arguments.steps,
    )
    print(f"Reaction-diffusion artifact: {arguments.output}")
    print(f"Trajectories: {len(trajectories)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
