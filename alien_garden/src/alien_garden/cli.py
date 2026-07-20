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
                "status": "isolated scaffold",
                "implemented": ["world-state contract", "world configuration"],
                "next": "deterministic NumPy Flow-Lenia reference engine",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
