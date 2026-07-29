from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

HELPER_PATH = Path(__file__).parents[1] / "scripts" / "prepare_ci_cache.py"
HELPER_SPEC = importlib.util.spec_from_file_location("alien_garden_ci_cache", HELPER_PATH)
assert HELPER_SPEC is not None and HELPER_SPEC.loader is not None
cache_module = importlib.util.module_from_spec(HELPER_SPEC)
HELPER_SPEC.loader.exec_module(cache_module)
prepare_ci_cache = cache_module.prepare_ci_cache


def cache_fixture() -> tuple[tempfile.TemporaryDirectory[str], Path]:
    temporary = tempfile.TemporaryDirectory()
    home = Path(temporary.name)
    root = home / ".cache" / "artificial-life-ci" / "v-test"
    root.mkdir(parents=True)
    return temporary, root


def test_rejects_paths_outside_project_cache() -> None:
    with pytest.raises(ValueError, match="artificial-life-ci"):
        prepare_ci_cache(Path("/tmp/native-target"))


def test_keeps_a_healthy_cache() -> None:
    temporary, root = cache_fixture()
    try:
        cached = root / "cargo-target" / "artifact"
        cached.parent.mkdir()
        cached.write_text("warm", encoding="utf-8")
        with patch.object(cache_module.Path, "home", return_value=root.parents[2]):
            report = prepare_ci_cache(
                root,
                max_bytes=100,
                min_free_bytes=10,
                measure_available_bytes=lambda _: 100,
            )
        assert report["resetReason"] == "none"
        assert cached.read_text(encoding="utf-8") == "warm"
        assert (root / "cargo-home").is_dir()
    finally:
        temporary.cleanup()


def test_prunes_only_the_project_owned_cache_version() -> None:
    temporary, root = cache_fixture()
    try:
        cached = root / "cargo-target" / "artifact"
        cached.parent.mkdir()
        cached.write_text("oversized", encoding="utf-8")
        sibling = root.parent / "preserved"
        sibling.write_text("keep", encoding="utf-8")
        with patch.object(cache_module.Path, "home", return_value=root.parents[2]):
            report = prepare_ci_cache(
                root,
                max_bytes=1,
                min_free_bytes=10,
                measure_available_bytes=lambda _: 100,
            )
        assert report["resetReason"] == "size-limit"
        assert not cached.exists()
        assert sibling.read_text(encoding="utf-8") == "keep"
    finally:
        temporary.cleanup()


def test_fails_when_pruning_cannot_restore_free_space() -> None:
    temporary, root = cache_fixture()
    try:
        with (
            patch.object(cache_module.Path, "home", return_value=root.parents[2]),
            pytest.raises(RuntimeError, match="requires 1 GiB"),
        ):
            prepare_ci_cache(
                root,
                min_free_bytes=1024**3,
                measure_available_bytes=lambda _: 0,
            )
    finally:
        temporary.cleanup()
