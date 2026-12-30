"""Phase 5 probe: import the real backend inside the iOS FastAPI PoC.

This does NOT mount the real backend's routes yet; it verifies that the real
`src.main` import chain (SQLAlchemy, numpy, cryptography, Tina, Jinja2, etc.)
loads on the embedded CPython, with iOS data paths.
"""

from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path


def _prepare_env() -> Path:
    data_dir = Path(os.environ.get("ZHISHI_IOS_DATA") or (Path.home() / "zhishi-ios-backend"))
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "storage" / "images").mkdir(parents=True, exist_ok=True)

    config_path = data_dir / "config.yml"
    if not config_path.is_file():
        config_path.write_text(
            "\n".join(
                [
                    f"database_url: sqlite:///{(data_dir / 'zhishi.db').as_posix()}",
                    f"storage_dir: {(data_dir / 'storage').as_posix()}",
                    f"image_base_dir: {(data_dir / 'storage' / 'images').as_posix()}",
                    "max_concurrency: 1",
                    "pdf_parse_policy: scanned_only",
                    "zhixu:",
                    "  base_url: http://127.0.0.1:8765",
                    "  timeout_seconds: 15",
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
    os.environ["ZHISHI_CONFIG"] = str(config_path)
    os.environ.setdefault("ZHISHI_APP_VERSION", "0.1-ios-probe")
    os.chdir(data_dir)
    return data_dir


def probe() -> dict:
    started = time.time()
    result: dict = {"ok": False}
    try:
        data_dir = _prepare_env()
        app_dir = Path(__file__).resolve().parent
        if str(app_dir) not in sys.path:
            sys.path.insert(0, str(app_dir))

        import src.main as backend_main
        from src.core.paths import frontend_dist_dir, is_ios, runtime_dir

        import cryptography
        import numpy
        import sqlalchemy

        result = {
            "ok": True,
            "platform": "ios",
            "python": sys.version.split()[0],
            "is_ios": is_ios(),
            "routes": len(backend_main.app.routes),
            "runtime_dir": str(runtime_dir()),
            "frontend_dist_dir": str(frontend_dist_dir()),
            "data_dir": str(data_dir),
            "sqlalchemy": sqlalchemy.__version__,
            "numpy": numpy.__version__,
            "cryptography": cryptography.__version__,
            "elapsed_ms": round((time.time() - started) * 1000, 1),
        }
        print(f"[backend-probe] imported src.main routes={result['routes']}", flush=True)
    except Exception as exc:  # noqa: BLE001
        result = {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
            "elapsed_ms": round((time.time() - started) * 1000, 1),
        }
        print(f"[backend-probe] failed: {result['error']}", flush=True)
    return result
