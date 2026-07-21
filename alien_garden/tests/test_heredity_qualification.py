from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from alien_garden.functional_heritage import load_functional_heritage_spec
from alien_garden.functional_redteam import run_functional_redteam
from alien_garden.heredity import load_heritable_parameter_spec
from alien_garden.heredity_qualification import (
    QUALIFICATION_ATTACK_IDS,
    compare_qualification_repeats,
    derive_heredity_cohort,
    fetch_beacon_record,
    run_heredity_qualification,
    verify_beacon_record,
)
from alien_garden.heredity_qualification_cli import main as qualification_main
from alien_garden.identity import load_identity_tracking_spec
from alien_garden.lineage import load_lineage_spec
from alien_garden.trajectory import artifact_sha256


PROJECT = Path(__file__).parents[1]
REPOSITORY = PROJECT.parent


def _beacon(value: int = 7) -> dict:
    signature = bytes([value]) * 96
    randomness = hashlib.sha256(signature).hexdigest()
    responses = [
        {
            "relay": relay,
            "round": 999,
            "randomness": randomness,
            "signature": signature.hex(),
        }
        for relay in ("relay-a", "relay-b", "relay-c")
    ]
    result = {
        "schema_version": "drand-beacon-record-v0.1",
        "chain_hash": "a" * 64,
        "round": 999,
        "randomness": randomness,
        "signature": signature.hex(),
        "relay_responses": responses,
        "retrieved_at_utc": "2099-01-01T00:00:00+00:00",
        "verification_scope": "test fixture",
    }
    from alien_garden.heredity_qualification import canonical_sha256

    result["beacon_record_sha256"] = canonical_sha256(result)
    return result


def _freeze(tmp_path: Path, run_spec_path: Path | None = None) -> dict:
    redteam = run_functional_redteam(
        output=tmp_path / "expected-redteam.json",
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
    frozen_path = PROJECT / "src/alien_garden/natural_functional.py"
    return {
        "schema_version": "alien-garden-heredity-qualification-freeze-v0.1",
        "lane": "qualification_hidden",
        "control_level": "future_public_randomness_after_code_and_gate_freeze",
        "control_boundary": "tuning-withheld public beacon test fixture",
        "no_retuning_after_beacon": True,
        "claim_scope": "active packet qualification; not natural reproduction",
        "frozen_files": {
            "alien_garden/src/alien_garden/natural_functional.py": hashlib.sha256(
                frozen_path.read_bytes()
            ).hexdigest()
        },
        "inputs": {
            "base_case": "configs/reference_world.json",
            "natural_run_spec": str(
                run_spec_path or PROJECT / "configs/natural_functional_run_v0.1.json"
            ),
            "functional_spec": "configs/natural_functional_heritage_v0.1.json",
            "parameter_spec": "configs/heritable_parameters_v0.1.json",
            "identity_spec": "configs/identity_tracking_v0.1.json",
            "lineage_spec": "configs/lineage_observation_v0.1.json",
            "controlled_functional_spec": "configs/functional_heritage_v0.1.json",
            "controlled_identity_spec": "configs/controlled_pedigree_identity_v0.1.json",
            "controlled_lineage_spec": "configs/controlled_pedigree_lineage_v0.1.json",
        },
        "development_redteam_sha256": artifact_sha256(redteam),
        "qualification_attack_ids": list(QUALIFICATION_ATTACK_IDS),
        "gate_policy": {"require_one_all_gate_pass": True},
        "reporting_policy": {
            "retain_every_failed_gate": True,
            "allow_candidate_replacement": False,
        },
        "cohort": {
            "configuration_count": 1,
            "minimum_seed": 1000000000,
            "maximum_seed": 2000000000,
            "excluded_seeds": [101, 202, 303],
            "parameter_values": {
                "initial_state.amplitude": [0.44],
                "rule.concentration_threshold": [1.01],
                "rule.temperature": [0.64],
            },
            "excluded_development_parameter_vectors": [
                {
                    "initial_state.amplitude": 0.45,
                    "rule.concentration_threshold": 1.0,
                    "rule.temperature": 0.65,
                }
            ],
        },
        "beacon": {
            "chain_hash": "a" * 64,
            "target_round": 999,
            "expected_publish_time_utc": "2099-01-01T00:00:00Z",
            "relays": ["relay-a", "relay-b", "relay-c"],
            "verification_scope": "test fixture",
        },
    }


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")


def test_beacon_derivation_is_unique_reproducible_and_outcome_free(
    tmp_path: Path,
) -> None:
    freeze = _freeze(tmp_path)
    first = derive_heredity_cohort(freeze, _beacon(7))
    second = derive_heredity_cohort(freeze, _beacon(7))
    changed = derive_heredity_cohort(freeze, _beacon(8))

    assert first == second
    assert first["cohort_manifest_sha256"] != changed["cohort_manifest_sha256"]
    assert first["performance_based_filtering"] is False
    assert first["replacement_after_outcome"] is False
    assert first["configurations"][0]["initial_seed"] not in {101, 202, 303}

    tampered = dict(_beacon(7))
    tampered["beacon_record_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="beacon record does not match freeze"):
        derive_heredity_cohort(freeze, tampered)


def test_fetch_assigns_record_hash_before_running_strict_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    freeze = _freeze(tmp_path)
    freeze["beacon"]["expected_publish_time_utc"] = "2000-01-01T00:00:00Z"
    freeze["beacon"]["relays"] = [
        "https://relay-a.example",
        "https://relay-b.example",
        "https://relay-c.example",
    ]
    signature = bytes([9]) * 96
    response_document = json.dumps(
        {
            "round": 999,
            "randomness": hashlib.sha256(signature).hexdigest(),
            "signature": signature.hex(),
        }
    ).encode()

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self) -> bytes:
            return response_document

    monkeypatch.setattr(
        "alien_garden.heredity_qualification.urllib.request.urlopen",
        lambda request, timeout: Response(),
    )

    record = fetch_beacon_record(freeze)

    assert len(record["beacon_record_sha256"]) == 64
    assert all(check["passed"] for check in verify_beacon_record(freeze, record))


def test_full_workflow_preserves_failure_and_repeats_exactly(tmp_path: Path) -> None:
    run_spec_path = tmp_path / "test-natural-functional-run.json"
    run_spec_path.write_text(
        json.dumps(
            {
                "schema_version": "alien-garden-natural-functional-run-v0.1",
                "steps": 4,
                "checkpoints": [0, 2, 4],
                "initial_packet": [0.5, 0.0],
                "mutation_magnitude": [0.02, 0.0],
                "mutation_seed": 1,
                "backend": "numpy_optimized",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    freeze = _freeze(tmp_path, run_spec_path)
    beacon = _beacon()
    cohort = derive_heredity_cohort(freeze, beacon)
    freeze_path = tmp_path / "freeze.json"
    beacon_path = tmp_path / "beacon.json"
    cohort_path = tmp_path / "cohort.json"
    _write_json(freeze_path, freeze)
    _write_json(beacon_path, beacon)
    _write_json(cohort_path, cohort)

    first = run_heredity_qualification(
        freeze_path=freeze_path,
        beacon_path=beacon_path,
        cohort_path=cohort_path,
        output=tmp_path / "first",
        repository=REPOSITORY,
    )
    second = run_heredity_qualification(
        freeze_path=freeze_path,
        beacon_path=beacon_path,
        cohort_path=cohort_path,
        output=tmp_path / "second",
        repository=REPOSITORY,
    )
    comparison = compare_qualification_repeats(tmp_path / "first", tmp_path / "second")

    assert first["qualification_passed"] is False
    assert first["runs"][0]["status"] == "completed"
    assert first["runs"][0]["summary"]["maximum_generation_depth"] < 3
    assert second["scientific_payload_sha256"] == first["scientific_payload_sha256"]
    assert comparison["scientific_payloads_match"] is True
    assert comparison["artifact_hashes_match"] is True
    assert all(item["passed"] for item in first["qualification_attacks"])
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_heredity_qualification(
            freeze_path=freeze_path,
            beacon_path=beacon_path,
            cohort_path=cohort_path,
            output=tmp_path / "first",
            repository=REPOSITORY,
        )


def test_cli_derives_cohort_and_refuses_to_clobber(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    freeze = _freeze(tmp_path)
    beacon = _beacon()
    freeze_path = tmp_path / "freeze.json"
    beacon_path = tmp_path / "beacon.json"
    output = tmp_path / "cohort.json"
    _write_json(freeze_path, freeze)
    _write_json(beacon_path, beacon)

    arguments = [
        "derive-cohort",
        "--freeze",
        str(freeze_path),
        "--beacon",
        str(beacon_path),
        "--output",
        str(output),
    ]
    assert qualification_main(arguments) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["configuration_count"] == 1
    assert output.is_file()

    assert qualification_main(arguments) == 2
    error = json.loads(capsys.readouterr().err)
    assert "File exists" in error["error"]
