"""Command-line entry point for disclosed adaptation development assays."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .adaptation_development import (
    load_adaptation_development_spec,
    run_adaptation_development,
    write_adaptation_development_result,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alien-garden-adaptation-development")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args(argv if argv is not None else sys.argv[1:])
    try:
        specification = load_adaptation_development_spec(arguments.spec)
        result = run_adaptation_development(arguments.source, specification)
        write_adaptation_development_result(arguments.output, result)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}, sort_keys=True), file=sys.stderr)
        return 2
    payload = arguments.output.read_bytes()
    print(
        json.dumps(
            {
                "output": str(arguments.output.resolve()),
                "result_sha256": hashlib.sha256(payload).hexdigest(),
                "scientific_payload_sha256": result["scientific_payload_sha256"],
                "all_development_gates_passed": result["all_development_gates_passed"],
                "adaptation_supported": result["adaptation_supported"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
