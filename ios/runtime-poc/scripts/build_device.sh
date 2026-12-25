#!/usr/bin/env bash
# Build, sign and install BackendServerPoC on a connected iPhone (e.g. iPhone XR).
#
# This must run on macOS with Xcode + a signed-in Apple ID. CI never runs this
# script (it cannot access a user's device or signing identity).
#
# Required env:
#   DEVELOPMENT_TEAM  Apple Team ID (10 chars)
#   DEVICE_UDID       xcrun devicectl list devices  -> Identifier
# Optional:
#   BUNDLE_ID         unique bundle id, default com.zhishi.backendserverpoc
#   SKIP_PREP=1       skip prepare.sh / dependency / frontend steps
set -euo pipefail

: "${DEVELOPMENT_TEAM:?Set DEVELOPMENT_TEAM to your Apple Team ID}"
: "${DEVICE_UDID:?Set DEVICE_UDID to your iPhone XR UDID}"
BUNDLE_ID="${BUNDLE_ID:-com.zhishi.backendserverpoc}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
POC="$ROOT/ios/runtime-poc"
cd "$ROOT"

if [ "${SKIP_PREP:-0}" != "1" ]; then
  if [ ! -d "$POC/Python.xcframework" ]; then
    bash "$POC/scripts/prepare.sh"
  fi
  python3 "$POC/scripts/prepare_backend_deps.py"
  (cd "$ROOT/frontend" && npm ci --no-audit --no-fund && npm run build)
  rm -rf "$POC/fastapi_app/web"
  cp -R "$ROOT/frontend/dist" "$POC/fastapi_app/web"
  # 3.13 bytecode precompile is optional; same step as CI.
  python3 -m compileall -q -f --invalidation-mode unchecked-hash "$POC/fastapi_app" || true
fi

mkdir -p "$POC/build-device"
cd "$POC"

echo "==> Building BackendServerPoC for device $DEVICE_UDID (team $DEVELOPMENT_TEAM, bundle $BUNDLE_ID)"
xcodebuild \
  -project PythonRuntimePoC.xcodeproj \
  -scheme BackendServerPoC \
  -configuration Release \
  -destination "platform=iOS,id=$DEVICE_UDID" \
  -derivedDataPath build-device \
  -allowProvisioningUpdates \
  DEVELOPMENT_TEAM="$DEVELOPMENT_TEAM" \
  PRODUCT_BUNDLE_IDENTIFIER="$BUNDLE_ID" \
  CODE_SIGN_STYLE=Automatic \
  build 2>&1 | tee build-device/build-device.log

APP="build-device/Build/Products/Release-iphoneos/BackendServerPoC.app"
test -d "$APP"

if ! command -v xcrun >/dev/null 2>&1; then
  echo "xcrun not found; install Xcode command line tools." >&2
  exit 1
fi

echo "==> Installing $APP"
xcrun devicectl device install app --device "$DEVICE_UDID" "$APP"

echo "==> Launching $BUNDLE_ID"
xcrun devicectl device process launch --device "$DEVICE_UDID" "$BUNDLE_ID" || true

echo "Done. Open Xcode Console / Console.app and filter ZHISHI_POC_ for startup logs."
echo "Note: a free Apple ID provisioning profile expires after ~7 days; re-run to re-sign."
