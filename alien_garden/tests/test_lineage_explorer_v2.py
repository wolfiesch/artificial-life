from __future__ import annotations

import json
from pathlib import Path

import pytest

from alien_garden.heredity_v2_redteam import HEREDITY_V2_REDTEAM_SCHEMA
from alien_garden.lineage_explorer_v2 import (
    _read_qualification_evidence,
    _read_redteam,
)


ARTIFACT_SHA256 = "a" * 64


def _report(path: Path, **changes: object) -> Path:
    values = {
        "schema_version": HEREDITY_V2_REDTEAM_SCHEMA,
        "source_artifact_sha256": ARTIFACT_SHA256,
        "attack_count": 2,
        "passed_attack_count": 2,
        "all_attacks_passed": True,
        "attacks": [
            {"attack_id": "changed_result", "passed": True},
            {"attack_id": "forged_identity", "passed": True},
        ],
    }
    values.update(changes)
    path.write_text(json.dumps(values) + "\n", encoding="utf-8")
    return path


def test_redteam_report_must_bind_the_source_and_its_own_counts(
    tmp_path: Path,
) -> None:
    valid = _report(tmp_path / "valid.json")
    assert _read_redteam(valid, ARTIFACT_SHA256)["all_attacks_passed"] is True

    wrong_source = _report(
        tmp_path / "wrong-source.json", source_artifact_sha256="b" * 64
    )
    with pytest.raises(ValueError, match="does not bind"):
        _read_redteam(wrong_source, ARTIFACT_SHA256)

    false_summary = _report(tmp_path / "false-summary.json", all_attacks_passed=False)
    with pytest.raises(ValueError, match="does not bind"):
        _read_redteam(false_summary, ARTIFACT_SHA256)


def test_redteam_report_rejects_malformed_json(tmp_path: Path) -> None:
    malformed = tmp_path / "malformed.json"
    malformed.write_text("not json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="UTF-8 JSON"):
        _read_redteam(malformed, ARTIFACT_SHA256)


def test_qualification_evidence_binds_passing_run_and_exact_repeat(
    tmp_path: Path,
) -> None:
    artifact_name = "unseen.agheredity2"
    redteam = json.loads(_report(tmp_path / "redteam.json").read_text())
    summary = {
        "schema_version": "alien-garden-heredity-qualification-result-v0.2",
        "qualification_passed": True,
        "failed_check_count": 0,
        "passed_check_count": 1,
        "checks": [{"check_id": "complete", "passed": True}],
        "runs": [
            {
                "configuration_id": "unseen-q08",
                "artifact": f"artifacts/{artifact_name}",
                "artifact_sha256": ARTIFACT_SHA256,
                "run_id": "run-123",
                "status": "completed",
                "all_run_gates_passed": True,
                "strict_independent_replay_matched": True,
            }
        ],
        "scientific_payload_sha256": "c" * 64,
        "claim_scope": "mechanically tested localized functional inheritance only",
        "unseen_artifact_redteam": redteam,
    }
    comparison = {
        "schema_version": "alien-garden-heredity-repeat-comparison-v0.2",
        "first_qualification_passed": True,
        "second_qualification_passed": True,
        "scientific_payloads_match": True,
        "artifact_hashes_match": True,
        "first_artifacts": {artifact_name: ARTIFACT_SHA256},
        "second_artifacts": {artifact_name: ARTIFACT_SHA256},
    }
    summary_path = tmp_path / "summary.json"
    comparison_path = tmp_path / "comparison.json"
    summary_path.write_text(json.dumps(summary) + "\n")
    comparison_path.write_text(json.dumps(comparison) + "\n")

    evidence = _read_qualification_evidence(
        summary_path,
        comparison_path,
        source_artifact_name=artifact_name,
        source_artifact_sha256=ARTIFACT_SHA256,
        source_run_id="run-123",
    )

    assert evidence["configuration_id"] == "unseen-q08"
    assert evidence["repeat_exact"] is True
    assert evidence["passing_run_count"] == 1


def test_qualification_evidence_rejects_nonpassing_source(tmp_path: Path) -> None:
    artifact_name = "unseen.agheredity2"
    redteam = json.loads(_report(tmp_path / "redteam.json").read_text())
    summary = {
        "schema_version": "alien-garden-heredity-qualification-result-v0.2",
        "qualification_passed": True,
        "failed_check_count": 0,
        "passed_check_count": 1,
        "checks": [{"check_id": "complete", "passed": True}],
        "runs": [
            {
                "configuration_id": "unseen-q00",
                "artifact": f"artifacts/{artifact_name}",
                "artifact_sha256": ARTIFACT_SHA256,
                "run_id": "run-123",
                "status": "completed",
                "all_run_gates_passed": False,
                "strict_independent_replay_matched": True,
            }
        ],
        "scientific_payload_sha256": "c" * 64,
        "claim_scope": "mechanically tested localized functional inheritance only",
        "unseen_artifact_redteam": redteam,
    }
    summary_path = tmp_path / "summary.json"
    comparison_path = tmp_path / "comparison.json"
    summary_path.write_text(json.dumps(summary))
    comparison_path.write_text("{}")

    with pytest.raises(ValueError, match="not a passing"):
        _read_qualification_evidence(
            summary_path,
            comparison_path,
            source_artifact_name=artifact_name,
            source_artifact_sha256=ARTIFACT_SHA256,
            source_run_id="run-123",
        )
