from __future__ import annotations

import json

import numpy as np
import pytest

from alien_garden import FlowLeniaConfig, WorldState
from alien_garden.trajectory import write_trajectory
from alien_garden.viewer import build_static_viewer


def test_viewer_build_uses_validated_artifact_values(tmp_path) -> None:
    artifact_path = tmp_path / "tiny.agtraj"
    output_path = tmp_path / "viewer"
    fields = np.zeros((2, 32, 32), dtype=np.float32)
    fields[0, 12:15, 11:14] = 0.25
    fields[1, 14:17, 13:16] = 0.5
    states = (
        WorldState(step=0, fields=fields),
        WorldState(step=8, fields=np.roll(fields, 1, axis=2)),
    )
    case_document = json.dumps(
        {
            "case_id": "tiny_viewer_case",
            "provenance": {"proof_boundary": "Observed only; no lineage claims."},
        }
    ).encode()
    write_trajectory(
        artifact_path,
        case_document=case_document,
        config=FlowLeniaConfig(height=32, width=32, channels=2, kernel_radius=7),
        states=states,
    )

    build_static_viewer(artifact_path, output_path, pixel_scale=1)

    viewer_data = json.loads((output_path / "data" / "run.json").read_text())
    assert viewer_data["case_id"] == "tiny_viewer_case"
    assert viewer_data["frames"][1]["step"] == 8
    assert viewer_data["frames"][1]["state_sha256"] == states[1].state_sha256
    assert (output_path / "index.html").is_file()
    assert (output_path / "styles.css").is_file()
    assert (output_path / "app.js").is_file()
    assert (output_path / "data" / "frames" / "step-0008-combined.png").is_file()

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        build_static_viewer(artifact_path, output_path)
