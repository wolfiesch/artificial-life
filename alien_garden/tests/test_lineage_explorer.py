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
from alien_garden.identity import load_identity_tracking_spec
from alien_garden.lineage import load_lineage_spec
from alien_garden.lineage_explorer import build_lineage_explorer


PROJECT = Path(__file__).parents[1]


def _artifact(path: Path, *, qualification_case: bool = False) -> Path:
    behavior_case = json.loads(
        (PROJECT / "configs/reference_world.json").read_text(encoding="utf-8")
    )
    if qualification_case:
        behavior_case["generated"] = {
            "schema_version": "alien-garden-heredity-qualification-case-v0.1"
        }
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
        behavior_case_document=(
            json.dumps(behavior_case, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode(),
    )
    return write_functional_heritage_artifact(path, artifact)


def test_builds_real_lineage_data_and_no_clobber_site(tmp_path: Path) -> None:
    source = _artifact(tmp_path / "pedigree.agfunctional")
    site = build_lineage_explorer(source, tmp_path / "site", pixel_scale=1)
    data = json.loads((site / "data/lineage.json").read_text(encoding="utf-8"))
    build = json.loads((site / "build.json").read_text(encoding="utf-8"))

    assert {"index.html", "styles.css", "app.js", "build.json"}.issubset(
        path.name for path in site.iterdir()
    )
    assert len(data["nodes"]) == 7
    assert max(node["generation"] for node in data["nodes"]) == 3
    assert len(data["checkpoints"]) == 5
    assert len(data["gates"]) == 9
    assert all(gate["passed"] for gate in data["gates"])
    assert data["summary"]["natural_reproduction_or_heredity_supported"] is False
    assert data["presentation_context"] == {
        "evidence_label": "Controlled pedigree",
        "lineage_title": "Observed depth-3 packet lineage",
        "qualification_case": False,
    }
    assert build["source_artifact_sha256"] == data["source_artifact"]["sha256"]
    assert all(
        (site / checkpoint["image_url"]).is_file() for checkpoint in data["checkpoints"]
    )
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        build_lineage_explorer(source, site)


def test_labels_unseen_qualification_artifact_without_overclaiming(
    tmp_path: Path,
) -> None:
    source = _artifact(tmp_path / "qualification.agfunctional", qualification_case=True)
    site = build_lineage_explorer(
        source, tmp_path / "qualification-site", pixel_scale=1
    )
    data = json.loads((site / "data/lineage.json").read_text(encoding="utf-8"))

    assert data["presentation_context"] == {
        "evidence_label": "Unseen garden run",
        "lineage_title": "Observed depth-3 packet lineage",
        "qualification_case": True,
    }
