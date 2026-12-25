"""iOS 真实后端入口（Phase 5）：准备 iOS 数据/配置 -> 挂载 src.main:app。

与 Android 入口同源：
1. ZHISHI_IOS=1 + ZHISHI_IOS_DATA（Application Support）
2. 写 config.yml（数据库/storage 指向 App 私有目录）
3. ZHISHI_CONFIG 指向它，再 import src.main
4. uvicorn 在后台线程监听 127.0.0.1:17777

不通过 subprocess，不启多 worker，不自动 reload。
"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

logger = logging.getLogger("zhishi.ios")

PORT = int(os.environ.get("ZHISHI_IOS_PORT") or 17777)
FRONTEND_PORT = int(os.environ.get("ZHISHI_IOS_FRONTEND_PORT") or 17778)
_BOOT_T0 = time.perf_counter()
_STARTED_AT = time.time()
_FIRST_HEALTH_MS = None


def _optional_deps() -> dict:
    """Report optional DOCX/native dependencies without hiding import failures.

    Only when ZHISHI_IOS_DIAG_DEPS=1 (CI smoke): importing lxml/python-docx eagerly
    otherwise adds startup time/memory even when no DOCX is used.
    """
    if os.environ.get("ZHISHI_IOS_DIAG_DEPS") != "1":
        return {}
    import importlib

    out: dict = {}
    for name in ("lxml", "docx"):
        try:
            mod = importlib.import_module(name)
            out[name] = getattr(mod, "__version__", "ok")
        except Exception as exc:  # noqa: BLE001
            out[name] = f"unavailable: {type(exc).__name__}: {exc}"
    out["numpy_loaded"] = "numpy" in sys.modules
    return out


def _memory_info() -> dict:
    """Best-effort process peak RSS (Darwin ru_maxrss is bytes)."""
    try:
        import resource

        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return {"maxrss": rss, "unit": "bytes" if sys.platform == "ios" else "kilobytes"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"}


def _default_zhixu_base() -> str:
    """构建时可注入云端地址；默认本机开发地址。

    iOS 本地功能不依赖云端；登录/AI/OCR/同步仍走 zhixu。
    """
    value = (os.environ.get("ZHISHI_ZHIXU_BASE_URL") or "").strip()
    return value or "http://127.0.0.1:8765"


def _prepare_env() -> Path:
    home = os.environ.get("ZHISHI_IOS_DATA") or os.environ.get("HOME") or str(Path.home())
    data_dir = Path(home)
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "storage" / "images").mkdir(parents=True, exist_ok=True)
    (data_dir / "logs").mkdir(parents=True, exist_ok=True)

    config_yml = data_dir / "config.yml"
    if not config_yml.is_file():
        config_yml.write_text(
            "\n".join(
                [
                    f"database_url: sqlite:///{(data_dir / 'zhishi.db').as_posix()}",
                    f"storage_dir: {(data_dir / 'storage').as_posix()}",
                    f"image_base_dir: {(data_dir / 'storage' / 'images').as_posix()}",
                    "max_concurrency: 1",
                    "pdf_parse_policy: scanned_only",  # iOS 上不走本机 MinerU
                    "zhixu:",
                    f"  base_url: {_default_zhixu_base()}",
                    "  timeout_seconds: 30",
                    "plugins:",
                    "  builtin:",
                    "    english: true",
                    "  mcp_servers: []",
                    "",
                ]
            ),
            encoding="utf-8",
        )

    os.environ["ZHISHI_IOS"] = "1"
    os.environ["ZHISHI_IOS_DATA"] = str(data_dir)
    os.environ["ZHISHI_CONFIG"] = str(config_yml)
    os.environ.setdefault("ZHISHI_APP_VERSION", "0.1-ios")
    # tina / 相对路径写入必须落在可写 data 目录，不能写 App Bundle。
    os.chdir(data_dir)
    return data_dir


_DATA_DIR = _prepare_env()
_ENV_MS = round((time.perf_counter() - _BOOT_T0) * 1000, 1)
logger.info("iOS 数据目录：%s（env %.1f ms）", _DATA_DIR, _ENV_MS)

# 先起极轻的 stdlib 前端 bootstrap（真实 SPA 静态文件 + API 代理），再 import 真后端，
# 这样 WKWebView 可以先显示真实画面；/api 请求会等真 backend 就绪后再转发（Host 改写为
# 前端端口，Cookie/Origin/CSRF 仍是同源）。backend 自身仍监听 PORT(17777)。
_BOOTSTRAP = None
try:
    from ios_boot import start_bootstrap

    _BOOTSTRAP = start_bootstrap(
        web_dir=Path(__file__).resolve().parent / "web",
        backend_port=PORT,
        listen_port=FRONTEND_PORT,
    )
except Exception as _boot_exc:  # noqa: BLE001 - 前端 bootstrap 失败时 App 会退回直接等 backend
    logger.warning("iOS 前端 bootstrap 启动失败：%s: %s", type(_boot_exc).__name__, _boot_exc)
    print(f"[ios-boot] failed to start frontend bootstrap: {_boot_exc}", flush=True)

# 配置与路径准备好之后才能 import 真后端（config 是模块级单例）。
_IMPORT_T0 = time.perf_counter()
from src.main import app  # noqa: E402
_IMPORT_MS = round((time.perf_counter() - _IMPORT_T0) * 1000, 1)

logger.info("真后端已加载：%d 条路由（import %.1f ms）", len(app.routes), _IMPORT_MS)

# 真后端的 /health 在 SPA catch-all 之前注册；这里覆盖为 iOS 平台信息。
app.router.routes[:] = [
    r for r in app.router.routes if getattr(r, "path", None) != "/health"
]


@app.get("/health")
def health() -> dict:
    global _FIRST_HEALTH_MS
    now = time.perf_counter()
    if _FIRST_HEALTH_MS is None:
        _FIRST_HEALTH_MS = round((now - _BOOT_T0) * 1000, 1)
    return {
        "status": "ok",
        "platform": "ios",
        "python": os.sys.version.split()[0],
        "uptime_seconds": round(time.time() - _STARTED_AT, 1),
        "routes": len(app.routes),
        "frontend_port": FRONTEND_PORT,
        "bootstrap": _BOOTSTRAP is not None,
        "boot_ms": {
            "env": _ENV_MS,
            "backend_import": _IMPORT_MS,
            "to_first_health": _FIRST_HEALTH_MS,
        },
        "memory": _memory_info(),
        "optional": _optional_deps(),
    }


# /health 可能被 SPA catch-all 抢先命中；中间件保证启动探测一定成功。
from fastapi import Request  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402


@app.middleware("http")
async def ios_health_middleware(request: Request, call_next):
    if request.url.path == "/health":
        return JSONResponse(health())
    return await call_next(request)


@app.middleware("http")
async def ios_request_timing(request: Request, call_next):
    """Log real HTTP request latency (helps break down the 34s first-screen gap)."""
    started = time.perf_counter()
    response = await call_next(request)
    if request.url.path != "/health":
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        print(f"[http] {request.method} {request.url.path} -> {response.status_code} {elapsed_ms} ms", flush=True)
    return response


def _run_uvicorn() -> None:
    # 按任务给定配置：单进程、单 worker、asyncio、h11、无 reload。
    import uvicorn

    print(f"[ios-server] uvicorn starting on 127.0.0.1:{PORT} data={_DATA_DIR}", flush=True)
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


def start_in_thread() -> str:
    """给 Objective-C 调用：后台线程启 uvicorn，立即返回。"""
    thread = threading.Thread(target=_run_uvicorn, name="zhishi-ios-uvicorn", daemon=True)
    thread.start()
    return json.dumps({"port": PORT, "url": f"http://127.0.0.1:{PORT}"})


if __name__ == "__main__":
    _run_uvicorn()
