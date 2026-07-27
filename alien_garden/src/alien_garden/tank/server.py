"""Dependency-free HTTP transport for a living tank."""

from __future__ import annotations

import gzip
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.parse import unquote, urlsplit

from .world import LivingTank

_GZIP_LEVEL = 6
_GZIP_MINIMUM_BYTES = 1024

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}


class TankHTTPServer(ThreadingHTTPServer):
    """Threading server carrying the world and static asset root."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        tank: LivingTank,
        assets_dir: str | Path | None = None,
    ) -> None:
        self.tank = tank
        selected_assets = Path(assets_dir) if assets_dir is not None else Path(__file__).with_name("assets")
        self.assets_root = os.path.realpath(selected_assets)
        super().__init__(server_address, TankRequestHandler)


class TankRequestHandler(BaseHTTPRequestHandler):
    """Serve current state, binary frames, and browser assets."""

    @property
    def _tank_server(self) -> TankHTTPServer:
        return cast(TankHTTPServer, self.server)

    def do_GET(self) -> None:
        target = urlsplit(self.path)
        if target.path == "/api/state":
            self._serve_state()
            return
        if target.path == "/api/frame":
            self._serve_api_frame(target.query)
            return
        if target.path.startswith("/frames/") and target.path.endswith(".bin"):
            self._serve_immutable_frame(target.path)
            return
        self._serve_static(target.path)

    def _serve_state(self) -> None:
        payload = json.dumps(
            self._tank_server.tank.snapshot(),
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        self._send_bytes(
            200,
            payload,
            "application/json; charset=utf-8",
            cache_control="public, max-age=1",
        )

    def _serve_api_frame(self, query: str) -> None:
        sequence: int | None = None
        if query:
            parameters: dict[str, str] = {}
            for part in query.split("&"):
                key, separator, value = part.partition("=")
                if separator:
                    parameters[key] = value
            if "seq" in parameters:
                try:
                    sequence = int(parameters["seq"])
                except ValueError:
                    self._send_text(400, "frame seq must be an integer", cache_control="no-store")
                    return
                if sequence < 0:
                    self._send_text(400, "frame seq must be non-negative", cache_control="no-store")
                    return
        frame = self._tank_server.tank.frame(sequence)
        if frame is None:
            self._send_text(409, "requested frame is no longer buffered", cache_control="no-store")
            return
        self._send_bytes(
            200,
            frame,
            "application/octet-stream",
            cache_control="no-store",
        )

    def _serve_immutable_frame(self, path: str) -> None:
        encoded_sequence = path.removeprefix("/frames/").removesuffix(".bin")
        try:
            sequence = int(encoded_sequence)
        except ValueError:
            self._send_text(400, "frame sequence must be an integer")
            return
        if sequence < 0:
            self._send_text(400, "frame sequence must be non-negative")
            return
        frame = self._tank_server.tank.frame(sequence)
        if frame is None:
            self._send_text(409, "requested frame is no longer buffered")
            return
        self._send_bytes(
            200,
            frame,
            "application/octet-stream",
            cache_control="public, max-age=31536000, immutable",
        )

    def _serve_static(self, request_path: str) -> None:
        decoded = unquote(request_path)
        relative = "index.html" if decoded == "/" else decoded.lstrip("/")
        extension = Path(relative).suffix.lower()
        if extension not in _CONTENT_TYPES:
            self._send_text(404, "not found")
            return
        try:
            candidate = os.path.realpath(os.path.join(self._tank_server.assets_root, relative))
            if (
                os.path.commonpath((self._tank_server.assets_root, candidate))
                != self._tank_server.assets_root
            ):
                self._send_text(403, "asset path escapes the asset root")
                return
        except (OSError, ValueError):
            self._send_text(400, "invalid asset path")
            return
        try:
            payload = Path(candidate).read_bytes()
        except FileNotFoundError:
            if relative == "index.html":
                placeholder = (
                    "<!doctype html><html><head><meta charset=\"utf-8\">"
                    "<title>Alien Tank</title></head><body>"
                    "<h1>Alien Tank</h1><p>The renderer assets are not installed yet.</p>"
                    "</body></html>"
                ).encode("utf-8")
                self._send_bytes(503, placeholder, _CONTENT_TYPES[".html"])
            else:
                self._send_text(404, "not found")
            return
        except (IsADirectoryError, OSError):
            self._send_text(404, "not found")
            return
        self._send_bytes(200, payload, _CONTENT_TYPES[extension])

    def _send_text(self, status: int, text: str, *, cache_control: str | None = None) -> None:
        self._send_bytes(
            status,
            text.encode("utf-8"),
            "text/plain; charset=utf-8",
            cache_control=cache_control,
        )

    def _send_bytes(
        self,
        status: int,
        payload: bytes,
        content_type: str,
        *,
        cache_control: str | None = None,
    ) -> None:
        # Quantized matter fields are smooth and highly redundant, so gzip is
        # worth far more here than on typical binary data. Measured on live
        # frames: 9.6x at 256x256 and 34.4x at 512x512, which is the difference
        # between 24 Mbit/s and 0.7 Mbit/s per viewer at 512x512 and 6 fps.
        encoding: str | None = None
        if len(payload) >= _GZIP_MINIMUM_BYTES and self._accepts_gzip():
            compressed = gzip.compress(payload, _GZIP_LEVEL)
            if len(compressed) < len(payload):
                payload = compressed
                encoding = "gzip"

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        if encoding is not None:
            self.send_header("Content-Encoding", encoding)
            self.send_header("Vary", "Accept-Encoding")
        if cache_control is not None:
            self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(payload)

    def _accepts_gzip(self) -> bool:
        header = self.headers.get("Accept-Encoding", "")
        return any(
            token.strip().split(";", 1)[0] == "gzip" for token in header.split(",")
        )

    def log_message(self, format: str, *args: object) -> None:
        """Silence BaseHTTPRequestHandler's per-request stderr output."""

        del format, args


def create_server(
    tank: LivingTank,
    host: str = "127.0.0.1",
    port: int = 8770,
    *,
    assets_dir: str | Path | None = None,
) -> TankHTTPServer:
    """Create a bound tank server without starting its request loop."""

    return TankHTTPServer((host, port), tank=tank, assets_dir=assets_dir)


def serve(tank: LivingTank, host: str = "127.0.0.1", port: int = 8770) -> None:
    """Bind and serve until interrupted by the caller."""

    server = create_server(tank, host, port)
    bound_host, bound_port = cast(tuple[str, int], server.server_address[:2])
    display_host = f"[{bound_host}]" if ":" in bound_host else bound_host
    print(
        f"Alien Tank listening at http://{display_host}:{bound_port} "
        f"grid={tank.config.width}x{tank.config.height}x{tank.config.channels} "
        f"world={tank.world_id}",
        flush=True,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()
