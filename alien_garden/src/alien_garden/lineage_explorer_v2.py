"""Static forensic explorer for step-resolved heredity v0.2 artifacts."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Mapping

from .heredity_v2_redteam import HEREDITY_V2_REDTEAM_SCHEMA
from .natural_functional_v2 import NaturalFunctionalV2Result
from .natural_functional_v2_artifact import (
    artifact_sha256,
    read_natural_functional_v2_artifact,
)

LINEAGE_EXPLORER_V2_SCHEMA = "alien-garden-lineage-explorer-v0.2"


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def build_lineage_explorer_v2(
    source_artifact: str | Path,
    destination: str | Path,
    *,
    redteam_report: str | Path | None = None,
) -> Path:
    """Build a no-clobber browser explorer after strict artifact replay."""

    source = Path(source_artifact)
    target = Path(destination)
    if target.exists():
        raise FileExistsError(f"refusing to overwrite v0.2 lineage explorer: {target}")
    result = read_natural_functional_v2_artifact(source)
    source_hash = artifact_sha256(source)
    with zipfile.ZipFile(source, "r") as archive:
        parameter_spec = json.loads(archive.read("parameter_spec.json"))
    report = _read_redteam(redteam_report, source_hash)
    data = _lineage_data(
        result,
        parameter_names=tuple(
            str(item["name"]) for item in parameter_spec["parameters"]
        ),
        source_artifact_name=source.name,
        source_artifact_sha256=source_hash,
        redteam=report,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.", dir=target.parent))
    try:
        assets = Path(__file__).with_name("lineage_explorer_v2_assets")
        base_styles = Path(__file__).with_name("lineage_explorer_assets") / "styles.css"
        shutil.copy2(base_styles, staging / "styles.css")
        for name in ("index.html", "app.js", "v2.css"):
            shutil.copy2(assets / name, staging / name)
        data_directory = staging / "data"
        data_directory.mkdir()
        lineage_payload = _canonical_json(data)
        (data_directory / "lineage.json").write_bytes(lineage_payload)
        build = {
            "schema_version": LINEAGE_EXPLORER_V2_SCHEMA,
            "source_artifact": str(source.resolve()),
            "source_artifact_sha256": source_hash,
            "lineage_data_sha256": hashlib.sha256(lineage_payload).hexdigest(),
            "redteam_report_sha256": (
                None
                if redteam_report is None
                else hashlib.sha256(Path(redteam_report).read_bytes()).hexdigest()
            ),
            "scientific_state_changed": False,
            "development_only": True,
        }
        (staging / "build.json").write_bytes(_canonical_json(build))
        staging.rename(target)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return target


def _lineage_data(
    result: NaturalFunctionalV2Result,
    *,
    parameter_names: tuple[str, ...],
    source_artifact_name: str,
    source_artifact_sha256: str,
    redteam: Mapping[str, Any] | None,
) -> dict[str, Any]:
    if not result.split_copy_records:
        raise ValueError("v0.2 lineage explorer requires at least one split copy")
    mutations = {
        (item.step, item.component_id): item for item in result.mutation_records
    }
    depths: dict[str, int] = {}
    nodes = []
    for episode in result.root_episodes:
        for identity in episode.identities:
            depths[identity.persistent_id] = 0
            nodes.append(
                {
                    "persistent_id": identity.persistent_id,
                    "component_id": identity.component_id,
                    "parent_persistent_id": None,
                    "generation": 0,
                    "step": identity.step,
                    "label": "Root",
                    "relation": "root",
                    "parent_packet": None,
                    "packet_before_copy": None,
                    "packet_after_copy": None,
                    "packet_after_mutation": None,
                    "realized_delta": None,
                    "copy_record_sha256": None,
                    "mutation_before_sha256": None,
                    "mutation_after_sha256": None,
                    "persists": True,
                }
            )
    transition_by_parent_step = {
        audit.transition.parent_step: audit.transition
        for audit in result.identity_audits
    }
    for record in result.split_copy_records:
        generation = depths.get(record.parent_persistent_id, 0) + 1
        next_transition = transition_by_parent_step.get(record.child_step)
        persistent_components = {
            edge.parent_component_id
            for edge in (() if next_transition is None else next_transition.edges)
            if edge.relation in {"continuation", "split"}
        }
        for index, (component_id, persistent_id) in enumerate(
            zip(
                record.child_component_ids,
                record.child_persistent_ids,
                strict=True,
            )
        ):
            try:
                mutation = mutations[(record.child_step, component_id)]
            except KeyError as error:
                raise ValueError(
                    "v0.2 split child is missing its same-step mutation record"
                ) from error
            after_copy = record.child_packets_after_copy[index]
            after_mutation = tuple(
                value + delta
                for value, delta in zip(
                    after_copy, mutation.realized_delta, strict=True
                )
            )
            depths[persistent_id] = generation
            nodes.append(
                {
                    "persistent_id": persistent_id,
                    "component_id": component_id,
                    "parent_persistent_id": record.parent_persistent_id,
                    "generation": generation,
                    "step": record.child_step,
                    "label": f"G{generation}.{index + 1}",
                    "relation": "split_child",
                    "parent_packet": list(record.parent_packet),
                    "packet_before_copy": list(
                        record.child_packets_before_copy[index]
                    ),
                    "packet_after_copy": list(after_copy),
                    "packet_after_mutation": list(after_mutation),
                    "realized_delta": list(mutation.realized_delta),
                    "copy_record_sha256": record.record_sha256,
                    "mutation_before_sha256": mutation.before_state_sha256,
                    "mutation_after_sha256": mutation.after_state_sha256,
                    "persists": component_id in persistent_components,
                }
            )
    if max(item["generation"] for item in nodes) != result.maximum_generation_depth:
        raise ValueError("v0.2 lineage nodes do not reproduce the saved depth")
    decisions = []
    for audit in result.identity_audits:
        if not audit.rejected_edges and not any(
            item.resolution == "ambiguous_parents" for item in audit.decisions
        ):
            continue
        decisions.append(
            {
                "parent_step": audit.transition.parent_step,
                "child_step": audit.transition.child_step,
                "candidate_edge_count": len(audit.candidate_edges),
                "accepted_edge_count": len(audit.transition.edges),
                "rejected_edge_count": len(audit.rejected_edges),
                "ambiguous_decision_count": sum(
                    item.resolution == "ambiguous_parents"
                    for item in audit.decisions
                ),
                "minimum_observed_dominant_margin": min(
                    (
                        item.observed_overlap_margin
                        for item in audit.decisions
                        if item.resolution == "dominant_parent"
                        and item.observed_overlap_margin is not None
                    ),
                    default=None,
                ),
            }
        )
    summary = dict(result.summary)
    checks = [
        ("three_split_levels", summary["maximum_generation_depth"] >= 3),
        ("exact_split_copy", summary["all_split_copies_exact"]),
        ("one_mutation_per_child", summary["every_split_child_mutated_once"]),
        ("child_persistence", summary["every_split_child_persists_one_step"]),
        (
            "no_accepted_merge_or_complex_edge",
            summary["accepted_merge_or_complex_edge_count"] == 0,
        ),
        ("no_ambiguous_parent_decision", summary["ambiguous_parent_decision_count"] == 0),
        ("strict_independent_replay", True),
        (
            "visible_corruption_attacks",
            bool(redteam and redteam["all_attacks_passed"]),
        ),
        ("unseen_frozen_qualification", False),
    ]
    return {
        "schema_version": LINEAGE_EXPLORER_V2_SCHEMA,
        "source_artifact": {
            "name": source_artifact_name,
            "sha256": source_artifact_sha256,
            "run_id": result.run_id,
        },
        "evidence_label": "Known q11 development case",
        "summary": summary,
        "parameter_names": list(parameter_names),
        "nodes": nodes,
        "split_records": [item.to_dict() for item in result.split_copy_records],
        "decision_timeline": decisions,
        "checks": [
            {"check_id": check_id, "passed": passed} for check_id, passed in checks
        ],
        "redteam": redteam,
        "proof_boundary": (
            "Outcome-derived development evidence. The mechanism reaches three "
            "split levels in known q11, but no frozen unseen v0.2 qualification has run."
        ),
        "scientific_state_changed_by_explorer": False,
    }


def _read_redteam(
    path: str | Path | None, source_artifact_sha256: str
) -> dict[str, Any] | None:
    if path is None:
        return None
    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("v0.2 red-team report must contain UTF-8 JSON") from error
    if (
        not isinstance(values, dict)
        or values.get("schema_version") != HEREDITY_V2_REDTEAM_SCHEMA
        or values.get("source_artifact_sha256") != source_artifact_sha256
        or values.get("attack_count") != len(values.get("attacks", ()))
        or values.get("passed_attack_count")
        != sum(bool(item.get("passed")) for item in values.get("attacks", ()))
        or values.get("all_attacks_passed")
        != all(bool(item.get("passed")) for item in values.get("attacks", ()))
    ):
        raise ValueError("v0.2 red-team report does not bind this artifact")
    return values
