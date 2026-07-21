from __future__ import annotations

import json
from pathlib import Path

from alien_garden.cli import main


def test_cli_defaults_to_project_info(capsys) -> None:
    assert main([]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["project"] == "Alien Garden"
    assert "validated .agtraj recording" in payload["implemented"]


def test_cli_builds_and_revalidates_functional_pedigree(tmp_path: Path, capsys) -> None:
    output = tmp_path / "pedigree.agfunctional"

    assert main(["build-functional-fixture", "--output", str(output)]) == 0
    built = json.loads(capsys.readouterr().out)
    assert built["controlled_functional_inheritance_supported"] is True
    assert built["natural_reproduction_or_heredity_supported"] is False
    assert built["maximum_generation_depth"] == 3

    assert main(["inspect-functional-heritage", str(output)]) == 0
    inspected = json.loads(capsys.readouterr().out)
    assert inspected["artifact_sha256"] == built["artifact_sha256"]
    assert inspected["failed_gate_count"] == 0


def test_cli_runs_and_revalidates_functional_redteam(tmp_path: Path, capsys) -> None:
    output = tmp_path / "redteam.json"

    assert main(["redteam-functional-heritage", "--output", str(output)]) == 0
    built = json.loads(capsys.readouterr().out)
    assert built["redteam_passed"] is True
    assert built["attack_count"] == 11
    assert built["failed_attack_count"] == 0

    assert main(["inspect-functional-redteam", str(output)]) == 0
    inspected = json.loads(capsys.readouterr().out)
    assert inspected["report_sha256"] == built["report_sha256"]
    assert inspected["passed_attack_count"] == 11


def test_cli_builds_lineage_explorer(tmp_path: Path, capsys) -> None:
    artifact = tmp_path / "pedigree.agfunctional"
    site = tmp_path / "lineage-site"
    assert main(["build-functional-fixture", "--output", str(artifact)]) == 0
    capsys.readouterr()

    assert main(["build-lineage-explorer", str(artifact), "--output", str(site)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert Path(payload["explorer"]) == site
    assert (site / "data/lineage.json").is_file()
