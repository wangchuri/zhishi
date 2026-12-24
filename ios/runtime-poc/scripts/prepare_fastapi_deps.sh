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

PYSWIFT_BASE="https://api.anaconda.org/download/PySwift/pydantic_core/2.46.4"
WHEEL_SIM="pydantic_core-2.46.4-cp313-cp313-ios_13_0_x86_64_iphonesimulator.whl"
WHEEL_DEV="pydantic_core-2.46.4-cp313-cp313-ios_13_0_arm64_iphoneos.whl"
SHA_SIM="73393df6febfef9e50b7888a4958bcaa71f691d6dff2276c8283ed2a6b5b3fff"
SHA_DEV="86c16d43bad7fbaa6dbd9aab124d34ab32965dc524803cb2f9170aff267b3dc0"

mkdir -p "$CACHE"

fetch_wheel() {
  local name="$1" url="$2" sha="$3"
  local dest="$CACHE/$name"
  if [ ! -f "$dest" ]; then
    echo "==> Downloading $name"
    curl -fL --retry 3 --retry-delay 2 -o "$dest" "$url"
  fi
  echo "${sha}  ${dest}" | shasum -a 256 -c -
}

install_slice() {
  local slice="$1" platform="$2" wheel_name="$3"
  local dest="$TARGET_ROOT/$slice"
  local links="$CACHE/findlinks-$slice"
  rm -rf "$dest" "$links"
  mkdir -p "$dest" "$links"
  cp "$CACHE/$wheel_name" "$links/"
  echo "==> Installing $slice ($platform)"
  "${PIP[@]}" install \
    --target "$dest" \
    --no-deps \
    --only-binary=:all: \
    --platform "$platform" \
    --python-version 3.13 \
    --implementation cp \
    --abi cp313 \
    --find-links "$links" \
    -r "$REQ"
  # 确认 pydantic-core 的原生扩展确实是对应 iOS slice。
  local so
  so="$(find "$dest/pydantic_core" -maxdepth 1 -name '_pydantic_core*.so' | head -n 1)"
  if [ -z "$so" ]; then
    echo "ERROR: pydantic_core native extension missing in $dest" >&2
    exit 1
  fi
  echo "    $so"
  du -sh "$dest" | awk '{print "    size=" $1}'
}

fetch_wheel "$WHEEL_SIM" "$PYSWIFT_BASE/$WHEEL_SIM" "$SHA_SIM"
fetch_wheel "$WHEEL_DEV" "$PYSWIFT_BASE/$WHEEL_DEV" "$SHA_DEV"

install_slice "ios-simulator" "ios_13_0_x86_64_iphonesimulator" "$WHEEL_SIM"
install_slice "ios-device" "ios_13_0_arm64_iphoneos" "$WHEEL_DEV"

echo "==> FastAPI iOS dependency slices ready"
