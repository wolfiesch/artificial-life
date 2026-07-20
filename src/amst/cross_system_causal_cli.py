"""Command-line interface for cross-system causal comparison suites."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .artifacts import prepare_output, write_json
from .cross_system_causal import evaluate_suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate predeclared matched ALife treatment/control pairs"
    )
    parser.add_argument("--suite", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = evaluate_suite(arguments.suite)
        prepare_output(arguments.output)
        write_json(arguments.output / "summary.json", result)
        (arguments.output / "report.md").write_text(
            _report(result), encoding="utf-8"
        )
    except (FileExistsError, FileNotFoundError, KeyError, TypeError, ValueError) as error:
        print(json.dumps({"error": str(error)}, indent=2), file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "output": str(arguments.output),
                "lane": result["lane"],
                "pair_count": result["pair_count"],
                "scientific_payload_sha256": result["scientific_payload_sha256"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def _report(result: dict[str, object]) -> str:
    pairs = result["pairs"]
    assert isinstance(pairs, list)
    lines = [
        f"# Cross-system causal suite: {result['suite_id']}",
        "",
        "Each value compares a treatment with its own matched control. Values must not be used to rank one source system against another.",
        "",
        "| Pair | Source | Seed | Terminal state divergence | Mean post-change divergence |",
        "|---|---|---:|---:|---:|",
    ]
    for pair in pairs:
        assert isinstance(pair, dict)
        lines.append(
            f"| `{pair['pair_id']}` | `{pair['source_project_id']}` | "
            f"{pair['seed']} | {pair['terminal_state_divergence']:.9f} | "
            f"{pair['mean_post_intervention_state_divergence']:.9f} |"
        )
    lines.extend(
        [
            "",
            "## Claim boundary",
            "",
            "A positive result records caused state divergence under the declared matched comparison. It does not by itself establish adaptation, evolution, reproduction, heredity, or open-endedness.",
            "",
            f"Scientific payload SHA-256: `{result['scientific_payload_sha256']}`",
            "",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
