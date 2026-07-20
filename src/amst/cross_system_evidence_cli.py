"""CLI for post-processing frozen cross-system qualification evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .cross_system_evidence import audit_qualification_evidence


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit and render frozen cross-system qualification evidence"
    )
    parser.add_argument("--qualification", required=True, type=Path)
    parser.add_argument("--evogrid-directory", type=Path)
    parser.add_argument("--alien-directory", type=Path)
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--freeze-source", type=Path)
    parser.add_argument("--repository", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    effective_argv = [
        sys.executable,
        "-m",
        "amst.cross_system_evidence_cli",
        *(sys.argv[1:] if argv is None else argv),
    ]
    try:
        audit = audit_qualification_evidence(
            arguments.qualification,
            arguments.output,
            evogrid_directory=arguments.evogrid_directory,
            alien_directory=arguments.alien_directory,
            repeat_directory=arguments.repeat,
            freeze_source=arguments.freeze_source,
            repository=arguments.repository,
            invocation=effective_argv,
        )
    except (FileExistsError, FileNotFoundError, TypeError, ValueError) as error:
        print(json.dumps({"error": str(error)}, indent=2), file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "output": str(arguments.output),
                "evidence_valid": audit["evidence_valid"],
                "audit_complete": audit["audit_complete"],
                "qualification_passed": audit["qualification_passed"],
                "repeat_matched": audit["repeat_matched"],
                "audit_payload_sha256": audit["audit_payload_sha256"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return (
        0
        if audit["evidence_valid"]
        and audit["audit_complete"]
        and audit["qualification_passed"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
