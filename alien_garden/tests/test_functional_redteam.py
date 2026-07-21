from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from alien_garden.functional_heritage import load_functional_heritage_spec
from alien_garden.functional_redteam import (
    FUNCTIONAL_REDTEAM_ATTACK_IDS,
    read_functional_redteam,
    run_functional_redteam,
)
from alien_garden.heredity import load_heritable_parameter_spec
from alien_garden.identity import load_identity_tracking_spec
from alien_garden.lineage import load_lineage_spec


PROJECT = Path(__file__).parents[1]


def _run(output: Path) -> Path:
    return run_functional_redteam(
        output=output,
        functional_specification=load_functional_heritage_spec(
            PROJECT / "configs/functional_heritage_v0.1.json"
        ),
        parameter_specification=load_heritable_parameter_spec(
            PROJECT / "configs/heritable_parameters_v0.1.json"
        ),
        identity_specification=load_identity_tracking_spec(
            PROJECT / "configs/controlled_pedigree_identity_v0.1.json"
        ),
        lineage_specification=load_lineage_spec(
            PROJECT / "configs/controlled_pedigree_lineage_v0.1.json"
        ),
        behavior_case_document=(PROJECT / "configs/reference_world.json").read_bytes(),
    )


def test_visible_redteam_passes_all_named_attacks_and_replays_exactly(
    tmp_path: Path,
) -> None:
    first = _run(tmp_path / "first.json")
    second = _run(tmp_path / "second.json")
    report = read_functional_redteam(first)

    assert report["summary"] == {
        "attack_count": 11,
        "passed_attack_count": 11,
        "failed_attack_count": 0,
        "redteam_passed": True,
    }
    assert tuple(attack["attack_id"] for attack in report["attacks"]) == (
        FUNCTIONAL_REDTEAM_ATTACK_IDS
    )
    assert first.read_bytes() == second.read_bytes()
    assert (
        hashlib.sha256(first.read_bytes()).hexdigest()
        == hashlib.sha256(second.read_bytes()).hexdigest()
    )
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        _run(first)


def test_redteam_reader_rejects_a_forged_summary(tmp_path: Path) -> None:
    source = _run(tmp_path / "source.json")
    report = json.loads(source.read_text(encoding="utf-8"))
    report["summary"]["passed_attack_count"] = 10
    forged = tmp_path / "forged.json"
    forged.write_text(
        json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="summary does not match"):
        read_functional_redteam(forged)
