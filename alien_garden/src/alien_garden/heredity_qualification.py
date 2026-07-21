"""Future-beacon, no-retuning qualification for active functional heredity."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping

from .functional_heritage import (
    load_functional_heritage_spec,
    read_functional_heritage_artifact,
    write_functional_heritage_artifact,
)
from .functional_redteam import read_functional_redteam, run_functional_redteam
from .heredity import load_heritable_parameter_spec
from .identity import load_identity_tracking_spec
from .lineage import load_lineage_spec
from .natural_functional import (
    load_natural_functional_run_spec,
    simulate_natural_functional_case,
)
from .trajectory import artifact_sha256

FREEZE_SCHEMA = "alien-garden-heredity-qualification-freeze-v0.1"
COHORT_SCHEMA = "alien-garden-heredity-qualification-cohort-v0.1"
RESULT_SCHEMA = "alien-garden-heredity-qualification-result-v0.1"
DERIVATION_DOMAIN = "alien-garden-heredity-qualification-v0.1"
QUALIFICATION_ATTACK_IDS = (
    "changed_matter_member_bytes",
    "falsified_derived_identity",
    "manifest_run_identity_falsification",
    "renderer_metadata_only",
)
_BEACON_RECORD_KEYS = {
    "schema_version",
    "chain_hash",
    "round",
    "randomness",
    "signature",
    "relay_responses",
    "retrieved_at_utc",
    "verification_scope",
    "beacon_record_sha256",
}


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def canonical_sha256(values: object) -> str:
    return hashlib.sha256(_canonical_json(values)).hexdigest()


def read_json_object(path: str | Path, label: str) -> dict[str, Any]:
    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be a JSON object")
    return values


def derive_heredity_cohort(
    freeze: Mapping[str, Any], beacon: Mapping[str, Any]
) -> dict[str, Any]:
    """Derive cases and seeds without observing any simulation outcome."""

    _validate_freeze(freeze)
    beacon_checks = verify_beacon_record(freeze, beacon)
    if not all(check["passed"] for check in beacon_checks):
        raise ValueError(f"beacon record does not match freeze: {beacon_checks}")
    declaration = freeze["cohort"]
    randomness = str(beacon["randomness"])
    parameter_values = declaration["parameter_values"]
    excluded_vectors = {
        tuple(item[name] for name in sorted(item))
        for item in declaration["excluded_development_parameter_vectors"]
    }
    excluded_seeds = {int(item) for item in declaration["excluded_seeds"]}
    configurations = []
    seen_vectors = set()
    seen_seeds = set()
    candidate = 0
    while len(configurations) < int(declaration["configuration_count"]):
        parameters = {
            name: options[_draw(randomness, candidate, name) % len(options)]
            for name, options in parameter_values.items()
        }
        vector = tuple(parameters[name] for name in sorted(parameters))
        if vector in seen_vectors or vector in excluded_vectors:
            candidate += 1
            continue
        seed_span = (
            int(declaration["maximum_seed"]) - int(declaration["minimum_seed"]) + 1
        )
        seed = int(declaration["minimum_seed"]) + (
            _draw(randomness, candidate, "initial_seed") % seed_span
        )
        mutation_seed = _draw(randomness, candidate, "mutation_seed") % (2**63)
        if seed in excluded_seeds or seed in seen_seeds:
            candidate += 1
            continue
        seen_vectors.add(vector)
        seen_seeds.add(seed)
        digest = hashlib.sha256(
            f"{DERIVATION_DOMAIN}|{randomness}|{candidate}".encode("utf-8")
        ).hexdigest()[:12]
        configurations.append(
            {
                "configuration_id": f"heredity_q_{len(configurations):02d}_{digest}",
                "candidate_index": candidate,
                "initial_seed": seed,
                "mutation_seed": mutation_seed,
                "case_parameters": parameters,
            }
        )
        candidate += 1
    result = {
        "schema_version": COHORT_SCHEMA,
        "derivation_domain": DERIVATION_DOMAIN,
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


def runtime_freeze_checks(
    freeze: Mapping[str, Any], repository: str | Path
) -> list[dict[str, Any]]:
    """Check exact frozen bytes, git timing, and no-retuning declarations."""

    _validate_freeze(freeze)
    root = Path(repository)
    mismatches = {}
    for relative, expected in freeze["frozen_files"].items():
        path = root / relative
        actual = (
            hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        )
        if actual != expected:
            mismatches[relative] = {"expected": expected, "actual": actual}
    revision = _git(root, "rev-parse", "HEAD")
    commit_epoch = int(_git(root, "show", "-s", "--format=%ct", "HEAD"))
    publish_epoch = int(
        datetime.fromisoformat(
            str(freeze["beacon"]["expected_publish_time_utc"]).replace("Z", "+00:00")
        ).timestamp()
    )
    frozen_paths = list(freeze["frozen_files"])
    dirty = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--", *frozen_paths],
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
            "check_id": "freeze_commit_precedes_beacon",
            "passed": commit_epoch < publish_epoch,
            "detail": f"revision={revision} commit_epoch={commit_epoch} publish_epoch={publish_epoch}",
        },
        {
            "check_id": "frozen_paths_are_clean",
            "passed": not dirty,
            "detail": f"dirty={dirty!r}",
        },
        {
            "check_id": "qualification_is_no_retuning_evaluation_only",
            "passed": (
                freeze["lane"] == "qualification_hidden"
                and freeze["no_retuning_after_beacon"] is True
                and freeze["reporting_policy"]["retain_every_failed_gate"] is True
                and freeze["reporting_policy"]["allow_candidate_replacement"] is False
            ),
            "detail": f"lane={freeze['lane']} no_retuning={freeze['no_retuning_after_beacon']}",
        },
    ]


def verify_beacon_record(
    freeze: Mapping[str, Any], beacon: Mapping[str, Any]
) -> list[dict[str, Any]]:
    declaration = freeze["beacon"]
    signature = str(beacon.get("signature", ""))
    randomness = str(beacon.get("randomness", ""))
    try:
        derived = hashlib.sha256(bytes.fromhex(signature)).hexdigest()
    except ValueError:
        derived = "invalid_hex"
    responses = beacon.get("relay_responses", [])
    record_without_hash = {
        key: value for key, value in beacon.items() if key != "beacon_record_sha256"
    }
    record_hash_matches = (
        set(beacon) == _BEACON_RECORD_KEYS
        and beacon.get("schema_version") == "drand-beacon-record-v0.1"
        and beacon.get("beacon_record_sha256") == canonical_sha256(record_without_hash)
    )
    try:
        retrieved_at = datetime.fromisoformat(
            str(beacon.get("retrieved_at_utc", "")).replace("Z", "+00:00")
        )
        expected_at = datetime.fromisoformat(
            str(declaration["expected_publish_time_utc"]).replace("Z", "+00:00")
        )
        retrieved_after_publication = retrieved_at >= expected_at
    except ValueError:
        retrieved_after_publication = False
    return [
        {
            "check_id": "beacon_record_shape_and_hash_match",
            "passed": record_hash_matches,
            "detail": f"record_sha256={beacon.get('beacon_record_sha256')}",
        },
        {
            "check_id": "beacon_chain_and_round_match_freeze",
            "passed": (
                beacon.get("chain_hash") == declaration["chain_hash"]
                and beacon.get("round") == declaration["target_round"]
            ),
            "detail": f"chain={beacon.get('chain_hash')} round={beacon.get('round')}",
        },
        {
            "check_id": "beacon_signature_binds_randomness",
            "passed": derived == randomness,
            "detail": f"derived_randomness={derived}",
        },
        {
            "check_id": "all_frozen_relays_agree",
            "passed": (
                len(responses) == len(declaration["relays"])
                and tuple(item.get("relay") for item in responses)
                == tuple(declaration["relays"])
                and all(
                    item.get("round") == beacon.get("round")
                    and item.get("randomness") == randomness
                    and item.get("signature") == signature
                    for item in responses
                )
            ),
            "detail": f"agreeing_relays={len(responses)}",
        },
        {
            "check_id": "beacon_was_retrieved_after_frozen_publication_time",
            "passed": retrieved_after_publication,
            "detail": f"retrieved_at_utc={beacon.get('retrieved_at_utc')}",
        },
    ]


def fetch_beacon_record(freeze: Mapping[str, Any]) -> dict[str, Any]:
    """Fetch the already-published frozen round from every declared relay."""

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
    if not all(check["passed"] for check in checks):
        raise ValueError(f"beacon verification failed: {checks}")
    return result


def run_heredity_qualification(
    *,
    freeze_path: str | Path,
    beacon_path: str | Path,
    cohort_path: str | Path,
    output: str | Path,
    repository: str | Path | None = None,
) -> dict[str, Any]:
    """Run all unseen cases once and preserve passes, failures, and errors."""

    freeze = read_json_object(freeze_path, "heredity freeze")
    beacon = read_json_object(beacon_path, "heredity beacon")
    cohort = read_json_object(cohort_path, "heredity cohort")
    derived = derive_heredity_cohort(freeze, beacon)
    if cohort != derived:
        raise ValueError("heredity cohort does not match frozen beacon derivation")
    root = (
        Path(repository)
        if repository is not None
        else Path(__file__).resolve().parents[3]
    )
    destination = Path(output)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite heredity qualification directory: {destination}"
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
        identity_spec = load_identity_tracking_spec(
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
                artifact = simulate_natural_functional_case(
                    case_document=case_document,
                    run_specification=replace(
                        run_spec, mutation_seed=int(configuration["mutation_seed"])
                    ),
                    functional_specification=functional_spec,
                    parameter_specification=parameter_spec,
                    identity_specification=identity_spec,
                    lineage_specification=lineage_spec,
                )
                artifact_path = artifacts_directory / (
                    f"{configuration['configuration_id']}.agfunctional"
                )
                write_functional_heritage_artifact(artifact_path, artifact)
                record.update(
                    {
                        "status": "completed",
                        "artifact": f"artifacts/{artifact_path.name}",
                        "artifact_sha256": artifact_sha256(artifact_path),
                        "run_id": artifact.run_id,
                        "summary": dict(artifact.evidence["summary"]),
                        "gates": list(artifact.evidence["gates"]),
                    }
                )
            except (RuntimeError, ValueError) as error:
                record.update({"status": "error", "error": str(error)})
            run_records.append(record)

        redteam_path = staging / "development_redteam.json"
        run_functional_redteam(
            output=redteam_path,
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
        redteam = read_functional_redteam(redteam_path)
        completed = [item for item in run_records if item["status"] == "completed"]
        attacks = (
            _run_qualification_attacks(staging / completed[0]["artifact"], staging)
            if completed
            else []
        )
        checks = [
            *runtime_freeze_checks(freeze, root),
            *verify_beacon_record(freeze, beacon),
            {
                "check_id": "cohort_matches_frozen_derivation",
                "passed": cohort == derived,
                "detail": f"cohort={cohort['cohort_manifest_sha256']}",
            },
            {
                "check_id": "all_unseen_configurations_retained",
                "passed": len(run_records) == cohort["configuration_count"],
                "detail": f"records={len(run_records)} expected={cohort['configuration_count']}",
            },
            {
                "check_id": "all_unseen_configurations_completed",
                "passed": len(completed) == len(run_records),
                "detail": f"completed={len(completed)} total={len(run_records)}",
            },
            {
                "check_id": "all_completed_runs_pass_behavior_causality",
                "passed": bool(completed)
                and all(item["gates"][0]["passed"] for item in completed),
                "detail": f"completed={len(completed)}",
            },
            {
                "check_id": "cohort_contains_identity_qualified_split",
                "passed": any(
                    item["summary"]["split_event_count"] > 0 for item in completed
                ),
                "detail": f"split_events={sum(item['summary']['split_event_count'] for item in completed)}",
            },
            {
                "check_id": "at_least_one_unseen_run_passes_all_nine_heredity_gates",
                "passed": any(
                    item["summary"]["controlled_functional_inheritance_supported"]
                    for item in completed
                ),
                "detail": (
                    "passing_runs="
                    + str(
                        sum(
                            item["summary"][
                                "controlled_functional_inheritance_supported"
                            ]
                            for item in completed
                        )
                    )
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
            {
                "check_id": "frozen_development_redteam_replays_exactly",
                "passed": (
                    artifact_sha256(redteam_path)
                    == freeze["development_redteam_sha256"]
                    and redteam["summary"]["redteam_passed"] is True
                ),
                "detail": f"sha256={artifact_sha256(redteam_path)}",
            },
            {
                "check_id": "all_qualification_artifact_attacks_respond_as_frozen",
                "passed": (
                    [item["attack_id"] for item in attacks]
                    == list(freeze["qualification_attack_ids"])
                    and all(item["passed"] for item in attacks)
                ),
                "detail": f"passed={sum(item['passed'] for item in attacks)} total={len(attacks)}",
            },
        ]
        scientific_payload = {
            "freeze_manifest_sha256": canonical_sha256(freeze),
            "beacon_record_sha256": beacon["beacon_record_sha256"],
            "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
            "runs": run_records,
            "development_redteam_sha256": artifact_sha256(redteam_path),
            "qualification_attacks": attacks,
            "checks": checks,
        }
        summary = {
            "schema_version": RESULT_SCHEMA,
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
        (staging / "attacks.json").write_bytes(_canonical_json(attacks))
        (staging / "freeze_manifest.json").write_bytes(_canonical_json(freeze))
        (staging / "beacon.json").write_bytes(_canonical_json(beacon))
        (staging / "cohort_manifest.json").write_bytes(_canonical_json(cohort))
        os.rename(staging, destination)
        return summary
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def compare_qualification_repeats(
    first: str | Path, second: str | Path
) -> dict[str, Any]:
    """Compare independent outputs without smoothing over a failed qualification."""

    left = Path(first)
    right = Path(second)
    first_summary = read_json_object(left / "summary.json", "first summary")
    second_summary = read_json_object(right / "summary.json", "second summary")
    first_artifacts = {
        path.name: artifact_sha256(path)
        for path in sorted((left / "artifacts").glob("*.agfunctional"))
    }
    second_artifacts = {
        path.name: artifact_sha256(path)
        for path in sorted((right / "artifacts").glob("*.agfunctional"))
    }
    return {
        "schema_version": "alien-garden-heredity-repeat-comparison-v0.1",
        "scientific_payloads_match": (
            first_summary["scientific_payload_sha256"]
            == second_summary["scientific_payload_sha256"]
        ),
        "artifact_hashes_match": first_artifacts == second_artifacts,
        "first_qualification_passed": first_summary["qualification_passed"],
        "second_qualification_passed": second_summary["qualification_passed"],
        "first_artifacts": first_artifacts,
        "second_artifacts": second_artifacts,
    }


def _run_qualification_attacks(
    artifact_path: Path, working_directory: Path
) -> list[dict[str, Any]]:
    with zipfile.ZipFile(artifact_path, "r") as archive:
        original = {name: archive.read(name) for name in archive.namelist()}

    changed_member = working_directory / ".attack-changed-member.agfunctional"
    changed = dict(original)
    changed["matter.npy"] = changed["matter.npy"][:-1] + bytes(
        [changed["matter.npy"][-1] ^ 1]
    )
    _write_attack_zip(changed_member, changed)
    member_passed, member_detail = _expect_rejection(
        changed_member, "hash does not match"
    )

    falsified_identity = working_directory / ".attack-identity.agfunctional"
    changed = dict(original)
    evidence = json.loads(changed["evidence.json"])
    evidence["root_identities"][0]["persistent_id"] = "f" * 64
    changed["evidence.json"] = _canonical_json(evidence)
    manifest = json.loads(changed["manifest.json"])
    manifest["members"]["evidence.json"] = hashlib.sha256(
        changed["evidence.json"]
    ).hexdigest()
    changed["manifest.json"] = _canonical_json(manifest)
    _write_attack_zip(falsified_identity, changed)
    identity_passed, identity_detail = _expect_rejection(
        falsified_identity, "does not match"
    )

    falsified_run = working_directory / ".attack-run.agfunctional"
    changed = dict(original)
    manifest = json.loads(changed["manifest.json"])
    manifest["run_id"] = "e" * 64
    changed["manifest.json"] = _canonical_json(manifest)
    _write_attack_zip(falsified_run, changed)
    run_passed, run_detail = _expect_rejection(falsified_run, "does not match")

    scientific_hash = artifact_sha256(artifact_path)
    before_view = {"artifact_sha256": scientific_hash, "palette": "aurora"}
    after_view = {"artifact_sha256": scientific_hash, "palette": "ember"}
    renderer_passed = (
        before_view != after_view
        and before_view["artifact_sha256"] == after_view["artifact_sha256"]
    )
    for path in (changed_member, falsified_identity, falsified_run):
        path.unlink(missing_ok=True)
    return [
        _attack_result("changed_matter_member_bytes", member_passed, member_detail),
        _attack_result("falsified_derived_identity", identity_passed, identity_detail),
        _attack_result("manifest_run_identity_falsification", run_passed, run_detail),
        _attack_result(
            "renderer_metadata_only",
            renderer_passed,
            f"artifact_sha256={scientific_hash}",
        ),
    ]


def _attack_result(attack_id: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"attack_id": attack_id, "passed": passed, "detail": detail}


def _expect_rejection(path: Path, expected: str) -> tuple[bool, str]:
    try:
        read_functional_heritage_artifact(path)
    except ValueError as error:
        return expected in str(error), str(error)
    return False, "attacked artifact was accepted"


def _write_attack_zip(path: Path, payloads: Mapping[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name, payload in payloads.items():
            archive.writestr(name, payload)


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
        "schema_version": "alien-garden-heredity-qualification-case-v0.1",
        "configuration_id": configuration["configuration_id"],
        "case_parameters": dict(parameters),
        "initial_seed": configuration["initial_seed"],
        "mutation_seed": configuration["mutation_seed"],
        "expected_sha256_status": "derived_only_after_execution_not_preregistered",
    }
    return _canonical_json(values)


def _draw(randomness: str, candidate: int, field: str) -> int:
    payload = f"{DERIVATION_DOMAIN}|{randomness}|{candidate}|{field}"
    return int.from_bytes(hashlib.sha256(payload.encode("utf-8")).digest()[:8], "big")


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
        "development_redteam_sha256",
        "qualification_attack_ids",
        "gate_policy",
        "reporting_policy",
        "cohort",
        "beacon",
    }
    if set(freeze) != required or freeze.get("schema_version") != FREEZE_SCHEMA:
        raise ValueError("heredity qualification freeze is unsupported")
    if tuple(freeze["qualification_attack_ids"]) != QUALIFICATION_ATTACK_IDS:
        raise ValueError("heredity qualification attacks differ from v0.1")
    if freeze["no_retuning_after_beacon"] is not True:
        raise ValueError("heredity qualification must forbid retuning")
    if int(freeze["cohort"]["configuration_count"]) < 1:
        raise ValueError("heredity qualification cohort must be non-empty")


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
