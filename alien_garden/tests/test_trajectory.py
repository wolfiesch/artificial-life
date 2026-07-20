from __future__ import annotations

import io
import zipfile

import numpy as np
import pytest

from alien_garden import FlowLeniaConfig, WorldState
from alien_garden.trajectory import artifact_sha256, read_trajectory, write_trajectory


def _states() -> tuple[WorldState, ...]:
    first = np.zeros((2, 32, 32), dtype=np.float32)
    first[0, 4, 5] = 0.25
    first[1, 8, 9] = 0.75
    second = np.roll(first, 1, axis=2)
    return (WorldState(step=0, fields=first), WorldState(step=4, fields=second))


def _case_document() -> bytes:
    return b'{"schema_version":"test-case-v0.1","case_id":"tiny"}\n'


def test_trajectory_round_trip_validates_scientific_state(tmp_path) -> None:
    path = tmp_path / "tiny.agtraj"
    config = FlowLeniaConfig(height=32, width=32, channels=2, kernel_radius=7)

    write_trajectory(
        path,
        case_document=_case_document(),
        config=config,
        states=_states(),
    )
    loaded = read_trajectory(path)

    assert loaded.case_document == _case_document()
    assert [state.step for state in loaded.states] == [0, 4]
    assert [state.state_sha256 for state in loaded.states] == [
        state.state_sha256 for state in _states()
    ]
    assert len(artifact_sha256(path)) == 64


def test_trajectory_writer_is_deterministic_and_refuses_overwrite(tmp_path) -> None:
    config = FlowLeniaConfig(height=32, width=32, channels=2, kernel_radius=7)
    first = tmp_path / "first.agtraj"
    second = tmp_path / "second.agtraj"
    arguments = {
        "case_document": _case_document(),
        "config": config,
        "states": _states(),
    }

    write_trajectory(first, **arguments)
    write_trajectory(second, **arguments)

    assert first.read_bytes() == second.read_bytes()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_trajectory(first, **arguments)


def test_trajectory_reader_rejects_tampered_fields(tmp_path) -> None:
    valid_path = tmp_path / "valid.agtraj"
    tampered_path = tmp_path / "tampered.agtraj"
    config = FlowLeniaConfig(height=32, width=32, channels=2, kernel_radius=7)
    write_trajectory(
        valid_path,
        case_document=_case_document(),
        config=config,
        states=_states(),
    )
    with zipfile.ZipFile(valid_path, "r") as source:
        manifest = source.read("manifest.json")
        case_document = source.read("case.json")
    changed_fields = np.ones((2, 2, 32, 32), dtype=np.float32)
    buffer = io.BytesIO()
    np.save(buffer, changed_fields, allow_pickle=False)
    with zipfile.ZipFile(tampered_path, "w") as target:
        target.writestr("manifest.json", manifest)
        target.writestr("case.json", case_document)
        target.writestr("fields.npy", buffer.getvalue())

    with pytest.raises(ValueError, match="fields hash"):
        read_trajectory(tampered_path)


def test_trajectory_rejects_non_json_case_document(tmp_path) -> None:
    path = tmp_path / "invalid.agtraj"
    config = FlowLeniaConfig(height=32, width=32, channels=2, kernel_radius=7)

    with pytest.raises(ValueError, match="UTF-8 JSON"):
        write_trajectory(
            path,
            case_document=b"not-json",
            config=config,
            states=_states(),
        )

    assert not path.exists()
