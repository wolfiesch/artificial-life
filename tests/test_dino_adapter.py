from __future__ import annotations

from pathlib import Path

from amst.fixtures import build_smoke_fixtures
from amst.metrics.dino import (
    DINO_MODEL_ID,
    DINO_MODEL_REVISION,
    DinoV2HistoricalNovelty,
)


def test_cache_path_binds_model_revision_and_frame_hash(tmp_path: Path) -> None:
    metric = DinoV2HistoricalNovelty(cache_dir=tmp_path)
    motion, palette = build_smoke_fixtures()[1:3]
    motion_path = metric._cache_path(motion)
    palette_path = metric._cache_path(palette)
    assert motion_path.parent == tmp_path
    assert motion_path.suffix == ".npz"
    assert motion_path != palette_path


def test_implementation_metadata_pins_model() -> None:
    metadata = DinoV2HistoricalNovelty(
        cache_dir=Path("unused")
    ).implementation_metadata()
    assert metadata["model_id"] == DINO_MODEL_ID
    assert metadata["model_revision"] == DINO_MODEL_REVISION
    assert metadata["device"] == "auto"
    assert metadata["torch_version"] == "not_loaded"
    assert metadata["transformers_version"] == "not_loaded"
