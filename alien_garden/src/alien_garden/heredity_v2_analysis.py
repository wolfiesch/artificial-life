"""Counterfactual identity-only analysis of retained heredity v0.1 evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

from .functional_heritage import (
    FunctionalHeritageArtifact,
    read_functional_heritage_artifact,
)
from .heredity_qualification import RESULT_SCHEMA
from .identity import root_identities
from .identity_v2 import (
    DominantIdentityTrackingSpec,
    load_dominant_identity_tracking_spec,
    track_dominant_identity_transition,
)
from .lineage import segment_components
from .trajectory import artifact_sha256

HEREDITY_V2_ANALYSIS_SCHEMA = "alien-garden-heredity-v2-analysis-v0.1"
PROOF_BOUNDARY = (
    "counterfactual identity-only replay of retained v0.1 matter checkpoints; "
    "does not change v0.1 evidence, rerun dynamics, establish heredity, or qualify v0.2"
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _canonical_sha256(values: object) -> str:
    return hashlib.sha256(_canonical_json(values)).hexdigest()


def analyze_heredity_v2_identity_replay(
    qualification_directory: str | Path,
    identity_specification: DominantIdentityTrackingSpec,
) -> dict[str, Any]:
    """Replay only identity assignment over strict retained v0.1 artifacts."""

    directory = Path(qualification_directory)
    summary_path = directory / "summary.json"
    try:
        summary = json.loads(summary_path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("qualification summary must contain UTF-8 JSON") from error
    if not isinstance(summary, dict) or not {
        "schema_version",
        "scientific_payload_sha256",
        "qualification_passed",
        "runs",
    }.issubset(summary):
        raise ValueError("qualification summary is incomplete")
    if summary["schema_version"] != RESULT_SCHEMA or not isinstance(
        summary["runs"], list
    ):
        raise ValueError("qualification summary is unsupported")

    configuration_ids: set[str] = set()
    analyzed_runs = []
    for run in summary["runs"]:
        if not isinstance(run, dict):
            raise ValueError("qualification run record must be an object")
        configuration_id = str(run.get("configuration_id", ""))
        if not configuration_id or configuration_id in configuration_ids:
            raise ValueError("qualification configuration ids must be unique")
        configuration_ids.add(configuration_id)
        status = run.get("status")
        if status == "error":
            analyzed_runs.append(
                {
                    "configuration_id": configuration_id,
                    "status": "source_error",
                    "case_sha256": str(run.get("case_sha256", "")),
                    "source_error": str(run.get("error", "")),
                }
            )
            continue
        if status != "completed":
            raise ValueError("qualification run status is unsupported")
        artifact_path = _safe_artifact_path(directory, run.get("artifact"))
        observed_hash = artifact_sha256(artifact_path)
        if observed_hash != run.get("artifact_sha256"):
            raise ValueError("qualification artifact hash does not match summary")
        artifact = read_functional_heritage_artifact(artifact_path)
        if (
            artifact.run_id != run.get("run_id")
            or artifact.evidence["summary"] != run.get("summary")
            or artifact.evidence["gates"] != run.get("gates")
        ):
            raise ValueError("qualification run record does not match strict artifact")
        analyzed_runs.append(
            _analyze_artifact(
                configuration_id,
                artifact_path.name,
                observed_hash,
                artifact,
                identity_specification,
            )
        )

    payload = {
        "source_summary_sha256": hashlib.sha256(summary_path.read_bytes()).hexdigest(),
        "source_scientific_payload_sha256": str(summary["scientific_payload_sha256"]),
        "source_qualification_passed": bool(summary["qualification_passed"]),
        "identity_specification": identity_specification.to_dict(),
        "identity_specification_sha256": identity_specification.sha256,
        "runs": analyzed_runs,
        "aggregate": _aggregate(analyzed_runs),
        "counterfactual_identity_only": True,
        "changes_source_scientific_state": False,
        "natural_reproduction_or_heredity_supported": False,
        "proof_boundary": PROOF_BOUNDARY,
    }
    return {
        "schema_version": HEREDITY_V2_ANALYSIS_SCHEMA,
        **payload,
        "scientific_payload_sha256": _canonical_sha256(payload),
    }


def _safe_artifact_path(directory: Path, value: object) -> Path:
    relative = Path(str(value))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("qualification artifact path must stay inside its directory")
    resolved_directory = directory.resolve()
    resolved = (directory / relative).resolve()
    if not resolved.is_relative_to(resolved_directory) or not resolved.is_file():
        raise ValueError(
            "qualification artifact path is missing or escapes its directory"
        )
    return resolved


def _analyze_artifact(
    configuration_id: str,
    artifact_name: str,
    artifact_hash: str,
    artifact: FunctionalHeritageArtifact,
    identity_specification: DominantIdentityTrackingSpec,
) -> dict[str, Any]:
    components = tuple(
        segment_components(state, artifact.run_id, artifact.lineage_specification)
        for state in artifact.matter_states
    )
    if any(not items for items in components):
        raise ValueError("strict completed artifact has an empty checkpoint")
    identities = root_identities(components[0])
    depth = {item.persistent_id: 0 for item in identities}
    audits = []
    relation_counts: Counter[str] = Counter()
    resolution_counts: Counter[str] = Counter()
    for parents, children in zip(components[:-1], components[1:], strict=True):
        audit = track_dominant_identity_transition(
            parents, children, identities, identity_specification
        )
        audits.append(audit)
        relation_counts.update(edge.relation for edge in audit.transition.edges)
        resolution_counts.update(item.resolution for item in audit.decisions)
        for identity in audit.transition.child_identities:
            parent_depth = max(
                (depth.get(parent, 0) for parent in identity.parent_persistent_ids),
                default=0,
            )
            depth[identity.persistent_id] = parent_depth + (
                identity.relation == "split_child"
            )
        identities = audit.transition.child_identities

    v1_relation_counts = Counter(
        edge["relation"]
        for transition in artifact.evidence["identity_transitions"]
        for edge in transition["edges"]
    )
    v1_disallowed = v1_relation_counts["merge"] + v1_relation_counts["complex"]
    v2_disallowed = relation_counts["merge"] + relation_counts["complex"]
    required_depth = artifact.functional_specification.minimum_generation_depth
    v2_depth = max(depth.values(), default=0)
    failed_gate_ids = sorted(
        gate["gate_id"] for gate in artifact.evidence["gates"] if not gate["passed"]
    )
    return {
        "configuration_id": configuration_id,
        "status": "analyzed",
        "source_artifact_name": artifact_name,
        "source_artifact_sha256": artifact_hash,
        "source_run_id": artifact.run_id,
        "v1": {
            "summary": dict(artifact.evidence["summary"]),
            "failed_gate_ids": failed_gate_ids,
            "relation_counts": _counts(v1_relation_counts),
            "accepted_merge_or_complex_edge_count": v1_disallowed,
        },
        "v2_identity_replay": {
            "maximum_generation_depth": v2_depth,
            "required_generation_depth": required_depth,
            "relation_counts": _counts(relation_counts),
            "resolution_counts": _counts(resolution_counts),
            "candidate_edge_count": sum(len(item.candidate_edges) for item in audits),
            "rejected_weaker_candidate_edge_count": sum(
                len(item.rejected_edges) for item in audits
            ),
            "ambiguous_parent_decision_count": resolution_counts["ambiguous_parents"],
            "accepted_merge_or_complex_edge_count": v2_disallowed,
            "clean_identity_depth_requirement_reached": v2_disallowed == 0
            and v2_depth >= required_depth,
            "identity_audits": [item.to_dict() for item in audits],
        },
        "identity_only_removed_all_v1_disallowed_edges": v1_disallowed > 0
        and v2_disallowed == 0,
        "counterfactual_identity_only": True,
        "changes_source_scientific_state": False,
        "natural_reproduction_or_heredity_supported": False,
    }


def _counts(values: Counter[str]) -> dict[str, int]:
    return {key: int(values[key]) for key in sorted(values)}


def _aggregate(runs: list[dict[str, Any]]) -> dict[str, Any]:
    analyzed = [item for item in runs if item["status"] == "analyzed"]
    errors = [item for item in runs if item["status"] == "source_error"]
    gate_failures: Counter[str] = Counter(
        gate_id for item in analyzed for gate_id in item["v1"]["failed_gate_ids"]
    )
    identity_cleanups = sorted(
        item["configuration_id"]
        for item in analyzed
        if item["identity_only_removed_all_v1_disallowed_edges"]
    )
    clean_depth_cases = sorted(
        item["configuration_id"]
        for item in analyzed
        if item["v2_identity_replay"]["clean_identity_depth_requirement_reached"]
    )
    return {
        "source_run_count": len(runs),
        "analyzed_run_count": len(analyzed),
        "source_error_count": len(errors),
        "v1_failed_gate_counts": _counts(gate_failures),
        "v1_accepted_merge_or_complex_edge_count": sum(
            item["v1"]["accepted_merge_or_complex_edge_count"] for item in analyzed
        ),
        "v2_accepted_merge_or_complex_edge_count": sum(
            item["v2_identity_replay"]["accepted_merge_or_complex_edge_count"]
            for item in analyzed
        ),
        "v2_rejected_weaker_candidate_edge_count": sum(
            item["v2_identity_replay"]["rejected_weaker_candidate_edge_count"]
            for item in analyzed
        ),
        "v2_ambiguous_parent_decision_count": sum(
            item["v2_identity_replay"]["ambiguous_parent_decision_count"]
            for item in analyzed
        ),
        "identity_only_cleanup_cases": identity_cleanups,
        "identity_only_clean_depth_requirement_cases": clean_depth_cases,
    }


def write_heredity_v2_analysis(path: str | Path, report: Mapping[str, Any]) -> Path:
    """Publish one canonical report without overwriting an existing result."""

    destination = Path(path)
    payload = _canonical_json(dict(report))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite heredity v0.2 analysis: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alien-garden-heredity-v2-analysis")
    parser.add_argument("qualification_directory", type=Path)
    parser.add_argument("--identity-spec", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args(argv)
    report = analyze_heredity_v2_identity_replay(
        arguments.qualification_directory,
        load_dominant_identity_tracking_spec(arguments.identity_spec),
    )
    output = write_heredity_v2_analysis(arguments.output, report)
    print(
        json.dumps(
            {
                "output": str(output.resolve()),
                "scientific_payload_sha256": report["scientific_payload_sha256"],
                "aggregate": report["aggregate"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
