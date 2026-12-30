#!/usr/bin/env bash
# 下载并校验 Python-Apple-support 的固定版本，然后生成 PoC Xcode 工程。
# 只在 macOS 上运行；iOS 构建请通过 GitHub Actions 的 macos runner 执行。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
POC="$ROOT/ios/runtime-poc"
CACHE="$ROOT/.build/python-apple-support"

VERSION="3.13-b20"
URL="https://github.com/beeware/Python-Apple-support/releases/download/${VERSION}/Python-3.13-iOS-support.b20.tar.gz"
SHA256="817b564fc4cc89be39ae1b165c8e1840efcbbfa3dfdd4e66dc2937319ce229a5"

mkdir -p "$CACHE"
TARBALL="$CACHE/Python-3.13-iOS-support.b20.tar.gz"
if [ ! -f "$TARBALL" ]; then
  echo "==> Downloading Python-Apple-support ${VERSION}"
  curl -fL --retry 3 --retry-delay 2 -o "$TARBALL" "$URL"
fi
echo "==> Verifying SHA256"
echo "${SHA256}  ${TARBALL}" | shasum -a 256 -c -

EXTRACTED="$CACHE/extracted-${VERSION}"
if [ ! -f "$EXTRACTED/Python.xcframework/Info.plist" ]; then
  rm -rf "$EXTRACTED"
  mkdir -p "$EXTRACTED"
  echo "==> Extracting Python.xcframework"
  tar -xzf "$TARBALL" -C "$EXTRACTED"
fi

rm -rf "$POC/Python.xcframework"
cp -R "$EXTRACTED/Python.xcframework" "$POC/Python.xcframework"
echo "==> Python.xcframework ready: $(du -sh "$POC/Python.xcframework" | cut -f1)"

if ! command -v xcodegen >/dev/null 2>&1; then
  echo "xcodegen is required: brew install xcodegen" >&2
  exit 1
fi
cd "$POC"
xcodegen generate
echo "==> Generated $POC/PythonRuntimePoC.xcodeproj"
