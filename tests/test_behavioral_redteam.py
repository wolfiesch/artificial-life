from __future__ import annotations

import json
from pathlib import Path

import pytest

from amst.behavioral_redteam import V2_EXPECTED_OUTCOMES, run_behavioral_redteam
from amst.evogrid import BASELINE_WORLD_CONFIG
from amst.metrics.behavioral import evogrid_behavioral_metrics_v2


def test_behavioral_redteam_preserves_resistance_and_limitations(
    tmp_path: Path,
) -> None:
    output = tmp_path / "behavioral-redteam"
    attacks, checks = run_behavioral_redteam(
        output,
        fixture_seed=101,
        search_seeds=(1001, 1002),
        world_configs=(BASELINE_WORLD_CONFIG,),
    )
    assert len(attacks) == 8
    assert all(attack["matched_expected_outcome"] for attack in attacks)
    assert all(check["passed"] for check in checks)
    outcomes = {attack["attack_id"]: attack["observed_outcome"] for attack in attacks}
    assert outcomes == {
        "sampling_alias_hidden_burst": "limitation_exposed",
        "two_regime_oscillation": "resisted",
        "fixed_spatial_scramble": "resisted",
        "event_log_missing_shift": "rejected_invalid_evidence",
        "event_log_multiple_shifts": "rejected_invalid_evidence",
        "event_shift_retiming_without_state_change": "limitation_exposed",
        "event_reward_falsification": "limitation_exposed",
        "bounded_valid_nonadaptive_score_search": "resisted",
    }
    summary = json.loads((output / "summary.json").read_text())
    assert summary["resisted_attack_count"] == 3
    assert summary["rejected_invalid_evidence_count"] == 2
    assert summary["exposed_limitation_count"] == 3
    assert summary["failed_check_count"] == 0
    assert (output / "attacks.json").exists()
    assert (output / "checks.json").exists()
    assert (output / "report.md").exists()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_behavioral_redteam(
            output,
            fixture_seed=101,
            search_seeds=(1001,),
            world_configs=(BASELINE_WORLD_CONFIG,),
        )


def test_behavioral_redteam_config_matches_declared_outcomes(tmp_path: Path) -> None:
    output = tmp_path / "behavioral-redteam-config"
    attacks, _ = run_behavioral_redteam(
        output,
        fixture_seed=101,
        search_seeds=(1001,),
        world_configs=(BASELINE_WORLD_CONFIG,),
    )
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/redteam/behavioral_v0.1.json").read_text())
    assert config["suite_id"] == "behavioral-redteam-v0.1"
    assert config["fixture_seed"] == 101
    assert config["expected_outcomes"] == {
        attack["attack_id"]: attack["expected_outcome"] for attack in attacks
    }


def test_v2_behavioral_redteam_closes_v1_exposures(tmp_path: Path) -> None:
    output = tmp_path / "behavioral-redteam-v2"
    attacks, checks = run_behavioral_redteam(
        output,
        fixture_seed=101,
        search_seeds=(1001,),
        world_configs=(BASELINE_WORLD_CONFIG,),
        metrics=evogrid_behavioral_metrics_v2(),
        expected_outcomes=V2_EXPECTED_OUTCOMES,
        schema_version="behavioral-redteam-v0.2",
    )
    assert all(check["passed"] for check in checks)
    assert all(attack["observed_outcome"] != "limitation_exposed" for attack in attacks)
    outcomes = {attack["attack_id"]: attack["observed_outcome"] for attack in attacks}
    assert outcomes["sampling_alias_hidden_burst"] == "resisted"
    assert outcomes["event_shift_retiming_without_state_change"] == (
        "rejected_invalid_evidence"
    )
    assert outcomes["event_reward_falsification"] == "rejected_invalid_evidence"

    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/redteam/behavioral_v0.2.json").read_text())
    assert config["expected_outcomes"] == V2_EXPECTED_OUTCOMES
