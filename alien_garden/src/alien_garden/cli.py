"""Small project-status command for the isolated Alien Garden package."""

from __future__ import annotations

import argparse
import json

from . import __version__


def main() -> int:
    parser = argparse.ArgumentParser(prog="alien-garden")
    parser.add_argument("command", choices=("info",), nargs="?", default="info")
    parser.parse_args()
    print(
        json.dumps(
            {
                "project": "Alien Garden",
                "version": __version__,
                "status": "deterministic reference engine",
                "implemented": [
                    "world-state contract",
                    "radial kernels and growth mappings",
                    "mass-conserving reintegration tracking",
                    "fixed two-channel reference case",
                ],
                "next": "reference replay and scientifically neutral renderer",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
