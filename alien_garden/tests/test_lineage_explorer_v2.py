from __future__ import annotations

import json
from pathlib import Path

import pytest

from alien_garden.heredity_v2_redteam import HEREDITY_V2_REDTEAM_SCHEMA
from alien_garden.lineage_explorer_v2 import _read_redteam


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
