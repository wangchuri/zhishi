"""iOS Runtime PoC 的 Python 侧。

这个版本只验证“嵌入式 CPython + 标准库 HTTP + 回环网络”，不引入 FastAPI /
Pydantic / 任何原生第三方扩展；Phase 3 再把标准库 HTTP 替换为真实 FastAPI。
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import socket
import sqlite3
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("ZHISHI_IOS_PORT") or 17777)
DATA_DIR = Path(os.environ.get("ZHISHI_IOS_DATA") or (Path.home() / "zhishi-ios-poc"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
_STARTED_AT = time.time()
_STATE = {"webview_loaded": False, "requests": 0}
_SERVER = None
_SERVER_LOCK = threading.Lock()


def _module_checks() -> dict:
    """验证任务要求的 8 个标准库模块在当前 iOS 运行时中可用。"""
    results: dict[str, object] = {}

    async def _async_probe() -> str:
        await asyncio.sleep(0)
        return "ok"

    try:
        results["asyncio"] = asyncio.run(_async_probe())
    except Exception as exc:  # noqa: BLE001
        results["asyncio"] = f"error: {exc}"

    try:
        box = []

        def worker() -> None:
            box.append(threading.current_thread().name)

        thread = threading.Thread(target=worker, name="poc-thread")
        thread.start()
        thread.join(timeout=3)
        results["threading"] = "ok" if box else "error: thread did not run"
    except Exception as exc:  # noqa: BLE001
        results["threading"] = f"error: {exc}"

    try:
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.bind(("127.0.0.1", 0))
        server_sock.listen(1)
        address = server_sock.getsockname()
        client = socket.create_connection(address, timeout=3)
        conn, _ = server_sock.accept()
        client.sendall(b"ping")
        received = conn.recv(16)
        client.close()
        conn.close()
        server_sock.close()
        results["socket"] = "ok" if received == b"ping" else f"error: {received!r}"
    except Exception as exc:  # noqa: BLE001
        results["socket"] = f"error: {exc}"

    try:
        db_path = DATA_DIR / "poc.sqlite3"
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS probe (id INTEGER PRIMARY KEY, v TEXT)")
            conn.execute("INSERT OR REPLACE INTO probe (id, v) VALUES (1, 'ok')")
            conn.commit()
            row = conn.execute("SELECT v FROM probe WHERE id = 1").fetchone()
        finally:
            conn.close()
        results["sqlite3"] = "ok" if row and row[0] == "ok" else f"error: {row!r}"
    except Exception as exc:  # noqa: BLE001
        results["sqlite3"] = f"error: {exc}"

    try:
        context = ssl.create_default_context()
        results["ssl"] = f"ok ({ssl.OPENSSL_VERSION})" if context else "error"
    except Exception as exc:  # noqa: BLE001
        results["ssl"] = f"error: {exc}"

    try:
        digest = hashlib.sha256(b"zhishi-ios").hexdigest()
        results["hashlib"] = "ok" if len(digest) == 64 else "error"
    except Exception as exc:  # noqa: BLE001
        results["hashlib"] = f"error: {exc}"

    try:
        payload = json.loads(json.dumps({"ok": True, "n": 1}))
        results["json"] = "ok" if payload == {"ok": True, "n": 1} else "error"
    except Exception as exc:  # noqa: BLE001
        results["json"] = f"error: {exc}"

    try:
        path = DATA_DIR / "pathlib-probe.txt"
        path.write_text("ok", encoding="utf-8")
        results["pathlib"] = "ok" if path.read_text(encoding="utf-8") == "ok" else "error"
    except Exception as exc:  # noqa: BLE001
        results["pathlib"] = f"error: {exc}"

    return results


_INDEX_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>知拾 iOS Runtime PoC</title>
<style>
body { font-family: -apple-system, system-ui, sans-serif; margin: 0; padding: 24px; background: #faf9f8; color: #1d1d1f; }
.card { max-width: 720px; margin: 0 auto; background: white; border-radius: 16px; padding: 20px; box-shadow: 0 4px 24px rgba(0,0,0,.08); }
h1 { font-size: 20px; margin: 0 0 8px; }
pre { background: #f4f4f5; padding: 12px; border-radius: 10px; overflow: auto; font-size: 12px; }
.ok { color: #137333; } .bad { color: #b3261e; }
</style>
</head>
<body>
<div class="card">
  <h1>知拾 iOS 本地 Python 运行时</h1>
  <p id="status">正在验证 Python 标准库…</p>
  <pre id="output"></pre>
</div>
<script>
(async function () {
  const status = document.getElementById('status');
  const output = document.getElementById('output');
  try {
    const health = await (await fetch('/health')).json();
    const modules = await (await fetch('/api/modules')).json();
    output.textContent = JSON.stringify({ health, modules }, null, 2);
    const allOk = Object.values(modules).every(function (v) { return String(v).startsWith('ok'); });
    status.textContent = allOk ? '本地 Python HTTP 服务与 WKWebView 已连通。' : '部分模块校验失败。';
    status.className = allOk ? 'ok' : 'bad';
    await fetch('/api/webview-loaded', { method: 'POST' });
  } catch (err) {
    status.textContent = '加载失败：' + err;
    status.className = 'bad';
  }
})();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "ZhishiIOSPoC/0.1"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[http] {self.address_string()} {fmt % args}", flush=True)

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        _STATE["requests"] += 1
        path = self.path.split("?", 1)[0]
        if path == "/health":
            self._json(
                200,
                {
                    "status": "ok",
                    "platform": "ios",
                    "python": sys.version.split()[0],
                    "implementation": sys.implementation.name,
                    "data_dir": str(DATA_DIR),
                    "uptime_seconds": round(time.time() - _STARTED_AT, 1),
                    "webview_loaded": _STATE["webview_loaded"],
                },
            )
        elif path == "/api/state":
            self._json(200, {"webview_loaded": _STATE["webview_loaded"], "requests": _STATE["requests"]})
        elif path == "/api/modules":
            self._json(200, _module_checks())
        elif path == "/":
            self._send(200, _INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
        else:
            self._json(404, {"error": "not_found", "path": path})

    def do_POST(self) -> None:  # noqa: N802
        _STATE["requests"] += 1
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if path == "/api/webview-loaded":
            _STATE["webview_loaded"] = True
            print("[http] WKWebView loaded local page", flush=True)
            self._json(200, {"ok": True})
        elif path == "/api/ping":
            self._json(200, {"ok": True, "echo": raw.decode("utf-8", errors="replace")})
        else:
            self._json(404, {"error": "not_found", "path": path})


def start_server() -> ThreadingHTTPServer:
    global _SERVER
    with _SERVER_LOCK:
        if _SERVER is not None:
            return _SERVER
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        server.daemon_threads = True
        _SERVER = server
        print(f"[server] listening on http://127.0.0.1:{PORT} data={DATA_DIR}", flush=True)
        return server


def start_in_thread() -> dict:
    """给 Objective-C 调用的入口：在 Python 线程中启动标准库 HTTP 服务。"""
    global _SERVER
    with _SERVER_LOCK:
        if _SERVER is not None:
            return {"ok": True, "already_started": True, "port": PORT}
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        server.daemon_threads = True
        _SERVER = server
        thread = threading.Thread(target=server.serve_forever, name="ios-poc-http", daemon=True)
        thread.start()
    print(f"[server] listening on http://127.0.0.1:{PORT} data={DATA_DIR}", flush=True)
    return {"ok": True, "already_started": False, "port": PORT, "thread": "ios-poc-http"}


if __name__ == "__main__":
    start_server().serve_forever()
