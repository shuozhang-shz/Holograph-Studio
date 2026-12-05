#!/usr/bin/env bash
# Stages zero-install runtime resources (Python 3.12 + TinyTeX + Holograph + Backend)
# into src-tauri/resources/ for macOS DMG builds (arm64 or x86_64).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ARCH="${1:-$(uname -m)}"
INCLUDE_PRESET_DATA="${INCLUDE_PRESET_DATA:-0}"
PRESET_DATA_URL="${PRESET_DATA_URL:-https://github.com/Feynman724/holograph/releases/download/data-v1/holograph-data-v1.tar.gz}"
EXPECTED_PRESET_SHA256="b63a42d38b47e676635211ed063228839708fc8b8c8b85ef3c1d7dbfba052aac"

RUNTIME_DIR="$REPO_ROOT/runtime"
TINYTEX_SRC="$RUNTIME_DIR/tinytex"
PYTHON_SRC="$RUNTIME_DIR/python-${ARCH}"
RESOURCES_DIR="$REPO_ROOT/src-tauri/resources"

bash "$SCRIPT_DIR/fetch-tinytex.sh" "$TINYTEX_SRC"
bash "$SCRIPT_DIR/fetch-python-runtime.sh" "$PYTHON_SRC" "$ARCH"

echo "[stage-resources] Assembling $RESOURCES_DIR for macOS ($ARCH)..."
rm -rf "$RESOURCES_DIR"
mkdir -p "$RESOURCES_DIR/runtime" "$RESOURCES_DIR/app"
echo "Staged runtime resources for Holograph Studio." > "$RESOURCES_DIR/README.txt"

cp -R "$TINYTEX_SRC" "$RESOURCES_DIR/runtime/tinytex"
cp -R "$PYTHON_SRC" "$RESOURCES_DIR/runtime/python"

rsync -a \
  --exclude '.git' --exclude '.github' --exclude '__pycache__' --exclude '*.pyc' \
  --exclude 'data' --exclude 'runs' --exclude 'third_party' --exclude 'tmp' \
  --exclude 'docs' --exclude '*.egg-info' \
  "$REPO_ROOT/vendor/holograph/" "$RESOURCES_DIR/app/holograph/"

rsync -a \
  --exclude '.venv' --exclude '__pycache__' --exclude '*.pyc' \
  --exclude '.pytest_cache' --exclude 'tests' --exclude 'tmp' --exclude '*.egg-info' \
  "$REPO_ROOT/backend/" "$RESOURCES_DIR/app/backend/"

cp "$SCRIPT_DIR/THIRD_PARTY_LICENSES.md" "$RESOURCES_DIR/THIRD_PARTY_LICENSES.md"
for lic in LICENSE DATA_LICENSE.md NOTICE.md; do
  [[ -f "$REPO_ROOT/vendor/holograph/$lic" ]] && cp "$REPO_ROOT/vendor/holograph/$lic" "$RESOURCES_DIR/$lic"
done

if [[ "$INCLUDE_PRESET_DATA" == "1" ]]; then
  mkdir -p "$RESOURCES_DIR/preload" "$RUNTIME_DIR/cache"
  CACHE_TAR="$RUNTIME_DIR/cache/holograph-data-v1.tar.gz"
  if [[ ! -f "$CACHE_TAR" ]]; then
    echo "[stage-resources] Downloading preset data pack ($PRESET_DATA_URL)..."
    curl -fsSL --retry 3 -o "$CACHE_TAR" "$PRESET_DATA_URL"
  fi
  ACTUAL_SHA="$(shasum -a 256 "$CACHE_TAR" | awk '{print $1}')"
  if [[ "$ACTUAL_SHA" != "$EXPECTED_PRESET_SHA256" ]]; then
    echo "Preset pack SHA-256 mismatch: expected $EXPECTED_PRESET_SHA256, got $ACTUAL_SHA" >&2
    exit 1
  fi
  cp "$CACHE_TAR" "$RESOURCES_DIR/preload/holograph-data-v1.tar.gz"
  echo "$EXPECTED_PRESET_SHA256  holograph-data-v1.tar.gz" > "$RESOURCES_DIR/preload/SHA256SUMS"
  echo "[stage-resources] Verified preset data pack embedded in resources/preload/"
fi

# Deep-sign nested Mach-O binaries if APPLE_SIGNING_IDENTITY is provided in CI
if [[ -n "${APPLE_SIGNING_IDENTITY:-}" ]]; then
  echo "[stage-resources] Pre-signing bundled runtime binaries with $APPLE_SIGNING_IDENTITY ..."
  find "$RESOURCES_DIR/runtime" -type f \( -name "*.dylib" -o -name "*.so" -o -perm +111 \) | while read -r bin; do
    if file "$bin" | grep -q "Mach-O"; then
      codesign --force --options runtime --timestamp \
        --entitlements "$REPO_ROOT/src-tauri/entitlements.plist" \
        --sign "$APPLE_SIGNING_IDENTITY" "$bin"
    fi
  done
fi

echo "[stage-resources] Done: $(du -sh "$RESOURCES_DIR" | awk '{print $1}')"
