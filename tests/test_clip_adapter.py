from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from amst.fixtures import build_smoke_fixtures
from amst.metrics.clip import (
    CLIP_MODEL_ID,
    CLIP_MODEL_REVISION,
    CLIP_PREPROCESSING_ID,
    AsalClipHistoricalNovelty,
    _projected_image_features,
)


def test_clip_cache_path_binds_model_preprocessing_and_frame_hash(
    tmp_path: Path,
) -> None:
    metric = AsalClipHistoricalNovelty(cache_dir=tmp_path)
    motion, palette = build_smoke_fixtures()[1:3]
    motion_path = metric._cache_path(motion)
    palette_path = metric._cache_path(palette)
    assert motion_path.parent == tmp_path
    assert motion_path.suffix == ".npz"
    assert motion_path != palette_path


def test_clip_implementation_metadata_pins_model_and_preprocessing() -> None:
    metadata = AsalClipHistoricalNovelty(
        cache_dir=Path("unused")
    ).implementation_metadata()
    assert metadata["model_id"] == CLIP_MODEL_ID
    assert metadata["model_revision"] == CLIP_MODEL_REVISION
    assert metadata["preprocessing_id"] == CLIP_PREPROCESSING_ID
    assert metadata["device"] == "auto"
    assert metadata["torch_version"] == "not_loaded"
    assert metadata["transformers_version"] == "not_loaded"


def test_machine_readable_clip_config_matches_adapter() -> None:
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "configs/metrics/asal_clip.json").read_text())
    assert config["model_id"] == CLIP_MODEL_ID
    assert config["model_revision"] == CLIP_MODEL_REVISION
    assert config["version"] == AsalClipHistoricalNovelty.version


def test_projected_features_support_transformers_four_and_five_return_shapes() -> None:
    legacy_tensor = object()
    current_tensor = object()
    assert _projected_image_features(legacy_tensor) is legacy_tensor
    assert (
        _projected_image_features(SimpleNamespace(pooler_output=current_tensor))
        is current_tensor
    )
