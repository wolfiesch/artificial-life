from __future__ import annotations

import json
from pathlib import Path

from alien_garden.heredity_v2_cli import main


PROJECT = Path(__file__).parents[1]


def _write(path: Path, values: object) -> Path:
    path.write_text(json.dumps(values, sort_keys=True) + "\n", encoding="utf-8")
    return path


def test_cli_runs_verifies_and_refuses_to_clobber(tmp_path: Path, capsys) -> None:
    run_spec = json.loads(
        (PROJECT / "configs/natural_functional_run_v0.1.json").read_bytes()
    )
    run_spec.update({"steps": 2, "checkpoints": [0, 1, 2]})
    lineage_spec = json.loads(
        (PROJECT / "configs/lineage_observation_v0.1.json").read_bytes()
    )
    lineage_spec["minimum_component_cells"] = 100_000
    output = tmp_path / "empty.agheredity2"
    arguments = [
        "run",
        "--case",
        str(PROJECT / "configs/reference_world.json"),
        "--run-spec",
        str(_write(tmp_path / "run.json", run_spec)),
        "--functional-spec",
        str(PROJECT / "configs/natural_functional_heritage_v0.1.json"),
        "--parameter-spec",
        str(PROJECT / "configs/heritable_parameters_v0.1.json"),
        "--identity-spec",
        str(PROJECT / "configs/identity_tracking_v0.2.json"),
        "--lineage-spec",
        str(_write(tmp_path / "lineage.json", lineage_spec)),
        "--output",
        str(output),
    ]

    assert main(arguments) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["summary"]["empty_component_steps"] == [0, 1, 2]
    assert main(["verify", str(output)]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["independent_replay_matched"] is True
    assert main(arguments) == 2
    assert "refusing to overwrite" in json.loads(capsys.readouterr().err)["error"]
