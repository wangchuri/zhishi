#!/usr/bin/env python3
"""Prepare the Phase 5 backend-import probe inside the iOS FastAPI PoC.

- Installs fixed pure-Python + native iOS wheels into
  fastapi_app_packages/{ios-simulator,ios-device} (both slices).
- Copies backend/src + backend resources into fastapi_app/ (generated, ignored).
- PyYAML is pure-copied from its pinned sdist (no iOS wheel exists).

Run on macOS CI (Python 3.13). No macOS/Linux/Android binaries are used.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
POC = ROOT / "ios" / "runtime-poc"
WHEELS = ROOT / "ios" / "wheels"
CACHE = ROOT / ".build" / "ios-wheels" / "backend"
TARGET_ROOT = POC / "fastapi_app_packages"
REQ = POC / "backend_requirements_ios.txt"
LOCK = WHEELS / "native_lock.json"
PREBUILT = WHEELS / "prebuilt"

SLICES = {
    "ios-simulator": "ios_15_0_x86_64_iphonesimulator",
    "ios-device": "ios_15_0_arm64_iphoneos",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url: str, dest: Path, expected: str) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file():
        print(f"==> download {dest.name}")
        with urllib.request.urlopen(url, timeout=120) as resp, dest.open("wb") as fh:
            shutil.copyfileobj(resp, fh)
    actual = sha256(dest)
    if actual != expected:
        raise SystemExit(f"sha256 mismatch for {dest.name}: {actual} != {expected}")
    print(f"    sha256 OK {dest.name}")
    return dest


def install_slice(slice_name: str, platform: str, native_files: list[dict], pyyaml_sdist: Path) -> None:
    dest = TARGET_ROOT / slice_name
    links = CACHE / f"findlinks-{slice_name}"
    shutil.rmtree(dest, ignore_errors=True)
    shutil.rmtree(links, ignore_errors=True)
    dest.mkdir(parents=True)
    links.mkdir(parents=True)

    # pydantic-core is the self-built wheel (ios_15_0).
    pydantic_core = PREBUILT / (
        "pydantic_core-2.50.5-cp313-cp313-ios_15_0_x86_64_iphonesimulator.whl"
        if slice_name == "ios-simulator"
        else "pydantic_core-2.50.5-cp313-cp313-ios_15_0_arm64_iphoneos.whl"
    )
    shutil.copy2(pydantic_core, links / pydantic_core.name)

    # Native third-party wheels (matching SHA256 from native_lock.json).
    for info in native_files:
        src = CACHE / info["filename"]
        fetch(info["url"], src, info["sha256"])
        shutil.copy2(src, links / info["filename"])

    print(f"==> pip install {slice_name} ({platform})")
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--target",
        str(dest),
        "--no-deps",
        "--only-binary=:all:",
        "--platform",
        platform,
        "--python-version",
        "3.13",
        "--implementation",
        "cp",
        "--abi",
        "cp313",
        "--abi",
        "abi3",
        "--find-links",
        str(links),
        "-r",
        str(REQ),
    ]
    subprocess.run(cmd, check=True)

    # PyYAML: no iOS wheel -> copy pure-Python `yaml` package from the sdist.
    extract_dir = CACHE / "pyyaml-src"
    if not (extract_dir / "PyYAML-6.0.5" / "lib" / "yaml" / "__init__.py").is_file():
        shutil.rmtree(extract_dir, ignore_errors=True)
        extract_dir.mkdir(parents=True)
        with tarfile.open(pyyaml_sdist, "r:gz") as tf:
            tf.extractall(extract_dir, filter="data")
    yaml_src = extract_dir / "PyYAML-6.0.5" / "lib" / "yaml"
    yaml_dst = dest / "yaml"
    shutil.copytree(yaml_src, yaml_dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print("    PyYAML pure yaml/ copied (no _yaml extension)")

    size_mb = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()) / (1024 * 1024)
    print(f"    {slice_name}: {size_mb:.1f} MB")


def copy_backend_resources() -> None:
    app_dir = POC / "fastapi_app"
    src_root = ROOT / "backend" / "src"
    src_dst = app_dir / "src"
    shutil.rmtree(src_dst, ignore_errors=True)
    shutil.copytree(src_root, src_dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    for name in ("prompts", "skills", "official_plugins"):
        source = ROOT / "backend" / name
        destination = app_dir / name
        shutil.rmtree(destination, ignore_errors=True)
        if source.is_dir():
            shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            print(f"    copied backend/{name} -> fastapi_app/{name}")
    print("    copied backend/src -> fastapi_app/src")


def main() -> None:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    pyyaml_info = lock["pyyaml-6.0.5"]["files"][0]
    pyyaml_sdist = fetch(pyyaml_info["url"], CACHE / pyyaml_info["filename"], pyyaml_info["sha256"])

    for slice_name, platform in SLICES.items():
        is_sim = slice_name == "ios-simulator"
        native_files: list[dict] = []
        for key in ("sqlalchemy-2.0.49", "greenlet-3.5.1", "numpy-2.4.6", "cryptography-48.0.0", "cffi-2.0.0", "markupsafe-3.0.4", "lxml-6.1.3"):
            for info in lock[key]["files"]:
                name = info["filename"]
                if is_sim and "x86_64_iphonesimulator" in name:
                    native_files.append(info)
                elif not is_sim and "arm64_iphoneos" in name:
                    native_files.append(info)
        if len(native_files) != 7:
            raise SystemExit(f"{slice_name}: expected 7 native wheels, got {len(native_files)}")
        install_slice(slice_name, platform, native_files, pyyaml_sdist)

    copy_backend_resources()
    print("==> backend-import probe dependencies ready")


if __name__ == "__main__":
    main()
