"""Command-line entry point for visual robustness qualification."""

from __future__ import annotations

import argparse
from pathlib import Path

from .visual_evaluate import run_visual_robustness


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run DINO and ASAL CLIP over appearance-only trajectory pairs"
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--dino-cache-dir",
        type=Path,
        default=Path("artifacts/embedding-cache/dinov2-base"),
    )
    parser.add_argument(
        "--clip-cache-dir",
        type=Path,
        default=Path("artifacts/embedding-cache/clip-vit-base-patch32"),
    )
    parser.add_argument("--seed", type=int, default=20_260_719)
    parser.add_argument("--device", choices=("auto", "mps", "cpu"), default="auto")
    parser.add_argument(
        "--source-set",
        choices=("smoke", "expanded"),
        default="expanded",
        help="expanded adds all seven matched EvoGrid conditions to the smoke probes",
    )
    args = parser.parse_args()
    _, checks = run_visual_robustness(
        args.output,
        dino_cache_dir=args.dino_cache_dir,
        clip_cache_dir=args.clip_cache_dir,
        seed=args.seed,
        device=args.device,
        source_set=args.source_set,
    )
    failed = [check for check in checks if not check["passed"]]
    print(f"Visual robustness: {len(checks) - len(failed)}/{len(checks)} checks passed")
    print(f"Report: {args.output / 'report.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
