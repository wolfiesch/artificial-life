"""Frozen future-beacon qualification for step-resolved heredity v0.2."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping

from .functional_heritage import load_functional_heritage_spec
from .functional_redteam import read_functional_redteam, run_functional_redteam
from .heredity import load_heritable_parameter_spec
from .heredity_qualification import canonical_sha256, verify_beacon_record
from .heredity_v2_redteam import run_heredity_v2_redteam
from .identity import load_identity_tracking_spec
from .identity_v2 import load_dominant_identity_tracking_spec
from .lineage import load_lineage_spec
from .natural_functional import load_natural_functional_run_spec
from .natural_functional_v2 import simulate_natural_functional_case_v2
from .natural_functional_v2_artifact import (
    artifact_sha256,
    read_natural_functional_v2_artifact,
    write_natural_functional_v2_artifact,
)

HEREDITY_V2_FREEZE_SCHEMA = "alien-garden-heredity-qualification-freeze-v0.2"
HEREDITY_V2_COHORT_SCHEMA = "alien-garden-heredity-qualification-cohort-v0.2"
HEREDITY_V2_RESULT_SCHEMA = "alien-garden-heredity-qualification-result-v0.2"
HEREDITY_V2_REPEAT_SCHEMA = "alien-garden-heredity-repeat-comparison-v0.2"
HEREDITY_V2_DERIVATION_DOMAIN = "alien-garden-heredity-qualification-v0.2"
RUN_GATE_IDS = (
    "at_least_one_qualified_split",
    "all_child_packets_copy_parent_before_mutation",
    "every_split_child_receives_one_bounded_local_mutation",
    "every_split_child_persists_independently",
    "identity_graph_has_no_merge_or_complex_edges",
    "no_ambiguous_parent_decisions",
    "minimum_multigeneration_depth_reached",
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def read_json_object(path: str | Path, label: str) -> dict[str, Any]:
    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be a JSON object")
    return values


def derive_heredity_v2_cohort(
    freeze: Mapping[str, Any], beacon: Mapping[str, Any]
) -> dict[str, Any]:
    """Derive unseen cases from the frozen parameter grid without simulation."""

    _validate_freeze(freeze)
    beacon_checks = verify_beacon_record(freeze, beacon)
    if not all(item["passed"] for item in beacon_checks):
        raise ValueError(f"beacon record does not match v0.2 freeze: {beacon_checks}")
    declaration = freeze["cohort"]
    randomness = str(beacon["randomness"])
    parameter_values = declaration["parameter_values"]
    names = tuple(sorted(parameter_values))
    excluded_vectors = {
        tuple(item[name] for name in names)
        for item in declaration["excluded_development_parameter_vectors"]
    }
    excluded_seeds = {int(item) for item in declaration["excluded_seeds"]}
    configurations = []
    seen_vectors: set[tuple[Any, ...]] = set()
    seen_seeds: set[int] = set()
    candidate = 0
    maximum_candidates = 1_000_000
    while len(configurations) < int(declaration["configuration_count"]):
        if candidate >= maximum_candidates:
            raise ValueError("v0.2 cohort declaration cannot produce enough cases")
        parameters = {
            name: options[_draw(randomness, candidate, name) % len(options)]
            for name, options in parameter_values.items()
        }
        vector = tuple(parameters[name] for name in names)
        seed_span = (
            int(declaration["maximum_seed"]) - int(declaration["minimum_seed"]) + 1
        )
        seed = int(declaration["minimum_seed"]) + (
            _draw(randomness, candidate, "initial_seed") % seed_span
        )
        mutation_seed = _draw(randomness, candidate, "mutation_seed") % (2**63)
        if (
            vector in seen_vectors
            or vector in excluded_vectors
            or seed in seen_seeds
            or seed in excluded_seeds
        ):
            candidate += 1
            continue
        seen_vectors.add(vector)
        seen_seeds.add(seed)
        digest = hashlib.sha256(
            f"{HEREDITY_V2_DERIVATION_DOMAIN}|{randomness}|{candidate}".encode()
        ).hexdigest()[:12]
        configurations.append(
            {
                "configuration_id": (
                    f"heredity_v2_q_{len(configurations):02d}_{digest}"
                ),
                "candidate_index": candidate,
                "initial_seed": seed,
                "mutation_seed": mutation_seed,
                "case_parameters": parameters,
            }
        )
        candidate += 1
    result = {
        "schema_version": HEREDITY_V2_COHORT_SCHEMA,
        "derivation_domain": HEREDITY_V2_DERIVATION_DOMAIN,
        "lane": freeze["lane"],
        "freeze_manifest_sha256": canonical_sha256(freeze),
        "beacon_chain_hash": beacon["chain_hash"],
        "beacon_round": beacon["round"],
        "beacon_randomness": randomness,
        "configuration_count": len(configurations),
        "configurations": configurations,
        "performance_based_filtering": False,
        "replacement_after_outcome": False,
    }
    result["cohort_manifest_sha256"] = canonical_sha256(result)
    return result


def fetch_heredity_v2_beacon(freeze: Mapping[str, Any]) -> dict[str, Any]:
    """Fetch the frozen round from every relay after validating the v0.2 freeze."""

    _validate_freeze(freeze)
    declaration = freeze["beacon"]
    responses = []
    for relay in declaration["relays"]:
        url = (
            f"{str(relay).rstrip('/')}/{declaration['chain_hash']}/public/"
            f"{declaration['target_round']}"
        )
        request = urllib.request.Request(
            url, headers={"User-Agent": "alien-garden/0.5"}
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            values = json.loads(response.read())
        responses.append(
            {
                "relay": relay,
                "round": int(values["round"]),
                "randomness": str(values["randomness"]),
                "signature": str(values["signature"]),
            }
        )
    first = responses[0]
    result = {
        "schema_version": "drand-beacon-record-v0.1",
        "chain_hash": declaration["chain_hash"],
        "round": first["round"],
        "randomness": first["randomness"],
        "signature": first["signature"],
        "relay_responses": responses,
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "verification_scope": declaration["verification_scope"],
    }
    result["beacon_record_sha256"] = canonical_sha256(result)
    checks = verify_beacon_record(freeze, result)
    if not all(item["passed"] for item in checks):
        raise ValueError(f"v0.2 beacon verification failed: {checks}")
    return result


def run_heredity_v2_qualification(
    *,
    freeze_path: str | Path,
    beacon_path: str | Path,
    cohort_path: str | Path,
    output: str | Path,
    repository: str | Path | None = None,
) -> dict[str, Any]:
    """Run and retain every unseen v0.2 case without replacement or retuning."""

    freeze = read_json_object(freeze_path, "v0.2 heredity freeze")
    beacon = read_json_object(beacon_path, "v0.2 heredity beacon")
    cohort = read_json_object(cohort_path, "v0.2 heredity cohort")
    derived = derive_heredity_v2_cohort(freeze, beacon)
    if cohort != derived:
        raise ValueError("v0.2 cohort does not match frozen beacon derivation")
    root = (
        Path(repository)
        if repository is not None
        else Path(__file__).resolve().parents[3]
    )
    destination = Path(output)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite v0.2 qualification directory: {destination}"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    try:
        alien = root / "alien_garden"
        base_case = (alien / freeze["inputs"]["base_case"]).read_bytes()
        run_spec = load_natural_functional_run_spec(
            alien / freeze["inputs"]["natural_run_spec"]
        )
        functional_spec = load_functional_heritage_spec(
            alien / freeze["inputs"]["functional_spec"]
        )
        parameter_spec = load_heritable_parameter_spec(
            alien / freeze["inputs"]["parameter_spec"]
        )
        identity_spec = load_dominant_identity_tracking_spec(
            alien / freeze["inputs"]["identity_spec"]
        )
        lineage_spec = load_lineage_spec(alien / freeze["inputs"]["lineage_spec"])
        cases_directory = staging / "cases"
        artifacts_directory = staging / "artifacts"
        cases_directory.mkdir()
        artifacts_directory.mkdir()
        run_records = []
        for configuration in cohort["configurations"]:
            case_document = _build_case(base_case, run_spec, configuration)
            case_path = cases_directory / f"{configuration['configuration_id']}.json"
            case_path.write_bytes(case_document)
            record: dict[str, Any] = {
                "configuration_id": configuration["configuration_id"],
                "case_sha256": hashlib.sha256(case_document).hexdigest(),
                "initial_seed": configuration["initial_seed"],
                "mutation_seed": configuration["mutation_seed"],
            }
            try:
                case_run_spec = replace(
                    run_spec, mutation_seed=int(configuration["mutation_seed"])
                )
                result = simulate_natural_functional_case_v2(
                    case_document=case_document,
                    run_specification=case_run_spec,
                    functional_specification=functional_spec,
                    parameter_specification=parameter_spec,
                    identity_specification=identity_spec,
                    lineage_specification=lineage_spec,
                )
                artifact_path = artifacts_directory / (
                    f"{configuration['configuration_id']}.agheredity2"
                )
                write_natural_functional_v2_artifact(
                    artifact_path,
                    result=result,
                    case_document=case_document,
                    run_specification=case_run_spec,
                    functional_specification=functional_spec,
                    parameter_specification=parameter_spec,
                    identity_specification=identity_spec,
                    lineage_specification=lineage_spec,
                )
                replayed = read_natural_functional_v2_artifact(artifact_path)
                gates = assess_heredity_v2_run(replayed.summary, freeze["gate_policy"])
                record.update(
                    {
                        "status": "completed",
                        "artifact": f"artifacts/{artifact_path.name}",
                        "artifact_sha256": artifact_sha256(artifact_path),
                        "run_id": replayed.run_id,
                        "summary": replayed.summary,
                        "gates": gates,
                        "all_run_gates_passed": all(item["passed"] for item in gates),
                        "strict_independent_replay_matched": True,
                    }
                )
            except (RuntimeError, ValueError) as error:
                record.update({"status": "error", "error": str(error)})
            run_records.append(record)

        control_path = staging / "false_claim_controls.json"
        run_functional_redteam(
            output=control_path,
            functional_specification=load_functional_heritage_spec(
                alien / freeze["inputs"]["controlled_functional_spec"]
            ),
            parameter_specification=parameter_spec,
            identity_specification=load_identity_tracking_spec(
                alien / freeze["inputs"]["controlled_identity_spec"]
            ),
            lineage_specification=load_lineage_spec(
                alien / freeze["inputs"]["controlled_lineage_spec"]
            ),
            behavior_case_document=base_case,
        )
        controls = read_functional_redteam(control_path)
        completed = [item for item in run_records if item["status"] == "completed"]
        attack_source = _select_full_attack_source(completed, staging)
        unseen_redteam = None
        if attack_source is not None:
            attack_record, attack_path = attack_source
            raw_redteam_path = staging / ".unseen-artifact-redteam.raw.json"
            unseen_redteam_path = staging / "unseen_artifact_redteam.json"
            unseen_redteam = run_heredity_v2_redteam(attack_path, raw_redteam_path)
            unseen_redteam["source_artifact"] = attack_record["artifact"]
            with unseen_redteam_path.open("xb") as stream:
                stream.write(_canonical_json(unseen_redteam))
            raw_redteam_path.unlink()

        checks = [
            *_runtime_freeze_checks(freeze, root, Path(freeze_path)),
            *verify_beacon_record(freeze, beacon),
            {
                "check_id": "cohort_matches_frozen_v0.2_derivation",
                "passed": cohort == derived,
                "detail": f"cohort={cohort['cohort_manifest_sha256']}",
            },
            {
                "check_id": "all_unseen_configurations_retained",
                "passed": len(run_records) == cohort["configuration_count"],
                "detail": f"records={len(run_records)}",
            },
            {
                "check_id": "all_unseen_configurations_completed",
                "passed": len(completed) == len(run_records),
                "detail": f"completed={len(completed)} total={len(run_records)}",
            },
            {
                "check_id": "false_claim_and_resemblance_controls_replay_exactly",
                "passed": (
                    artifact_sha256(control_path)
                    == freeze["false_claim_controls_sha256"]
                    and controls["summary"]["redteam_passed"] is True
                ),
                "detail": f"sha256={artifact_sha256(control_path)}",
            },
            {
                "check_id": "at_least_one_unseen_run_passes_all_v0.2_run_gates",
                "passed": any(item["all_run_gates_passed"] for item in completed),
                "detail": (
                    "passing_runs="
                    + str(sum(item["all_run_gates_passed"] for item in completed))
                ),
            },
            {
                "check_id": "unseen_split_artifact_rejects_all_five_corruptions",
                "passed": bool(unseen_redteam and unseen_redteam["all_attacks_passed"]),
                "detail": (
                    "no applicable split-plus-candidate artifact"
                    if unseen_redteam is None
                    else f"passed={unseen_redteam['passed_attack_count']}/5"
                ),
            },
            {
                "check_id": "no_artifact_claims_natural_reproduction_or_heredity",
                "passed": bool(completed)
                and all(
                    item["summary"]["natural_reproduction_or_heredity_supported"]
                    is False
                    for item in completed
                ),
                "detail": f"completed={len(completed)}",
            },
        ]
        scientific_payload = {
            "freeze_manifest_sha256": canonical_sha256(freeze),
            "beacon_record_sha256": beacon["beacon_record_sha256"],
            "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
            "runs": run_records,
            "false_claim_controls_sha256": artifact_sha256(control_path),
            "unseen_artifact_redteam": unseen_redteam,
            "checks": checks,
        }
        summary = {
            "schema_version": HEREDITY_V2_RESULT_SCHEMA,
            "lane": freeze["lane"],
            **scientific_payload,
            "scientific_payload_sha256": canonical_sha256(scientific_payload),
            "qualification_passed": all(item["passed"] for item in checks),
            "passed_check_count": sum(item["passed"] for item in checks),
            "failed_check_count": sum(not item["passed"] for item in checks),
            "claim_scope": freeze["claim_scope"],
        }
        (staging / "summary.json").write_bytes(_canonical_json(summary))
        (staging / "checks.json").write_bytes(_canonical_json(checks))
        (staging / "freeze_manifest.json").write_bytes(_canonical_json(freeze))
        (staging / "beacon.json").write_bytes(_canonical_json(beacon))
        (staging / "cohort_manifest.json").write_bytes(_canonical_json(cohort))
        os.rename(staging, destination)
        return summary
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def assess_heredity_v2_run(
    summary: Mapping[str, Any], gate_policy: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Apply the frozen per-run gates without changing or smoothing evidence."""

    depth = int(gate_policy["minimum_split_depth"])
    values = {
        "at_least_one_qualified_split": int(summary["split_event_count"]) > 0,
        "all_child_packets_copy_parent_before_mutation": bool(
            summary["all_split_copies_exact"]
        ),
        "every_split_child_receives_one_bounded_local_mutation": bool(
            summary["every_split_child_mutated_once"]
        )
        and int(summary["mutation_record_count"]) == int(summary["split_child_count"]),
        "every_split_child_persists_independently": bool(
            summary["every_split_child_persists_one_step"]
        ),
        "identity_graph_has_no_merge_or_complex_edges": int(
            summary["accepted_merge_or_complex_edge_count"]
        )
        == 0,
        "no_ambiguous_parent_decisions": int(summary["ambiguous_parent_decision_count"])
        == 0,
        "minimum_multigeneration_depth_reached": int(
            summary["maximum_generation_depth"]
        )
        >= depth,
    }
    if tuple(gate_policy["required_gate_ids"]) != RUN_GATE_IDS:
        raise ValueError("v0.2 run gate declaration does not match implementation")
    return [{"gate_id": gate_id, "passed": values[gate_id]} for gate_id in RUN_GATE_IDS]


def compare_heredity_v2_qualification_repeats(
    first: str | Path, second: str | Path
) -> dict[str, Any]:
    left = Path(first)
    right = Path(second)
    first_summary = read_json_object(left / "summary.json", "first v0.2 summary")
    second_summary = read_json_object(right / "summary.json", "second v0.2 summary")
    first_artifacts = _artifact_hashes(left)
    second_artifacts = _artifact_hashes(right)
    return {
        "schema_version": HEREDITY_V2_REPEAT_SCHEMA,
        "scientific_payloads_match": first_summary.get("scientific_payload_sha256")
        == second_summary.get("scientific_payload_sha256"),
        "artifact_hashes_match": first_artifacts == second_artifacts,
        "first_qualification_passed": first_summary.get("qualification_passed"),
        "second_qualification_passed": second_summary.get("qualification_passed"),
        "first_artifacts": first_artifacts,
        "second_artifacts": second_artifacts,
    }


def _select_full_attack_source(
    completed: list[dict[str, Any]], staging: Path
) -> tuple[dict[str, Any], Path] | None:
    for record in completed:
        if (
            record["summary"]["split_event_count"] > 0
            and record["summary"]["rejected_weaker_candidate_edge_count"] > 0
        ):
            return record, staging / record["artifact"]
    return None


def _runtime_freeze_checks(
    freeze: Mapping[str, Any], repository: Path, freeze_path: Path
) -> list[dict[str, Any]]:
    mismatches = {}
    for relative, expected in freeze["frozen_files"].items():
        path = repository / relative
        actual = (
            hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        )
        if actual != expected:
            mismatches[relative] = {"expected": expected, "actual": actual}
    revision = _git(repository, "rev-parse", "HEAD")
    commit_epoch = int(_git(repository, "show", "-s", "--format=%ct", "HEAD"))
    publish_epoch = int(
        datetime.fromisoformat(
            str(freeze["beacon"]["expected_publish_time_utc"]).replace("Z", "+00:00")
        ).timestamp()
    )
    committed_freeze_matches = False
    try:
        relative_freeze = freeze_path.resolve().relative_to(repository.resolve())
    except ValueError:
        relative_freeze = None
    if relative_freeze is not None:
        committed = subprocess.run(
            ["git", "-C", str(repository), "show", f"HEAD:{relative_freeze}"],
            check=False,
            capture_output=True,
        )
        try:
            committed_values = json.loads(committed.stdout)
        except (UnicodeDecodeError, json.JSONDecodeError):
            committed_values = None
        committed_freeze_matches = (
            committed.returncode == 0 and committed_values == dict(freeze)
        )
    frozen_paths = [
        *freeze["frozen_files"],
        *(() if relative_freeze is None else (str(relative_freeze),)),
    ]
    dirty = subprocess.run(
        ["git", "-C", str(repository), "status", "--porcelain", "--", *frozen_paths],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    return [
        {
            "check_id": "all_frozen_file_hashes_match",
            "passed": not mismatches,
            "detail": f"mismatches={mismatches}",
        },
        {
            "check_id": "freeze_manifest_matches_committed_file",
            "passed": committed_freeze_matches,
            "detail": f"path={relative_freeze}",
        },
        {
            "check_id": "freeze_commit_precedes_beacon",
            "passed": commit_epoch < publish_epoch,
            "detail": f"revision={revision} commit_epoch={commit_epoch}",
        },
        {
            "check_id": "frozen_paths_are_clean",
            "passed": not dirty,
            "detail": f"dirty={dirty!r}",
        },
        {
            "check_id": "qualification_is_no_retuning_evaluation_only",
            "passed": freeze["no_retuning_after_beacon"] is True
            and freeze["reporting_policy"]["allow_candidate_replacement"] is False,
            "detail": f"lane={freeze['lane']}",
        },
    ]


def _build_case(
    base_document: bytes,
    run_specification: Any,
    configuration: Mapping[str, Any],
) -> bytes:
    values = json.loads(base_document)
    parameters = configuration["case_parameters"]
    values["case_id"] = configuration["configuration_id"]
    values["initial_state"]["seed"] = int(configuration["initial_seed"])
    values["initial_state"]["amplitude"] = float(parameters["initial_state.amplitude"])
    values["rule"]["concentration_threshold"] = float(
        parameters["rule.concentration_threshold"]
    )
    values["rule"]["temperature"] = float(parameters["rule.temperature"])
    values["run"] = {
        "steps": run_specification.steps,
        "checkpoints": list(run_specification.checkpoints),
        "expected_sha256": {
            str(step): "0" * 64 for step in run_specification.checkpoints
        },
    }
    values["generated"] = {
        "schema_version": "alien-garden-heredity-qualification-case-v0.2",
        "configuration_id": configuration["configuration_id"],
        "case_parameters": dict(parameters),
        "initial_seed": configuration["initial_seed"],
        "mutation_seed": configuration["mutation_seed"],
        "expected_sha256_status": "derived_only_after_execution_not_preregistered",
    }
    return _canonical_json(values)


def _artifact_hashes(directory: Path) -> dict[str, str]:
    return {
        path.name: artifact_sha256(path)
        for path in sorted((directory / "artifacts").glob("*.agheredity2"))
    }


def _draw(randomness: str, candidate: int, label: str) -> int:
    return int.from_bytes(
        hashlib.sha256(
            f"{HEREDITY_V2_DERIVATION_DOMAIN}|{randomness}|{candidate}|{label}".encode()
        ).digest(),
        "big",
    )


def _validate_freeze(freeze: Mapping[str, Any]) -> None:
    required = {
        "schema_version",
        "lane",
        "control_level",
        "control_boundary",
        "no_retuning_after_beacon",
        "claim_scope",
        "frozen_files",
        "inputs",
        "false_claim_controls_sha256",
        "gate_policy",
        "reporting_policy",
        "cohort",
        "beacon",
    }
    if (
        set(freeze) != required
        or freeze.get("schema_version") != HEREDITY_V2_FREEZE_SCHEMA
    ):
        raise ValueError("v0.2 heredity freeze is unsupported or incomplete")
    if freeze.get("lane") != "qualification_hidden_v0.2":
        raise ValueError("v0.2 heredity freeze lane is invalid")
    policy = freeze["gate_policy"]
    if (
        policy.get("required_gate_count") != len(RUN_GATE_IDS)
        or tuple(policy.get("required_gate_ids", ())) != RUN_GATE_IDS
        or int(policy.get("minimum_split_depth", 0)) != 3
    ):
        raise ValueError("v0.2 heredity gate policy is invalid")
    cohort = freeze["cohort"]
    if (
        int(cohort.get("configuration_count", 0)) < 1
        or int(cohort.get("minimum_seed", 0)) > int(cohort.get("maximum_seed", -1))
        or not cohort.get("parameter_values")
    ):
        raise ValueError("v0.2 heredity cohort declaration is invalid")
    beacon = freeze["beacon"]
    if len(beacon.get("relays", ())) != 3:
        raise ValueError("v0.2 heredity freeze requires three beacon relays")


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
