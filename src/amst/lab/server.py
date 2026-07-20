"""Small local HTTP server for the ALife Lab browser prototype."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .catalog import ArtifactCatalog

STATIC_ROOT = Path(__file__).with_name("static")
STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/styles.css": "styles.css",
    "/app.js": "app.js",
}


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, separators=(",", ":")) + "\n").encode("utf-8")


def handler_for(catalog: ArtifactCatalog) -> type[BaseHTTPRequestHandler]:
    """Bind one immutable catalog to a request-handler class."""

    class LabHandler(BaseHTTPRequestHandler):
        server_version = "ALifeLab/0.1"

        def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
            parsed = urlparse(self.path)
            if parsed.path == "/api/health":
                self._send_json({"status": "ok", "mode": "replay"})
                return
            if parsed.path == "/api/catalog":
                self._send_json(catalog.catalog())
                return
            if parsed.path == "/api/run":
                reference = parse_qs(parsed.query).get("ref", [""])[0]
                try:
                    self._send_json(catalog.run_view(reference))
                except KeyError as error:
                    self._send_json(
                        {"error": str(error)}, status=HTTPStatus.NOT_FOUND
                    )
                return
            if parsed.path in STATIC_FILES:
                self._send_static(STATIC_FILES[parsed.path])
                return
            self._send_json(
                {"error": f"not found: {parsed.path}"}, status=HTTPStatus.NOT_FOUND
            )

        def _send_json(
            self, value: Any, *, status: HTTPStatus = HTTPStatus.OK
        ) -> None:
            payload = _json_bytes(value)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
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


def build_server(
    catalog: ArtifactCatalog, host: str = "127.0.0.1", port: int = 8765
) -> ThreadingHTTPServer:
    """Create, but do not start, a local lab server."""

    server = ThreadingHTTPServer((host, port), handler_for(catalog))
    server.daemon_threads = True
    return server
