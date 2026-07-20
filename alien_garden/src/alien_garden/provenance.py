"""Immutable, path-safe provenance captured for experiment runs."""

from __future__ import annotations

import platform
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from ._version import __version__

PROVENANCE_SCHEMA = "alien-garden-run-provenance-v0.1"


@dataclass(frozen=True, slots=True)
class RunProvenance:
    """Execution environment and source state for one completed run."""

    run_id: str
    source_revision: str
    source_dirty: bool
    engine: str = "flow_lenia"
    backend: str = "numpy_reference"
    alien_garden_version: str = __version__
    numpy_version: str = np.__version__
    python_version: str = platform.python_version()
    platform_system: str = platform.system()
    platform_machine: str = platform.machine()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": PROVENANCE_SCHEMA,
            "run_id": self.run_id,
            "source_revision": self.source_revision,
            "source_dirty": self.source_dirty,
            "engine": self.engine,
            "backend": self.backend,
            "alien_garden_version": self.alien_garden_version,
            "numpy_version": self.numpy_version,
            "python_version": self.python_version,
            "platform_system": self.platform_system,
            "platform_machine": self.platform_machine,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> RunProvenance:
        expected = {
            "schema_version",
            "run_id",
            "source_revision",
            "source_dirty",
            "engine",
            "backend",
            "alien_garden_version",
            "numpy_version",
            "python_version",
            "platform_system",
            "platform_machine",
        }
        if set(values) != expected:
            raise ValueError("provenance has unexpected or missing keys")
        if values["schema_version"] != PROVENANCE_SCHEMA:
            raise ValueError("unsupported provenance schema_version")
        return cls(
            run_id=str(values["run_id"]),
            source_revision=str(values["source_revision"]),
            source_dirty=bool(values["source_dirty"]),
            engine=str(values["engine"]),
            backend=str(values["backend"]),
            alien_garden_version=str(values["alien_garden_version"]),
            numpy_version=str(values["numpy_version"]),
            python_version=str(values["python_version"]),
            platform_system=str(values["platform_system"]),
            platform_machine=str(values["platform_machine"]),
        )


def capture_run_provenance(run_id: str, project_root: str | Path) -> RunProvenance:
    """Capture Git identity without embedding local filesystem paths."""

    root = Path(project_root)
    revision = _git(root, "rev-parse", "HEAD") or "unavailable"
    status = _git(root, "status", "--porcelain", "--untracked-files=normal")
    return RunProvenance(
        run_id=run_id,
        source_revision=revision,
        source_dirty=status is None or bool(status),
    )


def _git(root: Path, *arguments: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *arguments],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()
