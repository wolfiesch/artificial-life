"""Post-process and audit frozen cross-system qualification evidence.

This module is deliberately outside the frozen qualification implementation. It
checks saved evidence for internal consistency and renders readable summaries;
it does not recompute, tune, or reinterpret the scientific metric.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import shlex
import subprocess
from collections import defaultdict
from pathlib import Path
from statistics import fmean, median
from typing import Any, Iterable
from xml.sax.saxutils import escape

from .artifacts import prepare_output, write_json
from .hashing import canonical_json_sha256

AUDIT_SCHEMA = "cross-system-causal-evidence-audit-v0.1"
RECEIPT_SCHEMA = "cross-system-causal-evidence-receipt-v0.1"
QUALIFICATION_SCHEMA = "cross-system-causal-qualification-result-v0.1"
FROZEN_CLAIM_SCOPE = (
    "robust cross-system causal-divergence measurement on the declared cohorts; "
    "not adaptation, evolution, reproduction, heredity, or open-endedness"
)
REQUIRED_QUALIFICATION_GATE_IDS = frozenset(
    {
        "frozen_file_hashes_match",
        "frozen_gate_policy_matches",
        "frozen_metric_policy_matches",
        "frozen_attack_policy_matches",
        "frozen_reporting_policy_matches",
        "frozen_control_boundary_matches",
        "qualification_lane_is_evaluation_only",
        "claim_boundary_is_frozen",
        "beacon_chain_and_round_match_freeze",
        "beacon_signature_binds_randomness",
        "beacon_relays_agree",
        "beacon_record_self_hash_matches",
        "beacon_relay_identities_match_freeze",
        "freeze_commit_precedes_beacon_round",
        "cohort_manifest_matches_frozen_derivation",
        "generator_summaries_bind_frozen_cohort",
        "generation_summaries_bind_every_exchange_artifact",
        "all_declared_pairs_are_present_and_valid",
        "both_source_projects_are_present",
        "every_pair_has_positive_terminal_state_divergence",
        "all_artifacts_have_clean_frozen_source_provenance",
        "all_reported_distances_are_bounded",
        "qualification_seeds_are_disjoint_from_development",
        "qualification_parameters_are_disjoint_from_development",
    }
)
REQUIRED_RESULT_FILES = (
    "freeze_manifest.json",
    "beacon.json",
    "cohort_manifest.json",
    "pairs.json",
    "checks.json",
    "summary.json",
    "report.md",
)


def audit_qualification_evidence(
    qualification_directory: Path,
    output: Path,
    *,
    evogrid_directory: Path | None = None,
    alien_directory: Path | None = None,
    repeat_directory: Path | None = None,
    freeze_source: Path | None = None,
    repository: Path | None = None,
    invocation: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Audit immutable qualification outputs and write a no-clobber receipt."""

    primary = _read_result_directory(qualification_directory, "qualification")
    checks = _audit_result(primary, "primary")
    input_hashes = _result_file_hashes(qualification_directory)

    if (evogrid_directory is None) != (alien_directory is None):
        raise ValueError(
            "evogrid_directory and alien_directory must be supplied together"
        )
    if evogrid_directory is not None and alien_directory is not None:
        checks.extend(
            _audit_generators(
                primary,
                evogrid_directory=evogrid_directory,
                alien_directory=alien_directory,
            )
        )

    repeat: dict[str, Any] | None = None
    if repeat_directory is not None:
        repeat = _read_result_directory(repeat_directory, "repeat qualification")
        repeat_checks = _audit_result(repeat, "repeat")
        checks.extend(repeat_checks)
        checks.extend(_audit_repeat(primary, repeat))
        input_hashes["repeat"] = _result_file_hashes(repeat_directory)

    expected_revision = None
    if freeze_source is not None or repository is not None:
        if freeze_source is None or repository is None:
            raise ValueError("freeze_source and repository must be supplied together")
        expected_revision = _freeze_revision(repository, freeze_source)
        committed_freeze = _read_object(freeze_source, "committed freeze source")
        checks.append(
            _check(
                "committed_freeze_matches_result",
                committed_freeze == primary["freeze"],
                f"source={freeze_source.resolve()}",
            )
        )
        checks.append(_audit_source_revision(primary["pairs"], expected_revision))

    gate_checks = primary["checks"]
    failed_gates = [item for item in gate_checks if not bool(item.get("passed"))]
    system_summaries = _system_summaries(primary["pairs"])
    evidence_valid = all(bool(item["passed"]) for item in checks)
    audit_complete = all(
        item is not None
        for item in (
            evogrid_directory,
            alien_directory,
            repeat_directory,
            freeze_source,
            repository,
        )
    )
    repeat_matched = (
        None
        if repeat is None
        else all(
            bool(item["passed"])
            for item in checks
            if str(item["check_id"]).startswith("repeat_")
        )
    )
    audit: dict[str, Any] = {
        "schema_version": AUDIT_SCHEMA,
        "audit_scope": (
            "saved-evidence consistency, artifact binding, provenance, and exact "
            "repeat comparison; not an independent metric implementation"
        ),
        "qualification_directory": str(qualification_directory.resolve()),
        "repeat_directory": (
            None if repeat_directory is None else str(repeat_directory.resolve())
        ),
        "generator_directories": {
            "amst": (
                None
                if evogrid_directory is None
                else str(evogrid_directory.resolve())
            ),
            "alien_garden": (
                None if alien_directory is None else str(alien_directory.resolve())
            ),
        },
        "invocation": None if invocation is None else shlex.join(list(invocation)),
        "expected_freeze_revision": expected_revision,
        "evidence_valid": evidence_valid,
        "audit_complete": audit_complete,
        "qualification_passed": not failed_gates,
        "repeat_matched": repeat_matched,
        "qualification_scientific_payload_sha256": primary["summary"].get(
            "scientific_payload_sha256"
        ),
        "repeat_scientific_payload_sha256": (
            None
            if repeat is None
            else repeat["summary"].get("scientific_payload_sha256")
        ),
        "input_file_sha256": input_hashes,
        "audit_checks": checks,
        "qualification_gates": gate_checks,
        "failed_qualification_gates": failed_gates,
        "system_summaries": system_summaries,
        "claim_scope": primary["summary"].get("claim_scope"),
        "limitations": [
            "The auditor verifies saved bytes and cross-file consistency; it does not provide a separately implemented scientific metric.",
            "HTTPS relay agreement is preserved in the beacon record, but the drand BLS signature is not independently verified here.",
            "The two systems are summarized separately. Their absolute divergence values are not ranked against each other.",
            "A passing result supports only caused state divergence on the declared cohorts, not adaptation, evolution, or open-endedness.",
        ],
    }
    if not audit_complete:
        audit["limitations"].insert(
            0,
            "This is a partial audit because generator artifacts, a repeat result, or committed freeze provenance was not supplied.",
        )
    audit["audit_payload_sha256"] = canonical_json_sha256(audit)

    prepare_output(output)
    write_json(output / "audit.json", audit)
    _write_pair_csv(output / "pairs.csv", primary["pairs"])
    (output / "divergence.svg").write_text(
        _divergence_svg(primary["pairs"]), encoding="utf-8"
    )
    (output / "report.md").write_text(_audit_report(audit), encoding="utf-8")
    receipt: dict[str, Any] = {
        "schema_version": RECEIPT_SCHEMA,
        "audit_payload_sha256": audit["audit_payload_sha256"],
        "output_file_sha256": {
            name: _file_sha256(output / name)
            for name in ("audit.json", "pairs.csv", "divergence.svg", "report.md")
        },
    }
    receipt["receipt_sha256"] = canonical_json_sha256(receipt)
    write_json(output / "receipt.json", receipt)
    return audit


def _read_result_directory(directory: Path, label: str) -> dict[str, Any]:
    missing = [name for name in REQUIRED_RESULT_FILES if not (directory / name).is_file()]
    if missing:
        raise ValueError(f"{label} directory is missing required files: {missing}")
    return {
        "directory": directory,
        "freeze": _read_object(directory / "freeze_manifest.json", "freeze manifest"),
        "beacon": _read_object(directory / "beacon.json", "beacon"),
        "cohort": _read_object(directory / "cohort_manifest.json", "cohort manifest"),
        "pairs": _read_array(directory / "pairs.json", "pairs"),
        "checks": _read_array(directory / "checks.json", "checks"),
        "summary": _read_object(directory / "summary.json", "summary"),
    }


def _audit_result(result: dict[str, Any], prefix: str) -> list[dict[str, Any]]:
    summary = result["summary"]
    pairs = result["pairs"]
    gates = result["checks"]
    scientific = {
        key: value
        for key, value in summary.items()
        if key not in {"environment", "scientific_payload_sha256"}
    }
    pair_ids = [item.get("pair_id") for item in pairs if isinstance(item, dict)]
    gate_ids = [item.get("check_id") for item in gates if isinstance(item, dict)]
    metric_records_valid = all(_pair_metrics_are_consistent(item) for item in pairs)
    evidence_records_valid = all(_pair_evidence_is_complete(item) for item in pairs)
    gates_well_formed = all(
        isinstance(item, dict)
        and isinstance(item.get("check_id"), str)
        and isinstance(item.get("passed"), bool)
        and isinstance(item.get("detail"), str)
        for item in gates
    )
    expected_project_counts = _cohort_project_pair_counts(result["cohort"])
    observed_project_counts = {
        project: sum(
            isinstance(pair, dict) and pair.get("source_project_id") == project
            for pair in pairs
        )
        for project in expected_project_counts
    }
    frozen_relationships = _frozen_relationships_are_consistent(result)
    return [
        _check(
            f"{prefix}_schema_is_supported",
            summary.get("schema_version") == QUALIFICATION_SCHEMA,
            f"schema={summary.get('schema_version')}",
        ),
        _check(
            f"{prefix}_result_files_match_summary",
            summary.get("pairs") == pairs and summary.get("checks") == gates,
            f"pairs={len(pairs)} gates={len(gates)}",
        ),
        _check(
            f"{prefix}_scientific_hash_matches",
            summary.get("scientific_payload_sha256")
            == canonical_json_sha256(scientific),
            f"stored={summary.get('scientific_payload_sha256')}",
        ),
        _check(
            f"{prefix}_frozen_input_hashes_match",
            summary.get("freeze_manifest_sha256")
            == canonical_json_sha256(result["freeze"])
            and summary.get("beacon_record_sha256")
            == result["beacon"].get("beacon_record_sha256")
            and summary.get("cohort_manifest_sha256")
            == result["cohort"].get("cohort_manifest_sha256"),
            "summary references copied freeze, beacon, and cohort records",
        ),
        _check(
            f"{prefix}_beacon_self_hash_matches",
            result["beacon"].get("beacon_record_sha256")
            == canonical_json_sha256(
                {
                    key: value
                    for key, value in result["beacon"].items()
                    if key != "beacon_record_sha256"
                }
            ),
            f"stored={result['beacon'].get('beacon_record_sha256')}",
        ),
        _check(
            f"{prefix}_cohort_self_hash_matches",
            result["cohort"].get("cohort_manifest_sha256")
            == canonical_json_sha256(
                {
                    key: value
                    for key, value in result["cohort"].items()
                    if key != "cohort_manifest_sha256"
                }
            ),
            f"stored={result['cohort'].get('cohort_manifest_sha256')}",
        ),
        _check(
            f"{prefix}_pair_set_is_complete_and_unique",
            len(pair_ids) == len(set(pair_ids))
            and len(pair_ids) == summary.get("evaluated_pair_count")
            and summary.get("evaluated_pair_count") == summary.get("expected_pair_count")
            and summary.get("expected_pair_count") == sum(expected_project_counts.values())
            and observed_project_counts == expected_project_counts
            and not summary.get("evaluation_failures"),
            (
                f"unique={len(set(pair_ids))} evaluated={summary.get('evaluated_pair_count')} "
                f"expected={summary.get('expected_pair_count')} projects={observed_project_counts}"
            ),
        ),
        _check(
            f"{prefix}_pair_metrics_are_consistent",
            metric_records_valid,
            f"valid={sum(_pair_metrics_are_consistent(item) for item in pairs)} total={len(pairs)}",
        ),
        _check(
            f"{prefix}_pair_evidence_records_are_complete",
            evidence_records_valid,
            f"valid={sum(_pair_evidence_is_complete(item) for item in pairs)} total={len(pairs)}",
        ),
        _check(
            f"{prefix}_gate_records_are_complete",
            gates_well_formed
            and len(gate_ids) == len(set(gate_ids))
            and set(gate_ids) == REQUIRED_QUALIFICATION_GATE_IDS
            and summary.get("passed_check_count")
            == sum(bool(item.get("passed")) for item in gates)
            and summary.get("failed_check_count")
            == sum(not bool(item.get("passed")) for item in gates),
            (
                f"unique={len(set(gate_ids))} passed={summary.get('passed_check_count')} "
                f"failed={summary.get('failed_check_count')}"
            ),
        ),
        _check(
            f"{prefix}_frozen_records_are_cross_bound",
            frozen_relationships,
            "freeze policy, beacon, and cohort references recomputed independently",
        ),
        _check(
            f"{prefix}_claim_boundary_is_narrow",
            _claim_is_narrow(summary),
            f"claim={summary.get('claim_scope')}",
        ),
    ]


def _audit_generators(
    result: dict[str, Any], *, evogrid_directory: Path, alien_directory: Path
) -> list[dict[str, Any]]:
    declared_hashes: set[str] = set()
    checks: list[dict[str, Any]] = []
    for project, directory, summary_field, expected_schema in (
        (
            "amst",
            evogrid_directory,
            "evogrid_generation_sha256",
            "cross-system-evogrid-generation-v0.1",
        ),
        (
            "alien_garden",
            alien_directory,
            "alien_generation_sha256",
            "cross-system-alien-generation-v0.1",
        ),
    ):
        summary = _read_object(directory / "summary.json", f"{project} generator summary")
        records = summary.get("artifacts", [])
        unhashed = {
            key: value
            for key, value in summary.items()
            if key != "scientific_payload_sha256"
        }
        records_valid = isinstance(records, list) and all(
            isinstance(item, dict)
            and isinstance(item.get("artifact"), str)
            and not Path(item["artifact"]).is_absolute()
            and ".." not in Path(item["artifact"]).parts
            and isinstance(item.get("artifact_sha256"), str)
            for item in records
        )
        actual_files = set((directory / "exchange").glob("*.alifetraj"))
        expected_files: set[Path] = set()
        hashes_match = records_valid
        if records_valid:
            for item in records:
                path = directory / item["artifact"]
                expected_files.add(path)
                declared_hashes.add(item["artifact_sha256"])
                if not path.is_file() or _file_sha256(path) != item["artifact_sha256"]:
                    hashes_match = False
        checks.extend(
            [
                _check(
                    f"generator_{project}_summary_hash_matches",
                    summary.get("schema_version") == expected_schema
                    and summary.get("scientific_payload_sha256")
                    == canonical_json_sha256(unhashed)
                    and result["summary"].get(summary_field)
                    == summary.get("scientific_payload_sha256")
                    and summary.get("cohort_manifest_sha256")
                    == result["cohort"].get("cohort_manifest_sha256"),
                    f"stored={summary.get('scientific_payload_sha256')}",
                ),
                _check(
                    f"generator_{project}_artifacts_match",
                    records_valid
                    and hashes_match
                    and len(records) == summary.get("artifact_count")
                    and len(expected_files) == len(records)
                    and {path.resolve() for path in actual_files}
                    == {path.resolve() for path in expected_files},
                    f"declared={len(records) if isinstance(records, list) else 0} actual={len(actual_files)}",
                ),
            ]
        )
    pair_hashes = {
        role.get("artifact_sha256")
        for pair in result["pairs"]
        if isinstance(pair, dict)
        for role in (pair.get("control"), pair.get("treatment"))
        if isinstance(role, dict)
    }
    checks.append(
        _check(
            "generator_artifacts_match_pair_evidence",
            pair_hashes == declared_hashes,
            f"pair_artifacts={len(pair_hashes)} generator_artifacts={len(declared_hashes)}",
        )
    )
    return checks


def _audit_repeat(
    primary: dict[str, Any], repeat: dict[str, Any]
) -> list[dict[str, Any]]:
    return [
        _check(
            "repeat_scientific_payload_matches",
            primary["summary"].get("scientific_payload_sha256")
            == repeat["summary"].get("scientific_payload_sha256"),
            (
                f"primary={primary['summary'].get('scientific_payload_sha256')} "
                f"repeat={repeat['summary'].get('scientific_payload_sha256')}"
            ),
        ),
        _check(
            "repeat_pairs_and_gates_match",
            primary["pairs"] == repeat["pairs"]
            and primary["checks"] == repeat["checks"],
            "pair and gate payloads compared exactly",
        ),
        _check(
            "repeat_frozen_inputs_match",
            all(
                primary[key] == repeat[key]
                for key in ("freeze", "beacon", "cohort")
            ),
            "freeze, beacon, and cohort records compared exactly",
        ),
    ]


def _audit_source_revision(
    pairs: list[Any], expected_revision: str
) -> dict[str, Any]:
    records = [
        role
        for pair in pairs
        if isinstance(pair, dict)
        for role in (pair.get("control"), pair.get("treatment"))
        if isinstance(role, dict)
    ]
    passed = bool(records) and all(
        item.get("source_revision") == expected_revision
        and item.get("source_dirty") is False
        for item in records
    )
    return _check(
        "artifacts_report_clean_freeze_revision",
        passed,
        f"required_revision={expected_revision} artifact_records={len(records)}",
    )


def _pair_metrics_are_consistent(pair: Any) -> bool:
    if not isinstance(pair, dict):
        return False
    state = pair.get("state_divergence")
    environment = pair.get("environment_divergence")
    checkpoints = pair.get("checkpoint_steps")
    intervention = pair.get("intervention_step")
    if (
        not isinstance(state, list)
        or not state
        or not isinstance(environment, list)
        or not environment
        or not isinstance(checkpoints, list)
        or not checkpoints
        or not isinstance(intervention, int)
    ):
        return False
    try:
        state_steps = [int(item["step"]) for item in state]
        state_values = [float(item["distance"]) for item in state]
        environment_steps = [int(item["step"]) for item in environment]
        environment_values = [float(item["distance"]) for item in environment]
        scalar_values = [
            float(pair["terminal_state_divergence"]),
            float(pair["mean_post_intervention_state_divergence"]),
            float(pair["terminal_environment_divergence"]),
        ]
    except (KeyError, TypeError, ValueError):
        return False
    values = state_values + environment_values + scalar_values
    return (
        all(math.isfinite(value) and 0.0 <= value <= 1.0 for value in values)
        and state_steps == [step for step in checkpoints if step >= intervention]
        and environment_steps == checkpoints
        and math.isclose(
            scalar_values[0], state_values[-1], rel_tol=0.0, abs_tol=1e-15
        )
        and math.isclose(
            scalar_values[1], fmean(state_values), rel_tol=0.0, abs_tol=1e-15
        )
        and math.isclose(
            scalar_values[2], environment_values[-1], rel_tol=0.0, abs_tol=1e-15
        )
    )


def _pair_evidence_is_complete(pair: Any) -> bool:
    if not isinstance(pair, dict):
        return False
    if not all(
        key in pair
        for key in (
            "source_project_id",
            "pair_id",
            "seed",
            "intervention_step",
            "terminal_state_divergence",
            "mean_post_intervention_state_divergence",
            "terminal_environment_divergence",
        )
    ):
        return False
    for role_name in ("control", "treatment"):
        role = pair.get(role_name)
        if not isinstance(role, dict) or not all(
            key in role
            for key in ("artifact_sha256", "source_revision", "source_dirty")
        ):
            return False
    return True


def _claim_is_narrow(summary: dict[str, Any]) -> bool:
    return (
        summary.get("selection_policy") == "evaluation_only"
        and summary.get("claim_scope") == FROZEN_CLAIM_SCOPE
    )


def _frozen_relationships_are_consistent(result: dict[str, Any]) -> bool:
    freeze = result["freeze"]
    beacon = result["beacon"]
    cohort = result["cohort"]
    try:
        declaration = freeze["beacon"]
        reporting = freeze["reporting_policy"]
        signature = bytes.fromhex(str(beacon["signature"]))
        relays = beacon["relay_responses"]
        derived_seeds = [
            int(seed)
            for project in ("evogrid", "alien_garden")
            for configuration in cohort[project]["configurations"]
            for seed in configuration["seeds"]
        ]
        excluded = {int(seed) for seed in freeze["cohort"]["excluded_seeds"]}
    except (KeyError, TypeError, ValueError):
        return False
    relay_names = [item.get("relay") for item in relays if isinstance(item, dict)]
    relay_payloads_match = len(relay_names) == len(relays) and all(
        item.get("round") == beacon.get("round")
        and item.get("randomness") == beacon.get("randomness")
        and item.get("signature") == beacon.get("signature")
        for item in relays
        if isinstance(item, dict)
    )
    return (
        freeze.get("lane") == "qualification_hidden"
        and freeze.get("no_retuning_after_beacon") is True
        and reporting.get("retain_and_report_every_failed_gate") is True
        and reporting.get("rank_absolute_scores_across_systems") is False
        and reporting.get("allow_adaptation_evolution_or_open_endedness_claim")
        is False
        and reporting.get("allow_retuning_on_this_qualification_cohort") is False
        and result["summary"].get("claim_scope") == freeze.get("claim_scope")
        and beacon.get("chain_hash") == declaration.get("chain_hash")
        and beacon.get("round") == declaration.get("target_round")
        and hashlib.sha256(signature).hexdigest() == beacon.get("randomness")
        and relay_names == declaration.get("relays")
        and relay_payloads_match
        and cohort.get("freeze_manifest_sha256") == canonical_json_sha256(freeze)
        and cohort.get("beacon_chain_hash") == beacon.get("chain_hash")
        and cohort.get("beacon_round") == beacon.get("round")
        and cohort.get("beacon_randomness") == beacon.get("randomness")
        and cohort.get("performance_based_filtering") is False
        and len(derived_seeds) == len(set(derived_seeds))
        and not (set(derived_seeds) & excluded)
    )


def _cohort_project_pair_counts(cohort: dict[str, Any]) -> dict[str, int]:
    try:
        evogrid = sum(
            len(item["seeds"]) for item in cohort["evogrid"]["configurations"]
        )
        pair_type_count = len(cohort["alien_garden"]["pair_types"])
        alien = pair_type_count * sum(
            len(item["seeds"])
            for item in cohort["alien_garden"]["configurations"]
        )
    except (KeyError, TypeError):
        return {}
    return {"amst": evogrid, "alien_garden": alien}


def _system_summaries(pairs: list[Any]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for pair in pairs:
        if (
            _pair_metrics_are_consistent(pair)
            and isinstance(pair.get("source_project_id"), str)
        ):
            grouped[pair["source_project_id"]].append(pair)
    summaries: dict[str, Any] = {}
    for project in sorted(grouped):
        records = grouped[project]
        terminal = [float(item["terminal_state_divergence"]) for item in records]
        mean_post = [
            float(item["mean_post_intervention_state_divergence"])
            for item in records
        ]
        summaries[project] = {
            "pair_count": len(records),
            "positive_terminal_count": sum(value > 0.0 for value in terminal),
            "terminal_state_divergence": _distribution_summary(terminal),
            "mean_post_intervention_state_divergence": _distribution_summary(
                mean_post
            ),
        }
    return summaries


def _distribution_summary(values: list[float]) -> dict[str, float]:
    return {
        "minimum": min(values),
        "median": median(values),
        "mean": fmean(values),
        "maximum": max(values),
    }


def _write_pair_csv(path: Path, pairs: list[Any]) -> None:
    fields = (
        "source_project_id",
        "pair_id",
        "seed",
        "intervention_step",
        "terminal_state_divergence",
        "mean_post_intervention_state_divergence",
        "terminal_environment_divergence",
        "control_artifact_sha256",
        "treatment_artifact_sha256",
        "source_revision",
        "source_dirty",
    )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for pair in pairs:
            if not _pair_evidence_is_complete(pair):
                continue
            writer.writerow(
                {
                    "source_project_id": pair["source_project_id"],
                    "pair_id": pair["pair_id"],
                    "seed": pair["seed"],
                    "intervention_step": pair["intervention_step"],
                    "terminal_state_divergence": pair["terminal_state_divergence"],
                    "mean_post_intervention_state_divergence": pair[
                        "mean_post_intervention_state_divergence"
                    ],
                    "terminal_environment_divergence": pair[
                        "terminal_environment_divergence"
                    ],
                    "control_artifact_sha256": pair["control"]["artifact_sha256"],
                    "treatment_artifact_sha256": pair["treatment"][
                        "artifact_sha256"
                    ],
                    "source_revision": pair["control"]["source_revision"],
                    "source_dirty": pair["control"]["source_dirty"],
                }
            )


def _divergence_svg(pairs: list[Any]) -> str:
    width, height = 1200, 820
    left, right = 90, 40
    panel_top = (130, 470)
    panel_height = 250
    plot_width = width - left - right
    palette = ("#4cc9f0", "#f72585", "#b8f2e6", "#ffd166", "#a78bfa", "#fb923c", "#34d399", "#e879f9")
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for pair in pairs:
        if _pair_metrics_are_consistent(pair):
            grouped[str(pair["source_project_id"])].append(pair)
    projects = [project for project in ("amst", "alien_garden") if project in grouped]
    projects.extend(project for project in sorted(grouped) if project not in projects)
    projects = projects[:2]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#090d16"/>',
        '<style>text{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;fill:#dbeafe}.muted{fill:#94a3b8}.grid{stroke:#253047;stroke-width:1}.axis{stroke:#64748b;stroke-width:1.5}</style>',
        '<text x="40" y="42" font-size="24">Frozen qualification: within-system causal divergence</text>',
        '<text x="40" y="66" font-size="13" class="muted">Separate panels; values are not a ranking of EvoGrid against Alien Garden.</text>',
    ]
    if not projects:
        lines.append(
            '<text x="40" y="120" font-size="16" class="muted">No structurally valid pair series were available to plot.</text>'
        )
    for panel_index, project in enumerate(projects):
        top = panel_top[panel_index]
        bottom = top + panel_height
        records = grouped[project]
        steps = sorted(
            {int(item["step"]) for pair in records for item in pair["state_divergence"]}
        )
        minimum_step, maximum_step = min(steps), max(steps)
        span = max(1, maximum_step - minimum_step)
        maximum_distance = max(
            float(item["distance"])
            for pair in records
            for item in pair["state_divergence"]
        )
        y_maximum = min(1.0, max(1e-12, maximum_distance * 1.1))
        title = "EvoGrid (amst)" if project == "amst" else "Alien Garden"
        lines.append(f'<text x="{left}" y="{top - 25}" font-size="18">{escape(title)}</text>')
        lines.append(
            f'<text x="{left + 220}" y="{top - 25}" font-size="12" class="muted">independent y-scale: 0 to {y_maximum:.4g}</text>'
        )
        for tick in range(5):
            value = tick / 4 * y_maximum
            y = bottom - tick / 4 * panel_height
            lines.append(f'<line class="grid" x1="{left}" y1="{y:.2f}" x2="{left + plot_width}" y2="{y:.2f}"/>')
            lines.append(f'<text x="{left - 70}" y="{y + 5:.2f}" font-size="12" class="muted">{value:.3g}</text>')
        lines.append(f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{bottom}"/>')
        lines.append(f'<line class="axis" x1="{left}" y1="{bottom}" x2="{left + plot_width}" y2="{bottom}"/>')
        for index, pair in enumerate(records):
            points = []
            for item in pair["state_divergence"]:
                x = left + (int(item["step"]) - minimum_step) / span * plot_width
                y = bottom - float(item["distance"]) / y_maximum * panel_height
                points.append(f"{x:.2f},{y:.2f}")
            color = palette[index % len(palette)]
            lines.append(
                f'<polyline fill="none" stroke="{color}" stroke-width="2" opacity="0.82" points="{" ".join(points)}"><title>{escape(str(pair["pair_id"]))}</title></polyline>'
            )
        lines.append(f'<text x="{left}" y="{bottom + 24}" font-size="12" class="muted">step {minimum_step}</text>')
        lines.append(f'<text x="{left + plot_width - 80}" y="{bottom + 24}" font-size="12" class="muted">step {maximum_step}</text>')
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def _audit_report(audit: dict[str, Any]) -> str:
    evidence = "PASS" if audit["evidence_valid"] else "FAIL"
    complete = "YES" if audit["audit_complete"] else "NO"
    qualification = "PASS" if audit["qualification_passed"] else "FAIL"
    repeat = (
        "not supplied"
        if audit["repeat_matched"] is None
        else ("exact match" if audit["repeat_matched"] else "mismatch")
    )
    lines = [
        "# Cross-system qualification evidence audit",
        "",
        "This is a post-processing audit. It cannot change the frozen metric, cohort, gates, or scientific result.",
        "",
        "| Question | Result |",
        "|---|---|",
        f"| Are the saved evidence files internally valid? | **{evidence}** |",
        f"| Were all inputs supplied for a complete receipt? | **{complete}** |",
        f"| Did the frozen qualification gates pass? | **{qualification}** |",
        f"| Did the independent repeat reproduce the payload? | **{repeat}** |",
        f"| Qualification scientific hash | `{audit['qualification_scientific_payload_sha256']}` |",
        f"| Audit receipt hash | `{audit['audit_payload_sha256']}` |",
        "",
        "These are separate questions: a scientifically failed qualification can still be an honestly preserved, internally valid evidence package.",
        "",
        "## Frozen qualification gates",
        "",
        "| Gate | Result | Detail |",
        "|---|---:|---|",
    ]
    for item in audit["qualification_gates"]:
        result = "PASS" if item["passed"] else "FAIL"
        detail = str(item["detail"]).replace("|", "\\|")
        lines.append(f"| `{item['check_id']}` | {result} | {detail} |")
    lines.extend(
        [
            "",
            "## Evidence-audit checks",
            "",
            "| Check | Result | Detail |",
            "|---|---:|---|",
        ]
    )
    for item in audit["audit_checks"]:
        result = "PASS" if item["passed"] else "FAIL"
        detail = str(item["detail"]).replace("|", "\\|")
        lines.append(f"| `{item['check_id']}` | {result} | {detail} |")
    lines.extend(["", "## Within-system summaries", ""])
    for project, summary in audit["system_summaries"].items():
        values = summary["terminal_state_divergence"]
        lines.extend(
            [
                f"### {project}",
                "",
                f"- Pairs: {summary['pair_count']}",
                f"- Positive terminal divergence: {summary['positive_terminal_count']} / {summary['pair_count']}",
                f"- Terminal range: {values['minimum']:.12g} to {values['maximum']:.12g}",
                f"- Terminal median: {values['median']:.12g}",
                "",
            ]
        )
    lines.extend(
        [
            "Absolute values above are intentionally kept within each system and are not a cross-system ranking.",
            "",
            "## Claim boundary",
            "",
            str(audit["claim_scope"]).capitalize() + ".",
            "This does not establish adaptation, evolution, reproduction, heredity, organism identity, or open-endedness.",
            "",
            "## Reproduction command",
            "",
            "```text",
            str(audit["invocation"] or "Not recorded; see audit.json for resolved input directories."),
            "```",
            "",
            "## Limitations",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in audit["limitations"])
    return "\n".join(lines) + "\n"


def _freeze_revision(repository: Path, freeze_source: Path) -> str:
    try:
        relative = freeze_source.resolve().relative_to(repository.resolve())
    except ValueError as error:
        raise ValueError("freeze_source must be inside repository") from error
    try:
        return subprocess.run(
            ["git", "-C", str(repository), "log", "-1", "--format=%H", "--", str(relative)],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        raise ValueError("could not determine the committed freeze revision") from error


def _result_file_hashes(directory: Path) -> dict[str, str]:
    return {name: _file_sha256(directory / name) for name in REQUIRED_RESULT_FILES}


def _read_object(path: Path, label: str) -> dict[str, Any]:
    value = _read_json(path, label)
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _read_array(path: Path, label: str) -> list[Any]:
    value = _read_json(path, label)
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a JSON array")
    return value


def _read_json(path: Path, label: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{label} is not valid JSON: {error.msg}") from error


def _check(check_id: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"check_id": check_id, "passed": bool(passed), "detail": detail}


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
