"""CLI for the pinned DINOv2 Tier-0 smoke run."""

from __future__ import annotations

import argparse
from pathlib import Path

from .dino_evaluate import run_dino_smoke


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run pinned DINOv2 over Tier-0 smoke fixtures"
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--cache-dir", type=Path, default=Path("artifacts/embedding-cache/dinov2-base")
    )
    parser.add_argument("--seed", type=int, default=20260719)
    parser.add_argument("--device", choices=("auto", "mps", "cpu"), default="auto")
    args = parser.parse_args()
    _, checks = run_dino_smoke(
        args.output,
        cache_dir=args.cache_dir,
        seed=args.seed,
        device=args.device,
    )
    failed = [item for item in checks if not item["passed"]]
    print(f"DINOv2 smoke: {len(checks) - len(failed)}/{len(checks)} checks passed")
    print(f"Report: {args.output / 'report.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
