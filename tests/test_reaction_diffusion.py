from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from amst.lab import ArtifactCatalog
from amst.reaction_diffusion import CONDITIONS
from amst.reaction_diffusion import run_reaction_diffusion
from amst.reaction_diffusion import write_reaction_diffusion_artifact


def test_reaction_diffusion_is_reproducible_and_continuous() -> None:
    first = run_reaction_diffusion(CONDITIONS[0], 101, size=32, steps=24)
    second = run_reaction_diffusion(CONDITIONS[0], 101, size=32, steps=24)

    assert first.state_sha256 == second.state_sha256
    assert first.event_sha256 == second.event_sha256
    assert first.states.shape == (24, 32, 32)
    assert first.states.dtype == np.uint16
    assert len(np.unique(first.states[-1])) > 32
    assert first.frames is not None
    assert first.frames.shape == (16, 32, 32, 3)
    assert set(first.labels.values()) == {"not_applicable", "unknown"}


def test_reaction_diffusion_artifact_uses_continuous_lab_adapter(
    tmp_path: Path,
) -> None:
    output = tmp_path / "reaction-diffusion"
    trajectories = write_reaction_diffusion_artifact(
        output,
        (101,),
        size=32,
        steps=24,
    )
    assert len(trajectories) == len(CONDITIONS)
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert summary["schema_version"] == "reaction-diffusion-panel-v0.1"
    assert summary["error_metric_result_count"] == 0

    catalog = ArtifactCatalog((output,))
    listing = catalog.catalog()
    assert listing["experiments"] == [
        {
            "experiment_id": "reaction_diffusion",
            "display_name": "Reaction–Diffusion",
            "adapter_id": "reaction-diffusion-artifact-v0.1",
            "run_count": 3,
            "viewport_kinds": ["continuous-field"],
        }
    ]
    reference = listing["runs"][0]["ref"]
    view = catalog.run_view(reference)
    assert view["viewport"]["kind"] == "continuous-field"
    assert view["viewport"]["dimensions"] == [32, 32]
    assert view["viewport"]["transport"] == "raw-little-endian-v0.1"
    assert view["viewport"]["frames"] == []
    assert view["viewport"]["value_range"] == [0, 65535]
    assert {chart["chart_id"] for chart in view["charts"]} == {
        "mean_activity",
        "spatial_variance",
        "temporal_change",
    }
    assert view["capabilities"]["genealogy_summary"] is False
    assert "not organisms" in view["inspection"]["per_cell_ancestry_reason"]

    run_id = view["identity"]["run_id"]
    manifest_path = output / "fixtures" / run_id / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    transport = manifest["state_transport"]
    assert transport["kind"] == "npz-chunks-v0.1"
    assert transport["directory"] == "state_chunks"
    assert transport["chunk_size"] == 16
    assert transport["chunk_count"] == 2
    assert not (output / "fixtures" / run_id / "states.npz").exists()
    assert [(item["start"], item["end"]) for item in transport["chunks"]] == [
        (0, 16),
        (16, 24),
    ]
    reconstructed = np.concatenate(
        [
            catalog.frame_chunk(reference, start, min(16, 24 - start))
            for start in (0, 16)
        ]
    )
    expected = next(item.states for item in trajectories if item.run_id == run_id)
    np.testing.assert_array_equal(reconstructed, expected)

    first_chunk = output / "fixtures" / run_id / "state_chunks" / "chunk-000000.npz"
    np.savez_compressed(first_chunk, states=np.zeros_like(expected[:16]))
    with pytest.raises(ValueError, match="failed integrity check"):
        catalog.frame_chunk(reference, 0, 1)

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_reaction_diffusion_artifact(output, (101,), size=32, steps=24)
