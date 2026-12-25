"""Phase 3 FastAPI + Uvicorn PoC（iOS 本地运行时）。

验证目标：
- Pydantic v2 / pydantic-core 原生扩展在 iOS 上加载与校验；
- FastAPI 的 GET/POST、JSON、文件上传、SSE；
- SQLite 持久化；
- HTTPS 外部请求与证书校验（certifi + OpenSSL）；
- 与 Phase 2 相同的 WKWebView 同源页面加载。

业务代码尚未接入；Phase 5 再把 src.main:app 换进来。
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
import urllib.request
from pathlib import Path

import certifi
import fastapi
import pydantic
import pydantic_core
import starlette
import uvicorn
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

PORT = int(os.environ.get("ZHISHI_IOS_PORT") or 17777)
DATA_DIR = Path(os.environ.get("ZHISHI_IOS_DATA") or (Path.home() / "zhishi-ios-fastapi-poc"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
os.chdir(DATA_DIR)

_STARTED_AT = time.time()
_STATE = {"webview_loaded": False, "sse_completed": False, "requests": 0}
_STARTED = False
_START_LOCK = threading.Lock()

app = FastAPI(title="Zhishi iOS FastAPI PoC", version="0.1")


class EchoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=200)
    count: int = Field(default=1, ge=1, le=10)


class EchoOut(BaseModel):
    echo: str
    count: int
    validated: bool = True


def _stdlib_checks() -> dict:
    results: dict[str, object] = {}

    async def _async_probe() -> str:
        await asyncio.sleep(0)
        return "ok"

    try:
        results["asyncio"] = asyncio.run(_async_probe())
    except Exception as exc:  # noqa: BLE001
        results["asyncio"] = f"error: {exc}"

    try:
        box: list[int] = []

        def worker() -> None:
            box.append(1)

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
        client = socket.create_connection(server_sock.getsockname(), timeout=3)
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
        conn = sqlite3.connect(str(DATA_DIR / "poc.sqlite3"))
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
        context = ssl.create_default_context(cafile=certifi.where())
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


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "platform": "ios",
        "python": sys.version.split()[0],
        "implementation": sys.implementation.name,
        "framework": "fastapi",
        "fastapi": fastapi.__version__,
        "starlette": starlette.__version__,
        "pydantic": pydantic.__version__,
        "pydantic_core": pydantic_core.__version__,
        "uvicorn": uvicorn.__version__,
        "certifi": certifi.__version__,
        "data_dir": str(DATA_DIR),
        "uptime_seconds": round(time.time() - _STARTED_AT, 1),
        "webview_loaded": _STATE["webview_loaded"],
    }


@app.get("/api/state")
def state() -> dict:
    return dict(_STATE)


@app.get("/api/modules")
def modules() -> dict:
    results = _stdlib_checks()
    try:
        model = EchoIn(message="知拾", count=2)
        dumped = model.model_dump()
        results["pydantic-v2"] = "ok" if dumped == {"message": "知拾", "count": 2} else f"error: {dumped!r}"
    except Exception as exc:  # noqa: BLE001
        results["pydantic-v2"] = f"error: {exc}"
    try:
        validated = EchoOut.model_validate({"echo": "hi", "count": 1})
        results["pydantic-validate"] = "ok" if validated.echo == "hi" else "error"
    except Exception as exc:  # noqa: BLE001
        results["pydantic-validate"] = f"error: {exc}"
    results["fastapi"] = f"ok ({fastapi.__version__})"
    results["uvicorn"] = f"ok ({uvicorn.__version__})"
    return results


@app.post("/api/echo", response_model=EchoOut)
def echo(item: EchoIn) -> EchoOut:
    return EchoOut(echo=" ".join([item.message] * item.count), count=item.count)


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)) -> JSONResponse:
    content = await file.read()
    return JSONResponse(
        {
            "ok": True,
            "filename": file.filename,
            "content_type": file.content_type,
            "size": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    )


@app.get("/api/backend-import")
def backend_import() -> JSONResponse:
    """Phase 5 probe: load the real backend import chain inside iOS CPython."""
    from backend_probe import probe

    result = probe()
    return JSONResponse(status_code=200 if result.get("ok") else 500, content=result)


@app.get("/api/sse")
async def sse() -> StreamingResponse:
    async def events():
        for index in range(1, 4):
            payload = {"index": index, "ts": round(time.time(), 3)}
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.15)
        _STATE["sse_completed"] = True

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/sqlite")
def sqlite_route() -> dict:
    db_path = DATA_DIR / "fastapi-poc.sqlite3"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        conn.execute("INSERT INTO notes (body) VALUES (?)", (f"ios-{time.time():.3f}",))
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
        last = conn.execute("SELECT body FROM notes ORDER BY id DESC LIMIT 1").fetchone()[0]
    finally:
        conn.close()
    return {"ok": True, "db": str(db_path), "rows": count, "last": last}


@app.get("/api/https")
def https_route() -> dict:
    """外部 HTTPS + 证书校验；用 certifi 的 CA bundle，不关闭验证。"""
    url = os.environ.get("ZHISHI_IOS_HTTPS_URL", "https://example.com")
    context = ssl.create_default_context(cafile=certifi.where())
    request = urllib.request.Request(url, headers={"User-Agent": "zhishi-ios-poc/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=15, context=context) as response:
            body = response.read(4096)
            return {
                "ok": True,
                "url": url,
                "status": response.status,
                "bytes_read": len(body),
                "certificate_verified": True,
                "ca_bundle": certifi.where(),
            }
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(
            status_code=502,
            content={
                "ok": False,
                "url": url,
                "error": f"{type(exc).__name__}: {exc}",
                "certificate_verified": False,
            },
        )


@app.post("/api/webview-loaded")
async def webview_loaded() -> dict:
    _STATE["webview_loaded"] = True
    print("[http] WKWebView loaded FastAPI page", flush=True)
    return {"ok": True}


_INDEX_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>知拾 iOS FastAPI PoC</title>
<style>
body { font-family: -apple-system, system-ui, sans-serif; margin: 0; padding: 24px; background: #faf9f8; color: #1d1d1f; }
.card { max-width: 760px; margin: 0 auto; background: white; border-radius: 16px; padding: 20px; box-shadow: 0 4px 24px rgba(0,0,0,.08); }
h1 { font-size: 20px; margin: 0 0 8px; }
pre { background: #f4f4f5; padding: 12px; border-radius: 10px; overflow: auto; font-size: 12px; }
.ok { color: #137333; } .bad { color: #b3261e; }
</style>
</head>
<body>
<div class="card">
  <h1>知拾 iOS · FastAPI / Uvicorn / Pydantic v2</h1>
  <p id="status">正在验证 FastAPI 栈…</p>
  <pre id="output"></pre>
</div>
<script>
(async function () {
  const status = document.getElementById('status');
  const output = document.getElementById('output');
  const results = {};
  try {
    results.health = await (await fetch('/health')).json();
    results.modules = await (await fetch('/api/modules')).json();
    results.echo = await (await fetch('/api/echo', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({message: 'hello 知拾', count: 2})
    })).json();
    results.sqlite = await (await fetch('/api/sqlite')).json();
    results.https = await (await fetch('/api/https')).json();
    const form = new FormData();
    form.append('file', new Blob(['zhishi-ios-upload'], {type: 'text/plain'}), 'poc.txt');
    results.upload = await (await fetch('/api/upload', {method: 'POST', body: form})).json();
    results.sse = await new Promise(function (resolve, reject) {
      const es = new EventSource('/api/sse');
      let count = 0;
      const timer = setTimeout(function () { es.close(); reject(new Error('SSE timeout')); }, 8000);
      es.onmessage = function (event) {
        count += 1;
        if (count >= 3) { clearTimeout(timer); es.close(); resolve(count); }
      };
      es.onerror = function () { clearTimeout(timer); es.close(); reject(new Error('SSE error')); };
    });
    output.textContent = JSON.stringify(results, null, 2);
    const allOk = Object.values(results.modules).every(function (v) { return String(v).startsWith('ok'); })
      && results.health.status === 'ok' && results.echo.echo && results.echo.count === 2
      && results.sqlite.ok && results.upload.ok && results.https.ok && results.sse === 3;
    status.textContent = allOk ? 'FastAPI + Uvicorn + Pydantic v2 + SSE + 上传 + SQLite + HTTPS 全部通过。' : '部分校验失败。';
    status.className = allOk ? 'ok' : 'bad';
    await fetch('/api/webview-loaded', {method: 'POST'});
  } catch (err) {
    output.textContent = JSON.stringify({results, error: String(err)}, null, 2);
    status.textContent = '加载失败：' + err;
    status.className = 'bad';
  }
})();
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return _INDEX_HTML


def start_in_thread() -> dict:
    """给 Objective-C 调用：在独立 Python 线程里启动 Uvicorn。

    单进程、单 worker、asyncio、h11、无 reload、无子进程。
    """
    global _STARTED
    with _START_LOCK:
        if _STARTED:
            return {"ok": True, "already_started": True, "port": PORT}
        _STARTED = True

    def run() -> None:
        print(f"[fastapi] uvicorn starting on 127.0.0.1:{PORT} data={DATA_DIR}", flush=True)
        # 按任务给定的初始配置；workers=1，不启多进程、不自动重载。
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=PORT,
            workers=1,
            loop="asyncio",
            http="h11",
            reload=False,
            log_config=None,
        )

    thread = threading.Thread(target=run, name="ios-fastapi-uvicorn", daemon=True)
    thread.start()
    return {"ok": True, "already_started": False, "port": PORT, "thread": "ios-fastapi-uvicorn"}
