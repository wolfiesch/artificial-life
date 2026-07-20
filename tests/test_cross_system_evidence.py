from __future__ import annotations

import hashlib
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from amst.cross_system_evidence import (
    REQUIRED_QUALIFICATION_GATE_IDS,
    audit_qualification_evidence,
)
from amst.cross_system_evidence_cli import main as evidence_main
from amst.hashing import canonical_json_sha256


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _generation_directory(
    root: Path, project: str, cohort_hash: str, artifacts: list[tuple[str, bytes]]
) -> tuple[Path, dict[str, str]]:
    directory = root / project
    exchange = directory / "exchange"
    exchange.mkdir(parents=True)
    hashes: dict[str, str] = {}
    records = []
    for index, (condition, payload) in enumerate(artifacts):
        filename = f"{project}-{condition}-{index}.alifetraj"
        path = exchange / filename
        path.write_bytes(payload)
        digest = _file_sha256(path)
        hashes[condition] = digest
        records.append(
            {
                "configuration_id": f"{project}-config",
                "condition_id": condition,
                "seed": index,
                "artifact": f"exchange/{filename}",
                "artifact_sha256": digest,
            }
        )
    summary = {
        "schema_version": (
            "cross-system-evogrid-generation-v0.1"
            if project == "amst"
            else "cross-system-alien-generation-v0.1"
        ),
        "cohort_manifest_sha256": cohort_hash,
        "artifact_count": len(records),
        "artifacts": records,
    }
    summary["scientific_payload_sha256"] = canonical_json_sha256(summary)
    _write_json(directory / "summary.json", summary)
    hashes["summary"] = summary["scientific_payload_sha256"]
    return directory, hashes


def _pair(
    project: str,
    control_hash: str,
    treatment_hash: str,
    *,
    seed: int,
) -> dict:
    state = [{"step": 1, "distance": 0.1}, {"step": 2, "distance": 0.2}]
    environment = [
        {"step": 0, "distance": 0.0},
        {"step": 1, "distance": 0.25},
        {"step": 2, "distance": 0.3},
    ]
    source = {
        "configuration_sha256": "c" * 64,
        "event_sha256": "e" * 64,
        "source_revision": "a" * 40,
        "source_dirty": False,
        "engine": "test",
        "backend": "numpy",
    }
    return {
        "schema_version": "cross-system-causal-result-v0.1",
        "pair_id": f"{project}-pair",
        "source_project_id": project,
        "seed": seed,
        "control": {
            **source,
            "run_id": f"{project}-control",
            "condition_id": "control",
            "artifact_sha256": control_hash,
        },
        "treatment": {
            **source,
            "run_id": f"{project}-treatment",
            "condition_id": "treatment",
            "artifact_sha256": treatment_hash,
        },
        "intervention_step": 1,
        "checkpoint_steps": [0, 1, 2],
        "state_channel_ids": ["matter"],
        "environment_channel_ids": ["resource"],
        "identical_prefix_checkpoint_count": 1,
        "state_divergence": state,
        "terminal_state_divergence": 0.2,
        "mean_post_intervention_state_divergence": 0.15,
        "environment_divergence": environment,
        "terminal_environment_divergence": 0.3,
        "claim_scope": "caused scientific-state divergence relative to a matched control",
    }


def _qualification_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    qualification = tmp_path / "qualification"
    qualification.mkdir()
    signature = bytes([7]) * 48
    randomness = hashlib.sha256(signature).hexdigest()
    relays = ["relay-one", "relay-two", "relay-three"]
    claim_scope = (
        "robust cross-system causal-divergence measurement on the declared "
        "cohorts; not adaptation, evolution, reproduction, heredity, or open-endedness"
    )
    freeze = {
        "schema_version": "cross-system-causal-qualification-freeze-v0.1",
        "lane": "qualification_hidden",
        "no_retuning_after_beacon": True,
        "claim_scope": claim_scope,
        "reporting_policy": {
            "retain_and_report_every_failed_gate": True,
            "rank_absolute_scores_across_systems": False,
            "allow_adaptation_evolution_or_open_endedness_claim": False,
            "allow_retuning_on_this_qualification_cohort": False,
        },
        "cohort": {"excluded_seeds": [101, 202, 303]},
        "beacon": {
            "chain_hash": "test-chain",
            "target_round": 123,
            "relays": relays,
        },
    }
    beacon = {
        "chain_hash": "test-chain",
        "round": 123,
        "randomness": randomness,
        "signature": signature.hex(),
        "relay_responses": [
            {
                "relay": relay,
                "round": 123,
                "randomness": randomness,
                "signature": signature.hex(),
            }
            for relay in relays
        ],
    }
    beacon["beacon_record_sha256"] = canonical_json_sha256(beacon)
    cohort = {
        "schema_version": "cross-system-causal-qualification-cohort-v0.1",
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_chain_hash": beacon["chain_hash"],
        "beacon_round": beacon["round"],
        "beacon_randomness": beacon["randomness"],
        "performance_based_filtering": False,
        "evogrid": {"configurations": [{"seeds": [1]}]},
        "alien_garden": {
            "pair_types": ["test_pair"],
            "configurations": [{"seeds": [2]}],
        },
    }
    cohort["cohort_manifest_sha256"] = canonical_json_sha256(cohort)
    evogrid, evogrid_hashes = _generation_directory(
        tmp_path,
        "amst",
        cohort["cohort_manifest_sha256"],
        [("control", b"evogrid-control"), ("treatment", b"evogrid-treatment")],
    )
    alien, alien_hashes = _generation_directory(
        tmp_path,
        "alien_garden",
        cohort["cohort_manifest_sha256"],
        [("control", b"alien-control"), ("treatment", b"alien-treatment")],
    )
    pairs = [
        _pair("amst", evogrid_hashes["control"], evogrid_hashes["treatment"], seed=1),
        _pair(
            "alien_garden",
            alien_hashes["control"],
            alien_hashes["treatment"],
            seed=2,
        ),
    ]
    checks = [
        {"check_id": check_id, "passed": True, "detail": "test fixture"}
        for check_id in sorted(REQUIRED_QUALIFICATION_GATE_IDS)
    ]
    scientific = {
        "schema_version": "cross-system-causal-qualification-result-v0.1",
        "lane": "qualification_hidden",
        "selection_policy": "evaluation_only",
        "claim_scope": claim_scope,
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_record_sha256": beacon["beacon_record_sha256"],
        "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
        "evogrid_generation_sha256": evogrid_hashes["summary"],
        "alien_generation_sha256": alien_hashes["summary"],
        "expected_pair_count": 2,
        "evaluated_pair_count": 2,
        "evaluation_failures": [],
        "pairs": pairs,
        "checks": checks,
        "passed_check_count": len(checks),
        "failed_check_count": 0,
    }
    scientific["scientific_payload_sha256"] = canonical_json_sha256(scientific)
    summary = {**scientific, "environment": {"python": "test"}}
    _write_json(qualification / "freeze_manifest.json", freeze)
    _write_json(qualification / "beacon.json", beacon)
    _write_json(qualification / "cohort_manifest.json", cohort)
    _write_json(qualification / "pairs.json", pairs)
    _write_json(qualification / "checks.json", checks)
    _write_json(qualification / "summary.json", summary)
    (qualification / "report.md").write_text("# Frozen result\n", encoding="utf-8")
    return qualification, evogrid, alien


def _rewrite_summary(directory: Path, *, pairs: list | None = None, checks: list | None = None) -> None:
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    if pairs is not None:
        summary["pairs"] = pairs
        summary["evaluated_pair_count"] = len(pairs)
        summary["expected_pair_count"] = len(pairs)
        _write_json(directory / "pairs.json", pairs)
    if checks is not None:
        summary["checks"] = checks
        summary["passed_check_count"] = sum(item["passed"] for item in checks)
        summary["failed_check_count"] = sum(not item["passed"] for item in checks)
        _write_json(directory / "checks.json", checks)
    scientific = {
        key: value
        for key, value in summary.items()
        if key not in {"environment", "scientific_payload_sha256"}
    }
    summary["scientific_payload_sha256"] = canonical_json_sha256(scientific)
    _write_json(directory / "summary.json", summary)


def _commit_freeze_and_bind_provenance(
    repository: Path, qualification: Path
) -> tuple[Path, str]:
    freeze_source = repository / "committed_freeze.json"
    shutil.copy2(qualification / "freeze_manifest.json", freeze_source)
    subprocess.run(["git", "init", "-q", str(repository)], check=True)
    subprocess.run(
        ["git", "-C", str(repository), "config", "user.email", "test@example.com"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(repository), "config", "user.name", "Test"], check=True
    )
    subprocess.run(
        ["git", "-C", str(repository), "add", freeze_source.name], check=True
    )
    subprocess.run(
        ["git", "-C", str(repository), "commit", "-q", "-m", "freeze"],
        check=True,
    )
    revision = subprocess.run(
        ["git", "-C", str(repository), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    pairs = json.loads((qualification / "pairs.json").read_text(encoding="utf-8"))
    for pair in pairs:
        for role in ("control", "treatment"):
            pair[role]["source_revision"] = revision
    _rewrite_summary(qualification, pairs=pairs)
    return freeze_source, revision


def test_auditor_writes_complete_valid_receipt_and_refuses_clobber(tmp_path: Path) -> None:
    qualification, evogrid, alien = _qualification_fixture(tmp_path)
    freeze_source, _ = _commit_freeze_and_bind_provenance(tmp_path, qualification)
    repeat = tmp_path / "repeat"
    shutil.copytree(qualification, repeat)
    output = tmp_path / "audit"
    audit = audit_qualification_evidence(
        qualification,
        output,
        evogrid_directory=evogrid,
        alien_directory=alien,
        repeat_directory=repeat,
        freeze_source=freeze_source,
        repository=tmp_path,
        invocation=["amst-cross-system-audit", "--qualification", "qualification"],
    )
    assert audit["evidence_valid"]
    assert audit["audit_complete"]
    assert audit["qualification_passed"]
    assert audit["repeat_matched"]
    assert set(path.name for path in output.iterdir()) == {
        "audit.json",
        "pairs.csv",
        "divergence.svg",
        "report.md",
        "receipt.json",
    }
    svg = (output / "divergence.svg").read_text()
    assert "not a ranking" in svg
    assert svg.count("independent y-scale") == 2
    assert "separate questions" in (output / "report.md").read_text()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        audit_qualification_evidence(qualification, output)


def test_auditor_detects_cross_file_pair_tampering(tmp_path: Path) -> None:
    qualification, _, _ = _qualification_fixture(tmp_path)
    pairs = json.loads((qualification / "pairs.json").read_text())
    pairs[0]["terminal_state_divergence"] = 0.9
    _write_json(qualification / "pairs.json", pairs)
    audit = audit_qualification_evidence(qualification, tmp_path / "audit")
    assert not audit["evidence_valid"]
    assert not next(
        item
        for item in audit["audit_checks"]
        if item["check_id"] == "primary_result_files_match_summary"
    )["passed"]


def test_auditor_preserves_failed_qualification_gate(tmp_path: Path) -> None:
    qualification, _, _ = _qualification_fixture(tmp_path)
    checks = json.loads((qualification / "checks.json").read_text())
    target = next(
        index
        for index, item in enumerate(checks)
        if item["check_id"] == "qualification_seeds_are_disjoint_from_development"
    )
    checks[target] = {
        "check_id": "qualification_seeds_are_disjoint_from_development",
        "passed": False,
        "detail": "overlap=[101]",
    }
    _rewrite_summary(qualification, checks=checks)
    audit = audit_qualification_evidence(qualification, tmp_path / "audit")
    assert audit["evidence_valid"]
    assert not audit["audit_complete"]
    assert not audit["qualification_passed"]
    assert audit["failed_qualification_gates"] == [checks[target]]
    assert "`qualification_seeds_are_disjoint_from_development` | FAIL" in (
        tmp_path / "audit/report.md"
    ).read_text()


def test_auditor_detects_generator_artifact_corruption(tmp_path: Path) -> None:
    qualification, evogrid, alien = _qualification_fixture(tmp_path)
    next((evogrid / "exchange").glob("*.alifetraj")).write_bytes(b"corrupted")
    audit = audit_qualification_evidence(
        qualification,
        tmp_path / "audit",
        evogrid_directory=evogrid,
        alien_directory=alien,
    )
    assert not audit["evidence_valid"]
    assert not next(
        item
        for item in audit["audit_checks"]
        if item["check_id"] == "generator_amst_artifacts_match"
    )["passed"]


def test_auditor_detects_self_consistent_repeat_change(tmp_path: Path) -> None:
    qualification, _, _ = _qualification_fixture(tmp_path)
    repeat = tmp_path / "repeat"
    shutil.copytree(qualification, repeat)
    pairs = json.loads((repeat / "pairs.json").read_text())
    pairs[0]["state_divergence"][-1]["distance"] = 0.3
    pairs[0]["terminal_state_divergence"] = 0.3
    pairs[0]["mean_post_intervention_state_divergence"] = 0.2
    _rewrite_summary(repeat, pairs=pairs)
    audit = audit_qualification_evidence(
        qualification, tmp_path / "audit", repeat_directory=repeat
    )
    assert not audit["evidence_valid"]
    assert not audit["repeat_matched"]
    assert not next(
        item
        for item in audit["audit_checks"]
        if item["check_id"] == "repeat_scientific_payload_matches"
    )["passed"]


def test_auditor_preserves_report_for_malformed_pair_evidence(tmp_path: Path) -> None:
    qualification, _, _ = _qualification_fixture(tmp_path)
    pairs = json.loads((qualification / "pairs.json").read_text())
    del pairs[0]["control"]["artifact_sha256"]
    _rewrite_summary(qualification, pairs=pairs)
    output = tmp_path / "audit"
    audit = audit_qualification_evidence(qualification, output)
    assert not audit["evidence_valid"]
    assert not next(
        item
        for item in audit["audit_checks"]
        if item["check_id"] == "primary_pair_evidence_records_are_complete"
    )["passed"]
    assert (output / "report.md").is_file()
    assert (output / "pairs.csv").is_file()
    assert (output / "divergence.svg").is_file()


def test_cli_records_a_runnable_python_module_command(tmp_path: Path) -> None:
    qualification, _, _ = _qualification_fixture(tmp_path)
    output = tmp_path / "audit"
    arguments = [
        "--qualification",
        str(qualification),
        "--output",
        str(output),
    ]
    assert evidence_main(arguments) == 1
    audit = json.loads((output / "audit.json").read_text(encoding="utf-8"))
    prefix = shlex.join(
        [sys.executable, "-m", "amst.cross_system_evidence_cli"]
    )
    assert audit["invocation"].startswith(prefix + " ")
    assert audit["evidence_valid"]
    assert not audit["audit_complete"]
