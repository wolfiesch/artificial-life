from __future__ import annotations

import zipfile
from dataclasses import replace

import numpy as np
import pytest

from amst.alife_exchange import read_exchange_artifact, write_evogrid_exchange
from amst.evogrid import BASELINE_WORLD_CONFIG, build_evogrid_panel
from amst.metrics.shared_state import SharedStateDynamicsNovelty


def test_evogrid_round_trip_uses_one_hot_scientific_channels(tmp_path) -> None:
    source = build_evogrid_panel(101, BASELINE_WORLD_CONFIG)[0]
    path = tmp_path / "evogrid.alifetraj"
    write_evogrid_exchange(source, path)
    loaded = read_exchange_artifact(path)

    assert loaded.manifest["source"]["project_id"] == "amst"
    assert loaded.trajectory.states.shape == (128, 16, 24, 24)
    assert loaded.environment.shape == (128, 1, 24, 24)
    assert np.allclose(loaded.trajectory.states.sum(axis=1), 1.0)
    reconstructed = loaded.trajectory.states.argmax(axis=1).astype(np.uint8)
    assert np.array_equal(reconstructed, source.states)
    result = SharedStateDynamicsNovelty().score(loaded.trajectory)
    assert result.status == "ok"
    assert result.score is not None and result.score > 0


def test_exchange_writer_is_deterministic_and_refuses_overwrite(tmp_path) -> None:
    source = build_evogrid_panel(101, BASELINE_WORLD_CONFIG)[0]
    first = tmp_path / "first.alifetraj"
    second = tmp_path / "second.alifetraj"
    write_evogrid_exchange(source, first)
    write_evogrid_exchange(source, second)
    assert first.read_bytes() == second.read_bytes()
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_evogrid_exchange(source, first)


def test_exchange_reader_rejects_unknown_members(tmp_path) -> None:
    source = build_evogrid_panel(101, BASELINE_WORLD_CONFIG)[0]
    valid = tmp_path / "valid.alifetraj"
    invalid = tmp_path / "invalid.alifetraj"
    write_evogrid_exchange(source, valid)
    with zipfile.ZipFile(valid, "r") as reader, zipfile.ZipFile(invalid, "w") as writer:
        for name in reader.namelist():
            writer.writestr(name, reader.read(name))
        writer.writestr("render.png", b"renderer input is forbidden")
    with pytest.raises(ValueError, match="unexpected or missing members"):
        read_exchange_artifact(invalid)


def test_shared_metric_is_scale_and_channel_order_invariant(tmp_path) -> None:
    source = build_evogrid_panel(101, BASELINE_WORLD_CONFIG)[0]
    path = tmp_path / "evogrid.alifetraj"
    loaded = read_exchange_artifact(write_evogrid_exchange(source, path)).trajectory
    metric = SharedStateDynamicsNovelty()
    baseline = metric.score(loaded)
    scaled = metric.score(replace(loaded, states=loaded.states * 37.0))
    reversed_channels = metric.score(
        replace(loaded, states=loaded.states[:, ::-1].copy())
    )
    assert baseline.status == scaled.status == reversed_channels.status == "ok"
    assert scaled.score == pytest.approx(baseline.score, abs=1e-12)
    assert reversed_channels.score == pytest.approx(baseline.score, abs=1e-12)


def test_shared_metric_reports_zero_for_unchanged_scientific_state(tmp_path) -> None:
    source = build_evogrid_panel(101, BASELINE_WORLD_CONFIG)[0]
    path = tmp_path / "evogrid.alifetraj"
    loaded = read_exchange_artifact(write_evogrid_exchange(source, path)).trajectory
    static = replace(
        loaded,
        states=np.repeat(loaded.states[:1], len(loaded.states), axis=0),
    )
    result = SharedStateDynamicsNovelty().score(static)
    assert result.status == "ok"
    assert result.score == pytest.approx(0.0, abs=1e-12)
