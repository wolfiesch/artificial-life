"""Small local HTTP server for the ALife Lab browser prototype."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import numpy as np

from .catalog import ArtifactCatalog
from .live import LiveSessionManager

STATIC_ROOT = Path(__file__).with_name("static")
STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/styles.css": "styles.css",
    "/app.js": "app.js",
}


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, separators=(",", ":")) + "\n").encode("utf-8")


def handler_for(
    catalog: ArtifactCatalog, live_manager: LiveSessionManager
) -> type[BaseHTTPRequestHandler]:
    """Bind one immutable catalog to a request-handler class."""

    class LabHandler(BaseHTTPRequestHandler):
        server_version = "ALifeLab/0.1"

        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            parsed = urlparse(self.path)
            if parsed.path == "/api/health":
                self._send_json({"status": "ok", "modes": ["replay", "live"]})
                return
            if parsed.path == "/api/catalog":
                self._send_json(catalog.catalog())
                return
            if parsed.path == "/api/run":
                reference = parse_qs(parsed.query).get("ref", [""])[0]
                try:
                    self._send_json(catalog.run_view(reference))
                except KeyError as error:
                    self._send_json({"error": str(error)}, status=HTTPStatus.NOT_FOUND)
                return
            if parsed.path == "/api/run/frames":
                query = parse_qs(parsed.query)
                reference = query.get("ref", [""])[0]
                try:
                    start = int(query.get("start", ["0"])[0])
                    count = int(query.get("count", ["16"])[0])
                    frames = catalog.frame_chunk(reference, start, count)
                    wire_dtype = frames.dtype.newbyteorder("<")
                    wire_frames = np.ascontiguousarray(
                        frames.astype(wire_dtype, copy=False)
                    )
                    self._send_binary_frames(reference, start, wire_frames)
                except KeyError as error:
                    self._send_json({"error": str(error)}, status=HTTPStatus.NOT_FOUND)
                except (TypeError, ValueError) as error:
                    self._send_json(
                        {"error": str(error)}, status=HTTPStatus.BAD_REQUEST
                    )
                return
            if parsed.path == "/api/live/options":
                self._send_json(live_manager.options())
                return
            if parsed.path == "/api/live/session":
                session_id = parse_qs(parsed.query).get("id", [""])[0]
                try:
                    self._send_json(live_manager.snapshot(session_id))
                except KeyError as error:
                    self._send_json({"error": str(error)}, status=HTTPStatus.NOT_FOUND)
                return
            if parsed.path in STATIC_FILES:
                self._send_static(STATIC_FILES[parsed.path])
                return
            self._send_json(
                {"error": f"not found: {parsed.path}"}, status=HTTPStatus.NOT_FOUND
            )

        def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            parsed = urlparse(self.path)
            try:
                body = self._read_json_body()
                if parsed.path == "/api/live/session":
                    view = live_manager.create(
                        condition_id=str(body.get("condition_id", "evolving")),
                        seed=int(body.get("seed", 101)),
                        configuration_id=str(body.get("configuration_id", "baseline")),
                    )
                    self._send_json(view, status=HTTPStatus.CREATED)
                    return
                if parsed.path == "/api/live/control":
                    speed_value = body.get("speed")
                    view = live_manager.control(
                        str(body.get("session_id", "")),
                        str(body.get("action", "")),
                        None if speed_value is None else float(speed_value),
                    )
                    self._send_json(view)
                    return
                if parsed.path == "/api/live/export":
                    result = live_manager.export(str(body.get("session_id", "")))
                    self._send_json(result, status=HTTPStatus.CREATED)
                    return
            except KeyError as error:
                self._send_json({"error": str(error)}, status=HTTPStatus.NOT_FOUND)
                return
            except (TypeError, ValueError, json.JSONDecodeError) as error:
                self._send_json({"error": str(error)}, status=HTTPStatus.BAD_REQUEST)
                return
            except RuntimeError as error:
                self._send_json({"error": str(error)}, status=HTTPStatus.CONFLICT)
                return
            self._send_json(
                {"error": f"not found: {parsed.path}"}, status=HTTPStatus.NOT_FOUND
            )

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65_536:
                raise ValueError("JSON request body must be between 1 and 65536 bytes")
            value = json.loads(self.rfile.read(length))
            if not isinstance(value, dict):
                raise ValueError("JSON request body must be an object")
            return value

        def _send_json(self, value: Any, *, status: HTTPStatus = HTTPStatus.OK) -> None:
            payload = _json_bytes(value)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(payload)

        def _send_binary_frames(
            self, reference: str, start: int, frames: np.ndarray
        ) -> None:
            payload = frames.tobytes(order="C")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-ALife-Run-Ref", reference)
            self.send_header("X-ALife-Frame-Start", str(start))
            self.send_header("X-ALife-Frame-Count", str(len(frames)))
            self.send_header("X-ALife-Frame-Dtype", str(frames.dtype))
            self.send_header("X-ALife-Frame-Rows", str(frames.shape[1]))
            self.send_header("X-ALife-Frame-Columns", str(frames.shape[2]))
            self.end_headers()
            self.wfile.write(payload)

        def _send_static(self, filename: str) -> None:
            path = STATIC_ROOT / filename
            payload = path.read_bytes()
            content_type = mimetypes.guess_type(path.name)[0] or "text/plain"
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    return LabHandler


class LabHTTPServer(ThreadingHTTPServer):
    """HTTP server that also owns the lifetime of in-memory live sessions."""

    def __init__(
        self,
        address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        live_manager: LiveSessionManager,
    ) -> None:
        self.live_manager = live_manager
        super().__init__(address, handler)

    def server_close(self) -> None:
        self.live_manager.shutdown()
        super().server_close()


def build_server(
    catalog: ArtifactCatalog,
    host: str = "127.0.0.1",
    port: int = 8765,
    live_manager: LiveSessionManager | None = None,
    export_root: Path | None = None,
) -> ThreadingHTTPServer:
    """Create, but do not start, a local lab server."""

    manager = live_manager or LiveSessionManager(
        export_root=export_root,
        on_export=catalog.add_artifact,
    )
    server = LabHTTPServer((host, port), handler_for(catalog, manager), manager)
    server.daemon_threads = True
    return server
