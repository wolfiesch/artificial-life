"""CLI for the visible cross-system causal mutation red team."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .cross_system_redteam import run_cross_system_redteam


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Attack a visible cross-system causal development suite"
    )
    parser.add_argument("--suite", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        summary = run_cross_system_redteam(arguments.suite, arguments.output)
    except (FileExistsError, FileNotFoundError, KeyError, TypeError, ValueError) as error:
        print(json.dumps({"error": str(error)}, indent=2), file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "output": str(arguments.output),
                "passed_attack_count": summary["passed_attack_count"],
                "attack_count": summary["attack_count"],
                "scientific_payload_sha256": summary["scientific_payload_sha256"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 1 if summary["failed_attack_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
