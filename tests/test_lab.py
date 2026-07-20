from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from urllib.request import Request
from urllib.request import urlopen

import numpy as np
import pytest

from amst.evogrid import CONDITIONS, run_evogrid_condition
from amst.lab import ArtifactCatalog, LiveSessionManager, build_server
from amst.lab.__main__ import _latest_supported_artifact, _saved_exports


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


def post_json(url: str, value: object) -> dict:
    request = Request(
        url,
        data=json.dumps(value).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=3) as response:  # noqa: S310
        return json.load(response)


def build_artifact(root: Path) -> tuple[Path, str]:
    artifact = root / "evogrid-test-artifact"
    run_id = "evogrid-baseline-evolving-seed-101"
    fixture = artifact / "fixtures" / run_id
    fixture.mkdir(parents=True)

    states = np.array(
        [
            [[0, 1], [2, 3]],
            [[1, 1], [2, 4]],
            [[1, 2], [4, 4]],
        ],
        dtype=np.uint8,
    )
    event_dtype = np.dtype(
        [
            ("time", "<i2"),
            ("mean_reward", "<f4"),
            ("unique_genomes", "<i2"),
            ("mutations", "<i4"),
            ("reward_descendant_correlation", "<f4"),
        ]
    )
    events = np.array(
        [(0, 0.1, 4, 0, 0.0), (1, 0.2, 4, 1, 0.3), (2, 0.4, 3, 2, 0.5)],
        dtype=event_dtype,
    )
    lineage = np.array([(1, 0, 4), (2, 4, 8)], dtype="i8,i8,i8")
    np.savez_compressed(fixture / "states.npz", states=states)
    np.savez_compressed(fixture / "events.npz", events=events)
    np.savez_compressed(fixture / "lineage.npz", lineage=lineage)

    manifest = {
        "schema_version": "trajectory-manifest-v0.1",
        "run_id": run_id,
        "fixture_id": "evogrid",
        "condition_id": "evolving",
        "seed": 101,
        "state_shape": [3, 2, 2],
        "state_dtype": "uint8",
        "state_sha256": "state-hash",
        "event_sha256": "event-hash",
        "lineage_sha256": "lineage-hash",
        "manifest_sha256": "manifest-hash",
        "labels": {
            "R": "present",
            "H": "present",
            "M": "present",
            "S": "present",
            "A": "present",
            "N": "unknown",
            "E": "not_applicable",
        },
        "metadata": {
            "fixture_version": "evogrid-v0.2",
            "configuration_id": "baseline",
            "shift_step": 1,
            "label_diagnostics": {"transmitted_mutations": 2},
        },
        "source_revision": {"commit": "abc123", "dirty": False},
    }
    write_json(fixture / "manifest.json", manifest)
    write_json(
        artifact / "summary.json",
        {
            "schema_version": "evogrid-qualification-v0.2",
            "environment": {"source_commit": "abc123"},
        },
    )
    write_json(
        artifact / "scores.json",
        [
            {
                "run_id": run_id,
                "metric_id": "raw_state_entropy",
                "status": "ok",
                "score": 1.25,
                "score_direction": "higher",
                "components": {},
                "reason": None,
            }
        ],
    )
    write_json(
        artifact / "modes_profiles.json",
        [
            {
                "run_id": run_id,
                "observation_times": [0, 1, 2],
                "change": [1, 1, 0],
                "novelty": [1, 0, 0],
                "ecology": [1.0, 1.2, 1.1],
                "complexity": [1, 1, 1],
            }
        ],
    )
    return artifact, run_id


def test_evogrid_catalog_builds_generic_run_view(tmp_path: Path) -> None:
    artifact, run_id = build_artifact(tmp_path)
    catalog = ArtifactCatalog((artifact,))

    listing = catalog.catalog()
    assert listing["schema_version"] == "alife-lab-catalog-v0.1"
    assert listing["local_only"] is True
    assert listing["experiments"][0]["display_name"] == "EvoGrid"
    assert listing["runs"][0]["viewport_kind"] == "categorical-grid"

    reference = f"{artifact.name}:{run_id}"
    view = catalog.run_view(reference)
    assert view["schema_version"] == "alife-lab-run-view-v0.1"
    assert view["viewport"]["dimensions"] == [2, 2]
    assert view["viewport"]["transport"] == "raw-little-endian-v0.1"
    assert view["viewport"]["frames"] == []
    assert catalog.frame_chunk(reference, 2, 1)[0, 1, 1] == 4
    assert view["timeline"]["markers"] == [
        {"step": 1, "label": "Environment shift", "kind": "intervention"}
    ]
    assert {chart["chart_id"] for chart in view["charts"]} >= {
        "mean_reward",
        "unique_genomes",
        "modes_change",
    }
    assert view["capabilities"]["per_cell_ancestry"] is False
    assert view["inspection"]["lineage_event_count"] == 2
    assert view["metrics"][0]["label"] == "State entropy"


def test_catalog_rejects_unknown_run_reference(tmp_path: Path) -> None:
    artifact, _ = build_artifact(tmp_path)
    catalog = ArtifactCatalog((artifact,))

    with pytest.raises(KeyError, match="unknown run reference"):
        catalog.run_view("missing")


def test_latest_artifact_skips_newer_unsupported_fixture(tmp_path: Path) -> None:
    supported, _ = build_artifact(tmp_path)
    unsupported = tmp_path / "newer-unknown-artifact"
    fixture = unsupported / "fixtures" / "unknown-run"
    fixture.mkdir(parents=True)
    write_json(unsupported / "summary.json", {"schema_version": "unknown-v1"})
    write_json(
        fixture / "manifest.json",
        {"run_id": "unknown-run", "fixture_id": "unregistered-experiment"},
    )
    os.utime(supported, (1, 1))
    os.utime(unsupported, (2, 2))

    assert _latest_supported_artifact(tmp_path) == supported


def test_saved_exports_discovers_only_complete_artifact_directories(
    tmp_path: Path,
) -> None:
    export_root = tmp_path / "exports"
    complete, _ = build_artifact(export_root)
    (export_root / "partial" / "fixtures").mkdir(parents=True)
    (export_root / "ordinary-file").write_text("not an artifact", encoding="utf-8")

    assert _saved_exports(export_root) == (complete,)


def test_local_server_exposes_health_catalog_and_static_ui(tmp_path: Path) -> None:
    artifact, _ = build_artifact(tmp_path)
    catalog = ArtifactCatalog((artifact,))
    server = build_server(catalog, port=0, export_root=tmp_path / "exports")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    try:
        with urlopen(f"{base}/api/health", timeout=2) as response:  # noqa: S310
            assert json.load(response) == {
                "status": "ok",
                "modes": ["replay", "live"],
            }
        with urlopen(f"{base}/api/catalog", timeout=2) as response:  # noqa: S310
            assert json.load(response)["runs"][0]["experiment_id"] == "evogrid"
        reference = catalog.catalog()["runs"][0]["ref"]
        with urlopen(f"{base}/api/run?ref={reference}", timeout=2) as response:  # noqa: S310
            run_view = json.load(response)
            assert run_view["viewport"]["frames"] == []
        with urlopen(
            f"{base}/api/run/frames?ref={reference}&start=1&count=2", timeout=2
        ) as response:  # noqa: S310
            payload = response.read()
            assert response.headers["Content-Type"] == "application/octet-stream"
            assert response.headers["X-ALife-Frame-Count"] == "2"
            assert response.headers["X-ALife-Frame-Dtype"] == "uint8"
            frames = np.frombuffer(payload, dtype=np.uint8).reshape(2, 2, 2)
            assert frames[1, 1, 1] == 4
        with urlopen(f"{base}/api/live/options", timeout=2) as response:  # noqa: S310
            assert json.load(response)["experiment_id"] == "evogrid"
        live = post_json(
            f"{base}/api/live/session",
            {
                "configuration_id": "baseline",
                "condition_id": "evolving",
                "seed": 101,
            },
        )
        assert live["session"]["status"] == "paused"
        controlled = post_json(
            f"{base}/api/live/control",
            {
                "session_id": live["session"]["session_id"],
                "action": "step",
                "speed": 120,
            },
        )
        assert controlled["session"]["status"] == "running"
        with urlopen(base, timeout=2) as response:  # noqa: S310
            html = response.read()
            assert b"ALIFE LAB" in html
            assert b'id="toggle-compare"' in html
            assert b'id="comparison-canvas"' in html
            assert b'id="comparison-select"' in html
            assert b'id="save-live"' in html
        with urlopen(f"{base}/app.js", timeout=2) as response:  # noqa: S310
            javascript = response.read()
            assert b"function renderComparisonSummary" in javascript
            assert b"DIRECT CELL DIFFERENCE UNAVAILABLE" in javascript
            assert b"raw-little-endian-v0.1" in javascript
        post_json(
            f"{base}/api/live/control",
            {
                "session_id": live["session"]["session_id"],
                "action": "play",
                "speed": 120,
            },
        )
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            with urlopen(
                f"{base}/api/live/session?id={live['session']['session_id']}",
                timeout=2,
            ) as response:  # noqa: S310
                completed = json.load(response)
            if completed["session"]["status"] == "completed":
                break
            time.sleep(0.02)
        else:
            raise AssertionError("server live session did not complete")
        exported = post_json(
            f"{base}/api/live/export",
            {"session_id": live["session"]["session_id"]},
        )
        assert exported["created"] is True
        with urlopen(f"{base}/api/catalog", timeout=2) as response:  # noqa: S310
            assert len(json.load(response)["runs"]) == 2
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def wait_for_live_status(
    manager: LiveSessionManager,
    session_id: str,
    predicate,
    timeout: float = 3.0,
) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snapshot = manager.snapshot(session_id)
        if predicate(snapshot):
            return snapshot
        time.sleep(0.01)
    raise AssertionError(f"live session did not reach expected state: {snapshot}")


def test_live_session_steps_real_engine_and_publishes_final_evidence() -> None:
    manager = LiveSessionManager()
    expected = run_evogrid_condition(CONDITIONS[0], 101)
    created = manager.create(
        condition_id="evolving", seed=101, configuration_id="baseline"
    )
    session_id = created["session"]["session_id"]

    try:
        assert created["session"]["status"] == "paused"
        assert created["session"]["latest_step"] == 0
        assert created["viewport"]["frames"] == [expected.states[0].tolist()]
        assert all(item["status"] == "pending" for item in created["audit"])

        manager.control(session_id, "step", speed=120.0)
        stepped = wait_for_live_status(
            manager,
            session_id,
            lambda item: item["session"]["latest_step"] == 1
            and item["session"]["status"] == "paused",
        )
        assert stepped["viewport"]["frames"][1] == expected.states[1].tolist()
        assert stepped["charts"][0]["values"][-1] == pytest.approx(
            float(expected.events[1]["mean_reward"])
        )

        manager.control(session_id, "play", speed=120.0)
        completed = wait_for_live_status(
            manager,
            session_id,
            lambda item: item["session"]["status"] == "completed",
            timeout=5.0,
        )
        assert completed["session"]["latest_step"] == 127
        assert completed["viewport"]["frames"][-1] == expected.states[-1].tolist()
        assert completed["provenance"]["state_sha256"] == expected.state_sha256
        assert {item["status"] for item in completed["audit"]} >= {"present"}
        assert len(completed["metrics"]) == 8
        assert all(item["status"] == "ok" for item in completed["metrics"])
    finally:
        manager.shutdown()


def test_completed_live_session_exports_once_and_joins_catalog(tmp_path: Path) -> None:
    source_artifact, _ = build_artifact(tmp_path)
    catalog = ArtifactCatalog((source_artifact,))
    manager = LiveSessionManager(
        export_root=tmp_path / "exports",
        on_export=catalog.add_artifact,
    )
    created = manager.create(
        condition_id="evolving", seed=101, configuration_id="baseline"
    )
    session_id = created["session"]["session_id"]

    try:
        with pytest.raises(RuntimeError, match="only a completed"):
            manager.export(session_id)
        manager.control(session_id, "play", speed=120.0)
        wait_for_live_status(
            manager,
            session_id,
            lambda item: item["session"]["status"] == "completed",
            timeout=5.0,
        )

        exported = manager.export(session_id)
        assert exported["created"] is True
        artifact = Path(exported["artifact_path"])
        assert artifact.parent == (tmp_path / "exports").resolve()
        assert (artifact / "summary.json").exists()
        assert (artifact / "scores.json").exists()
        assert len(list((artifact / "fixtures").glob("*/manifest.json"))) == 1
        assert catalog.run_view(exported["ref"])["identity"]["seed"] == 101
        completed = manager.snapshot(session_id)
        np.testing.assert_array_equal(
            catalog.frame_chunk(exported["ref"], 0, 1)[0],
            np.asarray(completed["viewport"]["frames"][0]),
        )
        manifest_path = next((artifact / "fixtures").glob("*/manifest.json"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["state_transport"]["kind"] == "npz-chunks-v0.1"
        assert not (manifest_path.parent / "states.npz").exists()
        assert manifest["source_revision"] == {
            "commit": completed["provenance"]["source_commit"],
            "dirty": completed["provenance"]["source_dirty"],
        }

        repeated = manager.export(session_id)
        assert repeated == {**exported, "created": False}
        assert len(list((tmp_path / "exports").iterdir())) == 1
    finally:
        manager.shutdown()
