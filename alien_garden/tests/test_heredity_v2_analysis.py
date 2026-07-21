from __future__ import annotations

import json
from pathlib import Path

import pytest

from alien_garden.controlled_pedigree import build_controlled_functional_pedigree
from alien_garden.functional_heritage import (
    load_functional_heritage_spec,
    write_functional_heritage_artifact,
)
from alien_garden.heredity import load_heritable_parameter_spec
from alien_garden.heredity_qualification import RESULT_SCHEMA
from alien_garden.heredity_v2_analysis import (
    analyze_heredity_v2_identity_replay,
    write_heredity_v2_analysis,
)
from alien_garden.identity import load_identity_tracking_spec
from alien_garden.identity_v2 import load_dominant_identity_tracking_spec
from alien_garden.lineage import load_lineage_spec
from alien_garden.trajectory import artifact_sha256


PROJECT = Path(__file__).parents[1]


def _qualification_directory(path: Path) -> Path:
    artifact = build_controlled_functional_pedigree(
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
    artifact_path = write_functional_heritage_artifact(
        path / "artifacts" / "controlled.agfunctional", artifact
    )
    summary = {
        "schema_version": RESULT_SCHEMA,
        "scientific_payload_sha256": "a" * 64,
        "qualification_passed": False,
        "runs": [
            {
                "configuration_id": "controlled",
                "status": "completed",
                "artifact": "artifacts/controlled.agfunctional",
                "artifact_sha256": artifact_sha256(artifact_path),
                "run_id": artifact.run_id,
                "summary": artifact.evidence["summary"],
                "gates": artifact.evidence["gates"],
            },
            {
                "configuration_id": "source_error",
                "status": "error",
                "case_sha256": "b" * 64,
                "error": "no component",
            },
        ],
    }
    (path / "summary.json").write_text(
        json.dumps(summary, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    return path


def test_identity_only_analysis_is_deterministic_strict_and_no_clobber(
    tmp_path: Path,
) -> None:
    qualification = _qualification_directory(tmp_path / "qualification")
    specification = load_dominant_identity_tracking_spec(
        PROJECT / "configs/identity_tracking_v0.2.json"
    )

    first = analyze_heredity_v2_identity_replay(qualification, specification)
    second = analyze_heredity_v2_identity_replay(qualification, specification)

    assert first == second
    assert first["scientific_payload_sha256"] == second["scientific_payload_sha256"]
    assert first["aggregate"]["source_run_count"] == 2
    assert first["aggregate"]["analyzed_run_count"] == 1
    assert first["aggregate"]["source_error_count"] == 1
    analyzed = first["runs"][0]
    assert analyzed["v2_identity_replay"]["maximum_generation_depth"] == 3
    assert analyzed["v2_identity_replay"]["accepted_merge_or_complex_edge_count"] > 0
    assert not analyzed["v2_identity_replay"][
        "clean_identity_depth_requirement_reached"
    ]
    assert analyzed["changes_source_scientific_state"] is False
    assert analyzed["natural_reproduction_or_heredity_supported"] is False

    output = write_heredity_v2_analysis(tmp_path / "analysis.json", first)
    assert json.loads(output.read_text(encoding="utf-8")) == first
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_heredity_v2_analysis(output, first)


def test_identity_only_analysis_rejects_artifact_path_escape(tmp_path: Path) -> None:
    qualification = _qualification_directory(tmp_path / "qualification")
    summary_path = qualification / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["runs"][0]["artifact"] = "../outside.agfunctional"
    summary_path.write_text(
        json.dumps(summary, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must stay inside"):
        analyze_heredity_v2_identity_replay(
            qualification,
            load_dominant_identity_tracking_spec(
                PROJECT / "configs/identity_tracking_v0.2.json"
            ),
        )
