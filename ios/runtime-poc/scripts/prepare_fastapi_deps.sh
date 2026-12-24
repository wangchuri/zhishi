#!/usr/bin/env bash
# Phase 3 FastAPI PoC：把固定依赖安装到 fastapi_app_packages/{ios-simulator,ios-device}。
# 只在 macOS / CI 上运行；pydantic-core 使用固定 SHA256 的 iOS wheel。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
POC="$ROOT/ios/runtime-poc"
CACHE="$ROOT/.build/ios-wheels"
REQ="$POC/fastapi_requirements_ios.txt"
TARGET_ROOT="$POC/fastapi_app_packages"

PYTHON_BIN="${PYTHON_BIN:-python3}"
PIP=("$PYTHON_BIN" -m pip)

PREBUILT_DIR="$ROOT/ios/wheels/prebuilt"
WHEEL_SIM="pydantic_core-2.50.5-cp313-cp313-ios_15_0_x86_64_iphonesimulator.whl"
WHEEL_DEV="pydantic_core-2.50.5-cp313-cp313-ios_15_0_arm64_iphoneos.whl"
SHA_SIM="fd951a2278359c6d304098c6b47c71639b857a2fdb616a5665ec537360ccfb42"
SHA_DEV="54588149e4881a64c7310e440411c76a7a661ff9ab5659245e51535c483adf41"

mkdir -p "$CACHE"

# 使用本仓库 cibuildwheel 4.4.0 在 macOS CI 上自建的 pydantic-core 2.50.5
# iOS wheel（ios/wheels/prebuilt/）；若不存在，提示先运行 ios-wheels.yml。
use_prebuilt_wheel() {
  local name="$1" sha="$2"
  local src="$PREBUILT_DIR/$name"
  local dest="$CACHE/$name"
  if [ ! -f "$src" ]; then
    echo "ERROR: missing self-built wheel $src" >&2
    echo "Run the 'iOS Python Wheels' workflow or copy the cibuildwheel output there." >&2
    exit 1
  fi
  cp "$src" "$dest"
  echo "${sha}  ${dest}" | shasum -a 256 -c -
}

use_prebuilt_wheel "$WHEEL_SIM" "$SHA_SIM"
use_prebuilt_wheel "$WHEEL_DEV" "$SHA_DEV"

install_slice "ios-simulator" "ios_15_0_x86_64_iphonesimulator" "$WHEEL_SIM"
install_slice "ios-device" "ios_15_0_arm64_iphoneos" "$WHEEL_DEV"

echo "==> FastAPI iOS dependency slices ready"
