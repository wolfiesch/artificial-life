from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from alien_garden.qualification import run_cross_system_qualification_cohort


def _cohort() -> dict:
    value = {
        "schema_version": "cross-system-causal-qualification-cohort-v0.1",
        "cohort_manifest_sha256": "placeholder",
        "alien_garden": {
            "steps": 4,
            "expected_steps": [0, 1, 2, 3, 4],
            "fixed_parameters": {
                "resource": "nutrient",
                "input_step": 1,
                "capacity": 0.05,
            },
            "configurations": [
                {
                    "configuration_id": "alien-qualification-test",
                    "seeds": [707],
                    "ecology_parameters": {
                        "input_amount_per_cell": 0.008,
                        "consumption_rate": 0.012,
                        "regeneration_rate": 0.08,
                        "loss_rate": 0.025,
                        "matter_growth_rate": 0.015,
                        "matter_growth_cap": 0.0012,
                        "coupling_activation_step": 3,
                    },
                }
            ],
        },
    }
    return value


def test_alien_qualification_producer_is_artifact_only_and_no_clobber(
    tmp_path: Path,
) -> None:
    cohort = _cohort()
    cohort_path = tmp_path / "cohort.json"
    cohort_path.write_text(json.dumps(cohort), encoding="utf-8")
    output = tmp_path / "alien"
    summary = run_cross_system_qualification_cohort(cohort_path, output)

    assert summary["schema_version"] == "cross-system-alien-generation-v0.1"
    assert summary["cohort_manifest_sha256"] == "placeholder"
    assert summary["artifact_count"] == 3
    assert len(list((output / "exchange").glob("*.alifetraj"))) == 3
    for path in (output / "exchange").glob("*.alifetraj"):
        with zipfile.ZipFile(path) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        assert manifest["source"]["project_id"] == "alien_garden"
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_cross_system_qualification_cohort(cohort_path, output)
