"""Lightweight first-screen bootstrap for the iOS local runtime.

Starts a stdlib-only HTTP server on ``ZHISHI_IOS_FRONTEND_PORT`` (default 17778)
*before* importing the heavy backend:

- static files from ``fastapi_app/web`` are served immediately (real SPA shell);
- ``GET /health`` returns a synthetic 200 so the SPA's server probe does not fail
  while the backend is still importing;
- ``/api/*`` requests are held until the real backend listens on 127.0.0.1:17777
  (or a timeout), then proxied with the public Host header so Cookie/Origin/CSRF
  checks see the same origin the WKWebView is on;
- ``/boot`` tells the native shell the static server is ready.

This module deliberately uses only the standard library and is imported before
``from src.main import app``. It does not replace the real backend; it only lets
the real frontend paint while FastAPI/backend imports in parallel.
"""

from __future__ import annotations

import http.client
import json
import mimetypes
import posixpath
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

BACKEND_WAIT_SECONDS = float(__import__("os").environ.get("ZHISHI_IOS_BOOT_WAIT") or 180)
_PROXY_TIMEOUT = 600.0


def _content_type(path: Path) -> str:
    guess, _ = mimetypes.guess_type(str(path))
    if guess:
        if guess.startswith("text/") or guess in (
            "application/javascript",
            "application/json",
            "image/svg+xml",
        ):
            return guess + "; charset=utf-8"
        return guess
    return "application/octet-stream"


def _backend_listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


class _BootstrapServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    backend_port: int
    public_port: int
    web_dir: Path
    backend_ready_at: float | None = None

    def backend_is_ready(self) -> bool:
        if self.backend_ready_at is None and _backend_listening(self.backend_port):
            self.backend_ready_at = time.monotonic()
        return self.backend_ready_at is not None

    def wait_backend(self) -> bool:
        if self.backend_is_ready():
            return True
        deadline = time.monotonic() + BACKEND_WAIT_SECONDS
        while time.monotonic() < deadline:
            if self.backend_is_ready():
                return True
            time.sleep(0.2)
        return False


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _BootstrapServer  # type: ignore[assignment]

    def log_message(self, fmt, *args):  # noqa: A003 - BaseHTTPRequestHandler API
        # Keep startup logs short; proxy/static access is visible in runtime.log.
        if "/boot" in str(args) or self.path == "/boot":
            print(f"[ios-boot] {fmt % args}", flush=True)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def _handle_static(self) -> None:
        parsed = urlparse(self.path)
        rel = unquote(parsed.path)
        web_dir = self.server.web_dir
        candidate = (web_dir / rel.lstrip("/")).resolve()
        try:
            candidate.relative_to(web_dir.resolve())
        except ValueError:
            self._send_json(404, {"detail": "not found"})
            return
        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.is_file():
            # SPA history fallback: extensionless paths go to index.html.
            if "." not in posixpath.basename(rel):
                index = (web_dir / "index.html").resolve()
                if index.is_file():
                    candidate = index
                else:
                    self._send_json(404, {"detail": "frontend not built"})
                    return
            else:
                self._send_json(404, {"detail": "not found"})
                return
        data = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", _content_type(candidate))
        self.send_header("Content-Length", str(len(data)))
        # Hashed assets can cache; index must revalidate so a rebuilt bundle is used.
        if candidate.name == "index.html":
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _proxy(self) -> None:
        public_port = self.server.public_port
        backend_port = self.server.backend_port
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        # Rewrite Host to the public origin so backend Cookie/CSRF/Origin checks
        # see the same origin as the WKWebView URL.
        headers = {}
        for key, value in self.headers.items():
            low = key.lower()
            if low in ("host", "connection", "proxy-connection"):
                continue
            headers[key] = value
        headers["Host"] = f"127.0.0.1:{public_port}"
        headers["Connection"] = "close"
        conn = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=_PROXY_TIMEOUT)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            resp = conn.getresponse()
        except Exception as exc:  # noqa: BLE001 - surface a clear 502 to the SPA
            conn.close()
            print(f"[ios-boot] proxy error for {self.command} {self.path}: {exc}", flush=True)
            self._send_json(502, {"detail": f"backend proxy error: {exc}"})
            return
        # Stream the response (works for normal JSON and SSE; close-delimited).
        self.send_response(resp.status, resp.reason)
        hop = {"connection", "transfer-encoding", "content-length", "keep-alive"}
        for key, value in resp.getheaders():
            if key.lower() in hop:
                continue
            self.send_header(key, value)
        self.send_header("Connection", "close")
        if "text/event-stream" in (resp.getheader("Content-Type") or ""):
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.close_connection = True
        try:
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass
            conn.close()

    def _handle(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        method = self.command
        if method in ("GET", "HEAD") and path == "/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "platform": "ios-boot",
                    "bootstrapping": not self.server.backend_is_ready(),
                },
            )
            return
        if method == "GET" and path == "/boot":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "stage": "frontend",
                    "frontend_port": self.server.public_port,
                    "backend_port": self.server.backend_port,
                    "backend_ready": self.server.backend_is_ready(),
                },
            )
            return
        if path.startswith("/api/"):
            if not self.server.wait_backend():
                self._send_json(503, {"detail": "local backend is still loading"})
                return
            self._proxy()
            return
        if method in ("GET", "HEAD"):
            self._handle_static()
            return
        self._send_json(405, {"detail": "method not allowed"})

    do_GET = _handle
    do_HEAD = _handle
    do_POST = _handle
    do_PUT = _handle
    do_PATCH = _handle
    do_DELETE = _handle
    do_OPTIONS = _handle


def start_bootstrap(
    *, web_dir: str | Path, backend_port: int, listen_port: int
) -> _BootstrapServer:
    """Bind and start the stdlib bootstrap server in a daemon thread."""
    server = _BootstrapServer(("127.0.0.1", listen_port), _Handler)
    server.web_dir = Path(web_dir)
    server.backend_port = backend_port
    server.public_port = listen_port
    thread = threading.Thread(target=server.serve_forever, name="zhishi-ios-boot", daemon=True)
    thread.start()
    print(
        f"[ios-boot] frontend bootstrap listening 127.0.0.1:{listen_port} "
        f"(web={server.web_dir}) -> backend 127.0.0.1:{backend_port}",
        flush=True,
    )
    return server


if __name__ == "__main__":  # manual smoke: python ios_boot.py <web_dir> <backend_port> <listen_port>
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "web"
    backend = int(sys.argv[2]) if len(sys.argv) > 2 else 17777
    listen = int(sys.argv[3]) if len(sys.argv) > 3 else 17778
    start_bootstrap(web_dir=root, backend_port=backend, listen_port=listen)
    while True:
        time.sleep(3600)
