from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from alien_garden import ExperimentSpec, execute_experiment, export_run_artifact
from alien_garden.cli import main
from alien_garden.provenance import RunProvenance
from alien_garden.run_artifact import write_run_artifact

PROJECT = Path(__file__).parents[1]
CASE_PATH = PROJECT / "configs/reference_world.json"


def _source_run(tmp_path):
    case_document = CASE_PATH.read_bytes()
    spec = ExperimentSpec(
        case_id="two_channel_teardrop_v0.1",
        case_sha256=hashlib.sha256(case_document).hexdigest(),
        condition="exchange_control",
        seed=101,
        steps=4,
        checkpoints=(0, 2, 4),
    )
    provenance = RunProvenance(
        run_id=spec.run_id,
        source_revision="test-revision",
        source_dirty=False,
    )
    run = execute_experiment(spec, CASE_PATH, provenance=provenance)
    path = tmp_path / "source.agrun"
    write_run_artifact(path, run)
    return run, path


def test_alien_garden_exports_neutral_scientific_artifact(tmp_path) -> None:
    run, source = _source_run(tmp_path)
    destination = tmp_path / "run.alifetraj"
    export_run_artifact(source, destination)

    with zipfile.ZipFile(destination, "r") as archive:
        assert set(archive.namelist()) == {
            "manifest.json",
            "configuration.json",
            "states.npy",
            "environment.npy",
            "events.json",
        }
        manifest = json.loads(archive.read("manifest.json"))
        states = np.load(io.BytesIO(archive.read("states.npy")), allow_pickle=False)
        environment = np.load(
            io.BytesIO(archive.read("environment.npy")), allow_pickle=False
        )

    assert manifest["artifact_schema"] == "alife-trajectory-exchange-v0.1"
    assert manifest["source"]["project_id"] == "alien_garden"
    assert manifest["source"]["source_revision"] == "test-revision"
    assert manifest["claims"] == {
        key: "unknown" for key in ("A", "E", "H", "M", "N", "R", "S")
    }
    assert states.shape == (3, 2, 128, 128)
    assert environment.shape == (3, 1, 128, 128)
    assert np.array_equal(states, np.stack([state.fields for state in run.states]))
    assert np.array_equal(
        environment[:, 0], np.stack([state.field for state in run.resource_states])
    )


def test_alien_garden_exchange_is_deterministic_and_no_clobber(tmp_path) -> None:
    _, source = _source_run(tmp_path)
    first = tmp_path / "first.alifetraj"
    second = tmp_path / "second.alifetraj"
    export_run_artifact(source, first)
    export_run_artifact(source, second)
    assert first.read_bytes() == second.read_bytes()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        export_run_artifact(source, first)


def test_alien_garden_cli_exports_exchange_artifact(tmp_path, capsys) -> None:
    _, source = _source_run(tmp_path)
    destination = tmp_path / "cli.alifetraj"
    assert main(["export-exchange", str(source), "--output", str(destination)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "alife-trajectory-exchange-v0.1"
    assert destination.is_file()
