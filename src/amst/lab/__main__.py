"""Launch the local ALife Lab browser."""

from __future__ import annotations

import argparse
import webbrowser
from pathlib import Path

from .catalog import ArtifactCatalog, UnsupportedArtifactError
from .server import build_server


def _latest_supported_artifact(root: Path) -> Path:
    candidates = [
        path
        for path in root.iterdir()
        if path.is_dir()
        and (path / "summary.json").exists()
        and (path / "fixtures").is_dir()
    ]
    for candidate in sorted(
        candidates, key=lambda path: path.stat().st_mtime, reverse=True
    ):
        try:
            ArtifactCatalog((candidate,))
        except UnsupportedArtifactError:
            continue
        return candidate
    raise FileNotFoundError(f"no supported artifact with fixtures found under {root}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run and replay artificial-life experiments in a local browser"
    )
    parser.add_argument(
        "--artifact",
        type=Path,
        action="append",
        dest="artifacts",
        help="artifact directory to expose; may be repeated",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true")
    return parser


def main() -> None:
    arguments = build_parser().parse_args()
    artifact_dirs = tuple(arguments.artifacts or ())
    if not artifact_dirs:
        artifact_dirs = (_latest_supported_artifact(Path("artifacts")),)
    catalog = ArtifactCatalog(artifact_dirs)
    server = build_server(catalog, arguments.host, arguments.port)
    url = f"http://{arguments.host}:{server.server_address[1]}"
    print(
        "ALife Lab serving "
        f"{len(catalog.catalog()['runs'])} replay runs plus live EvoGrid at {url}"
    )
    print("Press Control-C to stop.")
    if not arguments.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
