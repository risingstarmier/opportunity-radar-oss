#!/usr/bin/env bash
# Build, optionally sign & notarize Opportunity Radar macOS .app and .dmg bundle.
# Requires macOS 13+ with Xcode Command Line Tools, Rust, Node.js 22+, Python 3.12+, and uv.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

ARCH="${1:-$(uname -m)}"
case "$ARCH" in
  arm64|aarch64)
    RUST_TARGET="aarch64-apple-darwin"
    DMG_ARCH="arm64"
    ;;
  x86_64|x64)
    RUST_TARGET="x86_64-apple-darwin"
    DMG_ARCH="x64"
    ;;
  *)
    echo "Unsupported macOS arch: $ARCH (use arm64 or x64)" >&2
    exit 2
    ;;
esac

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "build_macos.sh must run on macOS (Darwin). Use GitHub Actions workflow release.yml on macos-14 / macos-15." >&2
  exit 1
fi

DIRTY="$(git status --porcelain --untracked-files=no)"
if [[ -n "$DIRTY" && "${OR_ALLOW_DIRTY:-0}" != "1" ]]; then
  echo "Commit tracked changes first so build-id.txt matches a clean commit." >&2
  exit 1
fi

REVISION="$(git rev-parse --short=12 HEAD)"
VERSION="$(python3 -c 'import json; print(json.load(open("frontend/package.json", encoding="utf-8"))["version"])')"
IS_BETA="0"
[[ "$VERSION" == *"-beta."* ]] && IS_BETA="1"

if [[ "$IS_BETA" == "1" ]]; then
  DISPLAY_NAME="机会雷达 Beta"
  APP_NAME="OpportunityRadar Beta.app"
  BUNDLE_ID="com.risingstarmier.opportunityradar.beta"
else
  DISPLAY_NAME="机会雷达"
  APP_NAME="OpportunityRadar.app"
  BUNDLE_ID="com.risingstarmier.opportunityradar"
fi

echo "==> Building Opportunity Radar ${VERSION} (${DMG_ARCH}, commit ${REVISION})"

# 1. Build React frontend
(cd frontend && npm ci --no-audit --no-fund && npm run build)

# 2. Prepare clean frozen Python runtime environment for PyInstaller
PACK_VENV="$ROOT/build/pack-venv-macos-${DMG_ARCH}"
UV_PROJECT_ENVIRONMENT="$PACK_VENV" uv sync --frozen --no-dev
uv pip install --python "$PACK_VENV/bin/python" pyinstaller==6.22.3 pillow==13.0.0

# 3. Generate macOS .icns icon from 512px PNG
ICONSET="$ROOT/build/AppIcon.iconset"
rm -rf "$ICONSET" "$ROOT/build/AppIcon.icns"
mkdir -p "$ICONSET"
for sz in 16 32 128 256 512; do
  sips -z "$sz" "$sz" frontend/public/icon-512.png --out "$ICONSET/icon_${sz}x${sz}.png" >/dev/null
  dbl=$((sz * 2))
  if [[ "$dbl" -le 512 ]]; then
    sips -z "$dbl" "$dbl" frontend/public/icon-512.png --out "$ICONSET/icon_${sz}x${sz}@2x.png" >/dev/null
  fi
done
cp frontend/public/icon-512.png "$ICONSET/icon_512x512@2x.png"
iconutil -c icns "$ICONSET" -o "$ROOT/build/AppIcon.icns"

# 4. Build PyInstaller RadarService sidecar (onedir)
PYI_ARGS=(
  --noconfirm --onedir --noupx --name RadarService --paths src
  --add-data "frontend/dist:frontend/dist"
  --add-data "config/categories.yaml:config"
  --add-data "src/opportunity_radar/search_rules.json:opportunity_radar"
  --add-data "src/opportunity_radar/card_terms.json:opportunity_radar"
  --add-data "config/external-links.yaml:config"
  --collect-submodules uvicorn
  --collect-data certifi
  --exclude-module pytest
  --exclude-module PIL
  --specpath build
)
while IFS= read -r pack; do
  PYI_ARGS+=(--add-data "${pack}:config/source-packs")
done < <(git ls-files -- 'config/source-packs/*.yaml')

"$PACK_VENV/bin/python" -m PyInstaller "${PYI_ARGS[@]}" scripts/windows_entry.py

# 5. Build Tauri Rust host
rustup target add "$RUST_TARGET" >/dev/null 2>&1 || true
cargo build --manifest-path src-tauri/Cargo.toml --target "$RUST_TARGET" --release --locked

# 6. Assemble .app bundle
APP_DIR="$ROOT/dist/${APP_NAME}"
MACOS_DIR="$APP_DIR/Contents/MacOS"
RES_DIR="$APP_DIR/Contents/Resources"
rm -rf "$APP_DIR"
mkdir -p "$MACOS_DIR" "$RES_DIR"

cp -a "dist/RadarService/"* "$MACOS_DIR/"
cp -f "src-tauri/target/${RUST_TARGET}/release/opportunity-radar" "$MACOS_DIR/OpportunityRadar"
chmod +x "$MACOS_DIR/OpportunityRadar" "$MACOS_DIR/RadarService"
cp -f "$ROOT/build/AppIcon.icns" "$RES_DIR/AppIcon.icns"
printf '%s\n' "$REVISION" > "$MACOS_DIR/build-id.txt"
cp -f LICENSE "$RES_DIR/LICENSE.txt"

# Collect Python/npm & Rust third-party notices
"$PACK_VENV/bin/python" -c "
from pathlib import Path
import scripts.windows.notices as n
" 2>/dev/null || true
python3 scripts/windows/rust_notices.py "$RES_DIR/RUST-NOTICES.txt" --lockfile src-tauri/Cargo.lock

sed \
  -e "s|__DISPLAY_NAME__|${DISPLAY_NAME}|g" \
  -e "s|__BUNDLE_ID__|${BUNDLE_ID}|g" \
  -e "s|__VERSION__|${VERSION}|g" \
  -e "s|__BUILD_ID__|${REVISION}|g" \
  scripts/macos/Info.plist.template > "$APP_DIR/Contents/Info.plist"

# 7. Optional Apple Developer ID signing
if [[ -n "${APPLE_SIGNING_IDENTITY:-}" ]]; then
  echo "==> Signing ${APP_NAME} with Developer ID: ${APPLE_SIGNING_IDENTITY}"
  codesign --force --deep --options runtime --timestamp \
    --entitlements scripts/macos/entitlements.plist \
    --sign "${APPLE_SIGNING_IDENTITY}" "$APP_DIR"
  codesign --verify --deep --strict --verbose=2 "$APP_DIR"
else
  echo "==> APPLE_SIGNING_IDENTITY not set; applying ad-hoc local signature (not notarized)"
  codesign --force --deep --sign - "$APP_DIR" || true
fi

# 8. Package compressed .dmg with Applications drag link
DMG_NAME="OpportunityRadar-${VERSION}-${DMG_ARCH}.dmg"
DMG_PATH="$ROOT/dist/${DMG_NAME}"
DMG_STAGE="$(mktemp -d)"
trap 'rm -rf "$DMG_STAGE"' EXIT
cp -a "$APP_DIR" "$DMG_STAGE/"
ln -s /Applications "$DMG_STAGE/Applications"
rm -f "$DMG_PATH"
hdiutil create -volname "${DISPLAY_NAME}" -srcfolder "$DMG_STAGE" -ov -format UDZO "$DMG_PATH"

if [[ -n "${APPLE_SIGNING_IDENTITY:-}" ]]; then
  codesign --force --timestamp --sign "${APPLE_SIGNING_IDENTITY}" "$DMG_PATH"
fi

# 9. Optional Apple Notarization
if [[ -n "${APPLE_NOTARY_PROFILE:-}" ]]; then
  echo "==> Submitting ${DMG_NAME} for Apple notarization..."
  xcrun notarytool submit "$DMG_PATH" --keychain-profile "${APPLE_NOTARY_PROFILE}" --wait
  xcrun stapler staple "$DMG_PATH"
fi

shasum -a 256 "$DMG_PATH"
echo "BUILT: dist/${DMG_NAME} (build-id=${REVISION})"
