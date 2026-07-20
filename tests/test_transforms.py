from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from amst.fixtures import build_smoke_fixtures
from amst.transforms import (
    APPEARANCE_TRANSFORMS,
    APPEARANCE_PANEL_ID,
    AppearanceTransform,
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
    assert len(panel) == len(APPEARANCE_TRANSFORMS)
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
    config = json.loads((root / "configs/transforms/appearance_v0.2.json").read_text())
    assert config["panel_id"] == APPEARANCE_PANEL_ID
    assert config["transforms"] == [
        {**asdict(transform), "channel_order": list(transform.channel_order)}
        for transform in APPEARANCE_TRANSFORMS
    ]


def test_alternate_renderers_have_expected_pixel_contracts() -> None:
    source = build_smoke_fixtures()[1]
    assert source.frames is not None
    by_id = {transform.transform_id: transform for transform in APPEARANCE_TRANSFORMS}
    grayscale = transform_frames(source.frames, by_id["grayscale_luma"])
    inverted = transform_frames(source.frames, by_id["inverted_palette"])
    blurred = transform_frames(
        source.frames, by_id["soft_rasterizer_box_blur_1"]
    )
    assert np.array_equal(grayscale[..., 0], grayscale[..., 1])
    assert np.array_equal(grayscale[..., 1], grayscale[..., 2])
    assert np.all(inverted.astype(np.uint16) + source.frames == 255)
    assert blurred.dtype == np.uint8
    assert blurred.shape == source.frames.shape


def test_family_specific_parameters_fail_closed() -> None:
    frames = np.zeros((1, 3, 3, 3), dtype=np.uint8)
    with pytest.raises(ValueError, match="positive factor"):
        transform_frames(
            frames,
            AppearanceTransform("bad-contrast", "contrast", "mild_nuisance"),
        )
    with pytest.raises(ValueError, match="positive radius"):
        transform_frames(
            frames,
            AppearanceTransform("bad-blur", "box_blur", "alternate_renderer"),
        )
