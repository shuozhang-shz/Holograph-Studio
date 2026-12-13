#!/usr/bin/env bash
# Downloads and prepares a self-contained portable Python 3.12 runtime (python-build-standalone)
# with pinned core CPU dependencies for Holograph Studio on macOS (arm64 or x86_64).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_DIR="${1:-$REPO_ROOT/runtime/python}"
ARCH="${2:-$(uname -m)}"
PYTHON_VERSION="${PYTHON_VERSION:-3.12.16}"
RELEASE_TAG="${RELEASE_TAG:-20261201}"
RELEASE_BASE_URL="${RELEASE_BASE_URL:-https://github.com/astral-sh/python-build-standalone/releases/download}"
PIP_INDEX_URL="${PIP_INDEX_URL:-}"
FORCE="${FORCE:-0}"

case "$ARCH" in
  arm64|aarch64)
    TARGET_TRIPLE="aarch64-apple-darwin"
    ;;
  x86_64|amd64|x64)
    TARGET_TRIPLE="x86_64-apple-darwin"
    ;;
  *)
    echo "Unsupported macOS arch: $ARCH" >&2
    exit 1
    ;;
esac

REQ_FILE="$SCRIPT_DIR/requirements-core.txt"
PYTHON_BIN="$TARGET_DIR/bin/python3"
MARKER_FILE="$TARGET_DIR/.holograph-python-ready"

if [[ -f "$MARKER_FILE" && -x "$PYTHON_BIN" && "$FORCE" != "1" ]]; then
  echo "[fetch-python] Already prepared at $TARGET_DIR (set FORCE=1 to rebuild)."
  exit 0
fi

echo "[fetch-python] Building portable Python ${PYTHON_VERSION} (${TARGET_TRIPLE}) -> $TARGET_DIR"

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/holograph_py.XXXXXX")"
cleanup() { rm -rf "$TMP_ROOT"; }
trap cleanup EXIT

rm -rf "$TARGET_DIR"
mkdir -p "$(dirname "$TARGET_DIR")"

ASSET_NAME="cpython-${PYTHON_VERSION}+${RELEASE_TAG}-${TARGET_TRIPLE}-install_only_stripped.tar.gz"
ASSET_URL="${RELEASE_BASE_URL}/${RELEASE_TAG}/${ASSET_NAME}"
echo "[fetch-python] Downloading $ASSET_URL ..."
curl -fsSL --retry 3 -o "$TMP_ROOT/$ASSET_NAME" "$ASSET_URL"

mkdir -p "$TMP_ROOT/extract"
tar -xzf "$TMP_ROOT/$ASSET_NAME" -C "$TMP_ROOT/extract"
mv "$TMP_ROOT/extract/python" "$TARGET_DIR"

unset PYTHONPATH PYTHONHOME VIRTUAL_ENV CONDA_PREFIX || true
export PYTHONNOUSERSITE=1
export PYTHONUTF8=1

PIP_ARGS=(-m pip install --no-cache-dir --disable-pip-version-check -r "$REQ_FILE")
if [[ -n "$PIP_INDEX_URL" ]]; then
  PIP_ARGS+=(-i "$PIP_INDEX_URL")
fi
"$PYTHON_BIN" "${PIP_ARGS[@]}"

SITE_PACKAGES="$("$PYTHON_BIN" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")"
cat > "$SITE_PACKAGES/sitecustomize.py" <<'EOF'
"""Holograph Studio bundled Python bootstrap shim."""
import os
import sys


def _strip_unc(path):
    if not path:
        return path
    if path.startswith("\\\\?\\UNC\\") or path.startswith("\\\\?\\unc\\"):
        return "\\\\" + path[8:]
    if path.startswith("\\\\?\\"):
        return path[4:]
    if path.startswith("//?/"):
        return path[4:]
    return path


def _add_path(path, front=True):
    clean = _strip_unc(path)
    if clean and os.path.isdir(clean):
        norm = os.path.abspath(clean)
        if norm not in sys.path:
            if front:
                sys.path.insert(0, norm)
            else:
                sys.path.append(norm)


def _bootstrap():
    for var in ("HOLOGRAPH_VENDOR_DIR", "HOLOGRAPH_APP_DIR", "HOLOGRAPH_BACKEND_DIR"):
        _add_path(os.environ.get(var), front=True)

    res_dir = _strip_unc(os.environ.get("HOLOGRAPH_RESOURCE_DIR", ""))
    if res_dir:
        _add_path(os.path.join(res_dir, "app", "holograph"), front=True)
        _add_path(os.path.join(res_dir, "app", "backend"), front=True)

    py_root = os.path.abspath(_strip_unc(sys.prefix))
    base = os.path.dirname(os.path.dirname(py_root))
    for rel in (
        os.path.join("app", "holograph"),
        os.path.join("app", "backend"),
        os.path.join("vendor", "holograph"),
        "backend",
    ):
        _add_path(os.path.join(base, rel), front=True)

    ml_ext = _strip_unc(os.environ.get("HOLOGRAPH_ML_EXT_DIR", ""))
    if not ml_ext and os.environ.get("HOLOGRAPH_DATA_ROOT"):
        ml_ext = os.path.join(_strip_unc(os.environ["HOLOGRAPH_DATA_ROOT"]), "ml-ext")
    if ml_ext:
        ml_site = os.path.join(ml_ext, "site-packages")
        _add_path(ml_site, front=False)


_bootstrap()
EOF

echo "[fetch-python] Pruning test suites and unused stdlib GUI modules..."
rm -rf \
  "$SITE_PACKAGES"/numpy/tests \
  "$SITE_PACKAGES"/numpy/*/tests \
  "$SITE_PACKAGES"/scipy/*/tests \
  "$SITE_PACKAGES"/matplotlib/tests \
  "$SITE_PACKAGES"/matplotlib/mpl-data/sample_data \
  "$SITE_PACKAGES"/fontTools/*/tests \
  "$TARGET_DIR"/lib/python3.12/test \
  "$TARGET_DIR"/lib/python3.12/idlelib \
  "$TARGET_DIR"/lib/python3.12/tkinter \
  "$TARGET_DIR"/lib/python3.12/turtledemo \
  2>/dev/null || true

"$PYTHON_BIN" -m compileall -q "$SITE_PACKAGES"
"$PYTHON_BIN" -c "import numpy, scipy, PIL, cv2, matplotlib, pymupdf, fontTools, pypandoc, fastapi, uvicorn, pydantic; print('Imports OK:', numpy.__version__, pymupdf.__version__, pypandoc.get_pandoc_path())"

SIZE_MB="$(du -sm "$TARGET_DIR" | awk '{print $1}')"
cat > "$MARKER_FILE" <<EOF
{"pythonVersion":"$PYTHON_VERSION","releaseTag":"$RELEASE_TAG","platform":"$TARGET_TRIPLE","sizeMB":$SIZE_MB}
EOF
echo "[fetch-python] SUCCESS: Portable Python ready at $TARGET_DIR (${SIZE_MB} MB uncompressed)."
