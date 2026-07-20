from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from amst.fixtures import build_smoke_fixtures
from amst.transforms import (
    APPEARANCE_TRANSFORMS,
    apply_appearance_transform,
    build_appearance_panel,
    transform_frames,
)


def test_appearance_panel_preserves_source_truth() -> None:
    source = build_smoke_fixtures()[1]
    panel = tuple(
        apply_appearance_transform(source, transform)
        for transform in APPEARANCE_TRANSFORMS
    )
    assert len(panel) == 6
    assert {trajectory.state_sha256 for trajectory in panel} == {source.state_sha256}
    assert all(dict(trajectory.labels) == dict(source.labels) for trajectory in panel)
    assert all(trajectory.sample_steps == source.sample_steps for trajectory in panel)
    assert panel[0].frame_sha256 == source.frame_sha256
    assert all(trajectory.metadata["appearance_only"] for trajectory in panel)


def test_transforms_are_deterministic_and_change_nonidentity_frames() -> None:
    source = build_smoke_fixtures()[1]
    assert source.frames is not None
    for transform in APPEARANCE_TRANSFORMS:
        first = transform_frames(source.frames, transform)
        second = transform_frames(source.frames, transform)
        assert np.array_equal(first, second)
        if transform.family == "identity":
            assert np.array_equal(first, source.frames)
        else:
            assert not np.array_equal(first, source.frames)


def test_panel_order_is_source_then_transform() -> None:
    sources = build_smoke_fixtures()[:2]
    panel = build_appearance_panel(sources)
    assert len(panel) == len(sources) * len(APPEARANCE_TRANSFORMS)
    assert panel[0].metadata["source_run_id"] == sources[0].run_id
    assert (
        panel[len(APPEARANCE_TRANSFORMS)].metadata["source_run_id"] == sources[1].run_id
    )


def test_machine_readable_transform_config_matches_code() -> None:
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/transforms/appearance_v0.1.json").read_text())
    assert config["transforms"] == [
        {**asdict(transform), "channel_order": list(transform.channel_order)}
        for transform in APPEARANCE_TRANSFORMS
    ]
