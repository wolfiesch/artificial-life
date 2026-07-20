"""Command-line entry point for EvoGrid causal-fixture qualification."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evogrid import BASELINE_WORLD_CONFIG, DEVELOPMENT_WORLD_CONFIGS
from .evogrid_evaluate import run_evogrid_qualification


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the EvoGrid causal-fixture qualification"
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seeds", nargs="+", type=int, default=[101, 202, 303])
    parser.add_argument("--include-dino", action="store_true")
    parser.add_argument("--include-clip", action="store_true")
    parser.add_argument("--include-modes", action="store_true")
    parser.add_argument(
        "--configuration-set",
        choices=("baseline", "development"),
        default="baseline",
        help="baseline runs one world; development runs the frozen 12-world cohort",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("artifacts/embedding-cache/dinov2-base"),
    )
    parser.add_argument(
        "--clip-cache-dir",
        type=Path,
        default=Path("artifacts/embedding-cache/clip-vit-base-patch32"),
    )
    parser.add_argument("--device", choices=("auto", "mps", "cpu"), default="auto")
    args = parser.parse_args()
    world_configs = (
        DEVELOPMENT_WORLD_CONFIGS
        if args.configuration_set == "development"
        else (BASELINE_WORLD_CONFIG,)
    )
    _, checks = run_evogrid_qualification(
        args.output,
        tuple(args.seeds),
        include_dino=args.include_dino,
        cache_dir=args.cache_dir,
        include_clip=args.include_clip,
        clip_cache_dir=args.clip_cache_dir,
        include_modes=args.include_modes,
        device=args.device,
        world_configs=world_configs,
    )
    failed = [item for item in checks if not item["passed"]]
    print(
        f"EvoGrid qualification: {len(checks) - len(failed)}/{len(checks)} checks passed"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
