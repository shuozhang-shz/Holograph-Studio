#!/usr/bin/env bash
# Downloads and builds an isolated, minimal TinyTeX (XeLaTeX + STIX2 + Fandol + TikZ/math)
# for Holograph Studio on macOS (universal-darwin: arm64 + x86_64).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_DIR="${1:-$REPO_ROOT/runtime/tinytex}"
TINYTEX_VERSION="${TINYTEX_VERSION:-v2026.12.04}"
RELEASE_BASE_URL="${RELEASE_BASE_URL:-https://github.com/rstudio/tinytex-releases/releases/download}"
CTAN_MIRROR="${CTAN_MIRROR:-https://mirror.ctan.org/systems/texlive/tlnet}"
FORCE="${FORCE:-0}"
SKIP_SMOKE_TEST="${SKIP_SMOKE_TEST:-0}"

PACKAGE_FILE="$SCRIPT_DIR/tinytex-packages.txt"
MARKER_FILE="$TARGET_DIR/.holograph-tinytex-ready"
TEXBIN="$TARGET_DIR/bin/universal-darwin"

if [[ -f "$MARKER_FILE" && -x "$TEXBIN/xelatex" && "$FORCE" != "1" ]]; then
  echo "[fetch-tinytex] Already prepared at $TARGET_DIR (set FORCE=1 to rebuild)."
  exit 0
fi

echo "[fetch-tinytex] Building isolated minimal TinyTeX ($TINYTEX_VERSION) -> $TARGET_DIR"

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/holograph_tinytex.XXXXXX")"
cleanup() { rm -rf "$TMP_ROOT"; }
trap cleanup EXIT

rm -rf "$TARGET_DIR"
mkdir -p "$(dirname "$TARGET_DIR")"

ASSET_NAME="TinyTeX-0-darwin-${TINYTEX_VERSION}.tar.xz"
ASSET_URL="${RELEASE_BASE_URL}/${TINYTEX_VERSION}/${ASSET_NAME}"
echo "[fetch-tinytex] Downloading $ASSET_URL ..."
curl -fsSL --retry 3 -o "$TMP_ROOT/$ASSET_NAME" "$ASSET_URL"

mkdir -p "$TMP_ROOT/extract"
tar -xf "$TMP_ROOT/$ASSET_NAME" -C "$TMP_ROOT/extract"

if [[ -d "$TMP_ROOT/extract/.TinyTeX" ]]; then
  mv "$TMP_ROOT/extract/.TinyTeX" "$TARGET_DIR"
elif [[ -d "$TMP_ROOT/extract/TinyTeX" ]]; then
  mv "$TMP_ROOT/extract/TinyTeX" "$TARGET_DIR"
else
  FOUND_TLMGR="$(find "$TMP_ROOT/extract" -name tlmgr -type f -o -name tlmgr -type l | head -n 1)"
  [[ -n "$FOUND_TLMGR" ]] || { echo "Failed to locate extracted TinyTeX tree" >&2; exit 1; }
  mv "$(cd "$(dirname "$FOUND_TLMGR")/../.." && pwd)" "$TARGET_DIR"
fi

# Resolve actual bin subdir (universal-darwin on macOS)
if [[ ! -x "$TEXBIN/tlmgr" ]]; then
  TEXBIN="$(dirname "$(find "$TARGET_DIR/bin" -name tlmgr | head -n 1)")"
fi

ISO_CACHE="$TMP_ROOT/texcache"
mkdir -p "$ISO_CACHE/texmf-var" "$ISO_CACHE/texmf-config" "$ISO_CACHE/texmf-home" "$ISO_CACHE/xdg"

unset TEXMF TEXMFMAIN TEXMFDIST TEXMFROOT TEXMFLOCAL TEXMFHOME TEXMFVAR TEXMFCONFIG \
      TEXMFSYSVAR TEXMFSYSCONFIG TEXMFCNF TEXINPUTS BIBINPUTS BSTINPUTS \
      OSFONTDIR FONTCONFIG_FILE FONTCONFIG_PATH || true

export PATH="$TEXBIN:/usr/bin:/bin:/usr/sbin:/sbin"
export TEXMFROOT="$TARGET_DIR"
export TEXMFDIST="$TARGET_DIR/texmf-dist"
export TEXMFSYSVAR="$TARGET_DIR/texmf-var"
export TEXMFSYSCONFIG="$TARGET_DIR/texmf-config"
export TEXMFCNF="$TARGET_DIR/texmf-config:$TARGET_DIR/texmf-dist/web2c"
export TEXMFVAR="$ISO_CACHE/texmf-var"
export TEXMFCONFIG="$ISO_CACHE/texmf-config"
export TEXMFHOME="$ISO_CACHE/texmf-home"
export XDG_CACHE_HOME="$ISO_CACHE/xdg"

if [[ -n "$CTAN_MIRROR" ]]; then
  "$TEXBIN/tlmgr" option repository "$CTAN_MIRROR"
fi
"$TEXBIN/tlmgr" option docfiles 0
"$TEXBIN/tlmgr" option srcfiles 0
"$TEXBIN/tlmgr" option autobackup 0

PACKAGES=()
while IFS= read -r line; do
  line="${line%%#*}"
  line="$(echo "$line" | xargs)"
  [[ -n "$line" ]] && PACKAGES+=("$line")
done < "$PACKAGE_FILE"

echo "[fetch-tinytex] Installing ${#PACKAGES[@]} TeX Live packages..."
BATCH_SIZE=25
for ((i = 0; i < ${#PACKAGES[@]}; i += BATCH_SIZE)); do
  BATCH=("${PACKAGES[@]:i:BATCH_SIZE}")
  echo "[fetch-tinytex] Batch $((i / BATCH_SIZE + 1)): ${BATCH[*]}"
  ok=0
  for attempt in 1 2 3; do
    if "$TEXBIN/tlmgr" install "${BATCH[@]}"; then
      ok=1
      break
    fi
    sleep $((3 * attempt))
  done
  if [[ "$ok" -ne 1 ]]; then
    for pkg in "${BATCH[@]}"; do
      "$TEXBIN/tlmgr" install "$pkg"
    done
  fi
done

mkdir -p "$TARGET_DIR/texmf-config/web2c"
cat > "$TARGET_DIR/texmf-config/web2c/texmf.cnf" <<'EOF'
% Holograph Studio hardened TeX Live configuration
shell_escape = f
openout_any = p
openin_any = p
EOF

"$TEXBIN/mktexlsr"
"$TEXBIN/fmtutil-sys" --byfmt xelatex

rm -rf \
  "$TARGET_DIR/tlpkg/backups" \
  "$TARGET_DIR/texmf-dist/doc" \
  "$TARGET_DIR/texmf-dist/source" \
  "$TARGET_DIR/texmf-dist/fonts/afm" \
  "$TARGET_DIR/texmf-dist/fonts/source"
if [[ -d "$TARGET_DIR/texmf-var/web2c" ]]; then
  find "$TARGET_DIR/texmf-var/web2c" -mindepth 1 -maxdepth 1 -type d ! -name xetex -exec rm -rf {} +
fi
"$TEXBIN/mktexlsr"
rm -rf "$TARGET_DIR/tlpkg"

if [[ "$SKIP_SMOKE_TEST" != "1" ]]; then
  echo "[fetch-tinytex] Running isolated smoke tests..."
  for font in STIXTwoMath-Regular.otf STIXTwoText-Regular.otf STIXTwoText-Bold.otf STIXTwoText-Italic.otf FandolSong-Regular.otf FandolHei-Regular.otf; do
    resolved="$("$TEXBIN/kpsewhich" "$font")"
    if [[ -z "$resolved" || "$resolved" != "$TARGET_DIR"* ]]; then
      echo "Font smoke test failed for $font (resolved: '$resolved')" >&2
      exit 1
    fi
    echo "  [OK] $font -> $resolved"
  done

  SMOKE_DIR="$TMP_ROOT/smoke"
  mkdir -p "$SMOKE_DIR"
  cat > "$SMOKE_DIR/math_smoke.tex" <<'EOF'
\documentclass[10pt]{article}
\usepackage{amsmath}
\usepackage{mathtools}
\usepackage{xcolor}
\usepackage[version=4]{mhchem}
\usepackage{siunitx}
\usepackage{physics}
\usepackage{unicode-math}
\setmathfont{STIXTwoMath-Regular.otf}
\setmainfont{STIXTwoText-Regular.otf}[BoldFont=STIXTwoText-Bold.otf,ItalicFont=STIXTwoText-Italic.otf]
\setmathrm{STIXTwoText-Regular.otf}
\usepackage{xeCJK}
\setCJKmainfont{FandolSong-Regular.otf}
\begin{document}
$\frac{a+b}{\sqrt{x^2+1}} + \ce{2H2 + O2 -> 2H2O} + \SI{9.81}{m/s^2} + \pdv{u}{t} + \text{牛顿第二定律}$
\end{document}
EOF
  (cd "$SMOKE_DIR" && "$TEXBIN/xelatex" -interaction=nonstopmode -halt-on-error math_smoke.tex >/dev/null)
  test -f "$SMOKE_DIR/math_smoke.pdf"
  echo "  [OK] p6/texmath XeLaTeX compilation passed"

  cat > "$SMOKE_DIR/fig_smoke.tex" <<'EOF'
\documentclass[border=2pt]{standalone}
\usepackage{amsmath}
\usepackage{mathtools}
\usepackage{xcolor}
\usepackage[version=4]{mhchem}
\usepackage{siunitx}
\usepackage{unicode-math}
\setmathfont{STIXTwoMath-Regular.otf}
\setmainfont{STIXTwoText-Regular.otf}[BoldFont=STIXTwoText-Bold.otf,ItalicFont=STIXTwoText-Italic.otf]
\setmathrm{STIXTwoText-Regular.otf}
\usepackage{xeCJK}
\setCJKmainfont{FandolSong-Regular.otf}
\usepackage{tikz}
\usepackage{pgfplots}
\pgfplotsset{compat=1.18}
\usepackage{circuitikz}
\usepackage{chemfig}
\setchemfig{double bond sep=4.5pt}
\usepackage{tikz-cd}
\usetikzlibrary{arrows.meta,calc,angles,quotes,decorations.pathreplacing,positioning,shapes}
\begin{document}
\begin{tikzpicture}
  \draw[->, >=Stealth] (0,0) -- (2,0) node[right] {$x$};
  \draw (0,0) to[R=$R$] (0,2);
\end{tikzpicture}
\end{document}
EOF
  (cd "$SMOKE_DIR" && "$TEXBIN/xelatex" -interaction=nonstopmode -halt-on-error fig_smoke.tex >/dev/null)
  test -f "$SMOKE_DIR/fig_smoke.pdf"
  echo "  [OK] p8/figure XeLaTeX compilation passed"
fi

SIZE_MB="$(du -sm "$TARGET_DIR" | awk '{print $1}')"
cat > "$MARKER_FILE" <<EOF
{"version":"$TINYTEX_VERSION","platform":"darwin-universal","sizeMB":$SIZE_MB,"packagesCount":${#PACKAGES[@]}}
EOF
echo "[fetch-tinytex] SUCCESS: Isolated TinyTeX ready at $TARGET_DIR (${SIZE_MB} MB uncompressed)."
