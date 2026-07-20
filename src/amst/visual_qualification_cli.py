"""Command-line entry points for beacon retrieval and visual qualification."""

from __future__ import annotations

import argparse
from pathlib import Path

from .artifacts import environment_record, prepare_output, write_json
from .visual_qualification import (
    fetch_beacon_record,
    run_visual_qualification,
    verify_beacon_record,
)


def fetch_beacon_main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch the frozen future drand round from three relays"
    )
    parser.add_argument("--freeze", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    import json

    freeze = json.loads(args.freeze.read_text(encoding="utf-8"))
    prepare_output(args.output)
    beacon = fetch_beacon_record(freeze)
    checks = verify_beacon_record(freeze, beacon)
    write_json(args.output / "beacon.json", beacon)
    write_json(args.output / "checks.json", checks)
    write_json(
        args.output / "summary.json",
        {
            "schema_version": "drand-beacon-fetch-v0.1",
            "environment": environment_record(),
            "round": beacon["round"],
            "beacon_record_sha256": beacon["beacon_record_sha256"],
            "passed_check_count": sum(check["passed"] for check in checks),
            "failed_check_count": sum(not check["passed"] for check in checks),
        },
    )
    print(f"Beacon round {beacon['round']} verified across three relays")
    print(f"Record: {args.output / 'beacon.json'}")
    return 0


def qualification_main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the frozen beacon-derived visual qualification"
    )
    parser.add_argument("--freeze", required=True, type=Path)
    parser.add_argument("--beacon", required=True, type=Path)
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
    parser.add_argument("--device", choices=("auto", "mps", "cpu"), default="auto")
    args = parser.parse_args()
    checks, summary = run_visual_qualification(
        args.output,
        freeze_path=args.freeze,
        beacon_path=args.beacon,
        dino_cache_dir=args.dino_cache_dir,
        clip_cache_dir=args.clip_cache_dir,
        device=args.device,
    )
    print(
        f"Visual qualification: {summary['passed_check_count']}/{len(checks)} "
        "experiment gates passed"
    )
    print(
        "Frozen policies: "
        f"{summary['development_policy_pass_count']} passed, "
        f"{summary['development_policy_fail_count']} failed"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if summary["failed_check_count"] else 0


if __name__ == "__main__":
    raise SystemExit(qualification_main())
