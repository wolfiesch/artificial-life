"""Local, read-only browser laboratory for artificial-life artifacts."""

from .catalog import ArtifactCatalog, UnsupportedArtifactError
from .server import build_server

__all__ = ["ArtifactCatalog", "UnsupportedArtifactError", "build_server"]
