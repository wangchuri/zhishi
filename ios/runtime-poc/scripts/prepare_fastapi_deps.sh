#!/usr/bin/env bash
# Phase 3 FastAPI PoC: install pinned dependencies into
# fastapi_app_packages/{ios-simulator,ios-device}.
# Run on macOS / CI. pydantic-core uses SHA256-pinned self-built iOS wheels.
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

# Use pydantic-core 2.50.5 iOS wheels built by cibuildwheel 4.4.0 in
# .github/workflows/ios-wheels.yml and stored under ios/wheels/prebuilt/.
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
  # Confirm the pydantic-core native extension matches the target iOS slice.
  local so
  so="$(find "$dest/pydantic_core" -maxdepth 1 -name '_pydantic_core*.so' | head -n 1)"
  if [ -z "$so" ]; then
    echo "ERROR: pydantic_core native extension missing in $dest" >&2
    exit 1
  fi
  echo "    $so"
  du -sh "$dest" | awk '{print "    size=" $1}'
}

use_prebuilt_wheel "$WHEEL_SIM" "$SHA_SIM"
use_prebuilt_wheel "$WHEEL_DEV" "$SHA_DEV"

install_slice "ios-simulator" "ios_15_0_x86_64_iphonesimulator" "$WHEEL_SIM"
install_slice "ios-device" "ios_15_0_arm64_iphoneos" "$WHEEL_DEV"

echo "==> FastAPI iOS dependency slices ready"
