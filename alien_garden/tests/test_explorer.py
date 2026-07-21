from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from alien_garden.exploration import ExpeditionSpec, NumericRange, run_expedition
from alien_garden.explorer import (
    BUILD_SCHEMA,
    DISCOVERY_SCHEMA,
    EXPLORER_DATA_SCHEMA,
    build_explorer_site,
)

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "configs/reference_world.json"


def _canonical(values: object) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _workspace(tmp_path: Path) -> tuple[Path, Path]:
    values = json.loads(REFERENCE.read_text(encoding="utf-8"))
    values["run"] = {
        "steps": 1,
        "checkpoints": [0, 1],
        "expected_sha256": {"0": "0" * 64, "1": "1" * 64},
    }
    reference = tmp_path / "reference.json"
    reference.write_bytes(_canonical(values))
    spec = ExpeditionSpec(
        name="explorer-test",
        reference_case_id=values["case_id"],
        reference_case_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
        seed=808,
        budget=2,
        archive_capacity=2,
        parameter_ranges={
            "initial_state.amplitude": NumericRange(0.25, 0.55),
            "rule.temperature": NumericRange(0.45, 0.85),
        },
    )
    workspace = tmp_path / "workspace"
    run_expedition(workspace, spec, reference)
    return workspace, reference


def test_explorer_site_publishes_validated_raw_fields_and_provenance(
    tmp_path: Path,
) -> None:
    workspace, _ = _workspace(tmp_path)

    site = build_explorer_site(workspace, tmp_path / "site")
    archive = json.loads((site / "data/archive.json").read_text(encoding="utf-8"))
    build = json.loads((site / "build.json").read_text(encoding="utf-8"))

    assert archive["schema_version"] == EXPLORER_DATA_SCHEMA
    assert build["schema_version"] == BUILD_SCHEMA
    assert build["candidate_count"] == 2
    assert {
        "index.html",
        "styles.css",
        "living_renderer.js",
        "app.js",
    }.issubset(build["files"])
    assert len(archive["records"]) == 2
    for record in archive["records"]:
        assert (site / record["thumbnail_url"]).is_file()
        discovery_path = site / record["discovery_url"]
        discovery = json.loads(discovery_path.read_text(encoding="utf-8"))
        assert discovery["schema_version"] == DISCOVERY_SCHEMA
        assert discovery["candidate"]["candidate_id"] == record["candidate_id"]
        assert discovery["run"]["provenance"]["backend"] == "numpy_optimized"
        world = discovery["world"]
        expected_matter_bytes = world["channels"] * world["height"] * world["width"] * 4
        expected_resource_bytes = world["height"] * world["width"] * 4
        for frame in discovery["frames"]:
            assert (site / frame["matter_url"]).stat().st_size == expected_matter_bytes
            assert (
                site / frame["resource_url"]
            ).stat().st_size == expected_resource_bytes

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        build_explorer_site(workspace, site)
