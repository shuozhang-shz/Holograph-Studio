# Holograph Studio — Platform, Desktop Shell & Zero-Install Packaging Strategy

**Owner**: `platform-engineer`  
**Target Platforms**: Windows 10/11 x64 (`.exe` NSIS installer) & macOS 12+ (`aarch64` Apple Silicon `.dmg` + `x86_64` Intel `.dmg`)  
**Upstream Engine**: `Feynman724/holograph` (`v0.1.0`, data release `data-v1`)

---

## 1. Local Windows Environment Audit

Audited on workspace `e:\Holograph` (`Microsoft Windows NT 10.0.26300.0`, `AMD64`, PowerShell 5.1) without installing any new toolchains.

### 1.1 Hardware & Storage

| Resource | Audited Value | Packaging / Runtime Relevance |
|---|---|---|
| OS & Arch | Windows 11 (`10.0.26300.0`), `AMD64` | Native Win64 build & WebView2 target |
| GPU | **NVIDIA GeForce RTX 4060 Ti (8188 MiB VRAM)** | Capable of local CUDA personal handwriting profiling (`holograph profile`) |
| NVIDIA Driver / CUDA | Driver `617.42`, **CUDA UMD 13.4** | Supports PyTorch CUDA 12.x (`cu124`/`cu126`/`cu128`) & 13.x wheels |
| Disk `C:\` | 202.35 GB used / **683.37 GB free** | Ample system headroom |
| Disk `E:\` | 170.07 GB used / **317.66 GB free** | Active workspace & recommended default user data root for local dev |
| Disks `D:\` / `G:\` | 275.83 GB free / 677.02 GB free | Additional storage available |

### 1.2 Installed & Missing Toolchains

| Tool / Component | Status | Exact Path / Version | Notes |
|---|---|---|---|
| **Node.js** | Installed (in `PATH`) | `v26.13.1` (`C:\Program Files\nodejs\node.exe`) | Ready for React/Vite/Tauri CLI |
| **npm / npx** | Installed (in `PATH`) | `11.20.0` (`npm.cmd` / `npx.cmd`) | **PowerShell 5.1 Gotcha**: ExecutionPolicy is `Undefined` (defaults to `Restricted`), blocking `npm.ps1`/`npx.ps1`. Scripts & agents must invoke `npm.cmd` / `npx.cmd`. |
| **Python** | Installed (in `PATH`) | `3.12.10` (`C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe`) | `py` launcher, `pip`, and `PYTHONUTF8=1` present |
| **GitHub CLI (`gh`)** | Installed & logged in | `2.102.0` (`shuozhang-shz`, scopes: `repo`, `read:org`, `gist`) | Ready for GitHub Actions & release workflows |
| **Visual Studio 2022 + MSVC** | **Already Installed** (not in `PATH`, discoverable via `vswhere`) | `Visual Studio Community 2022` `17.14.16+36518.9` at `E:\Program Files\Microsoft Visual Studio\2022\Community`, **MSVC `14.44.35207`** (`cl.exe`, `link.exe`, `lib.exe`, `nmake.exe`, `vcvars64.bat` verified) | **Eliminates the 4–6 GB Visual Studio Build Tools prerequisite for Tauri 2!** |
| **Windows 10/11 SDK** | **Already Installed** (registered in `KitsRoot10`) | `10.0.26100.0` at `E:\Windows Kits\10` (`Include`, `Lib`, `rc.exe`, `mt.exe`, `signtool.exe` verified) | Ready for Rust MSVC linking & Windows resource embedding |
| **WebView2 Runtime** | **Already Installed** | `158.0.4370.45` (`HKLM\...\EdgeUpdate\Clients\{F3017226-...}`) | Tauri 2 WebView runtime ready out of the box |
| **Git** | **Already Installed** (not in `PATH`) | `git 2.50.1.windows.1` inside VS 2022 (`...\Team Explorer\Git\cmd\git.exe`) | Usable via full path or PATH prepend; standalone Git optional |
| **winget** | Installed (in `PATH`) | `v1.29.380` | `Rustlang.Rustup` (`v1.29.3`) verified available in winget catalog |
| **Rust / Cargo (`rustup`)** | **Missing** | Checked `$USERPROFILE\.cargo`, `E:\`, `D:\` — not present | **Sole missing prerequisite for native Tauri 2 builds** (~250 MB download) |
| **NSIS / WiX** | Not installed globally | Not required manually | Tauri 2's `tauri-bundler` auto-downloads portable NSIS/WiX into `%LOCALAPPDATA%\tauri` during `tauri build` |
| **XeLaTeX / TeX Live** | Not installed globally | None | **Intentional**: Holograph Studio bundles isolated TinyTeX |

---

## 2. Desktop Shell Feasibility & Tauri 2 vs Electron Evaluation

### 2.1 Can Tauri 2 Build Natively on This Machine?

**Almost immediately — only Rustup (`rustc` + `cargo`) is missing.**

The primary pain point for Tauri 2 on Windows is normally downloading and installing 4–6 GB of Visual Studio C++ Build Tools and Windows SDK. Because this machine **already has**:
- Visual Studio Community 2022 (`17.14.16`) with **MSVC `14.44.35207`** on `E:\`,
- **Windows SDK `10.0.26100.0`** on `E:\Windows Kits\10` (registered in `KitsRoot10`), and
- **Edge WebView2 Runtime `158.0.4370.45`**,

enabling full native Tauri 2 development and NSIS `.exe` bundling requires only installing **Rustup** (~250 MB download, ~1 GB installed, ~1–2 minutes). To keep `C:\` clean if desired, `RUSTUP_HOME` and `CARGO_HOME` can optionally be placed on `E:\` (e.g., `E:\.rustup`, `E:\.cargo`), or installed with default `winget install --id Rustlang.Rustup -e` and `rustup default stable-x86_64-pc-windows-msvc`.

> **Build-script note for non-standard `E:\` VS2022 path**: Rust's `cc` crate and `rustc` discover VS2022 via `vswhere.exe` (at standard `C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe`) and `KitsRoot10` registry key, so standard `cargo build` should auto-locate `link.exe` and SDK libs on `E:\`. Our build wrapper (`scripts/build-desktop.ps1`) will additionally fall back to importing `vcvars64.bat` if `link.exe` is ever unresolved.

### 2.2 Objective Comparison: Tauri 2 vs Electron

| Dimension | Tauri 2 (Rust + System WebView) | Electron (Chromium + Node.js) | Impact on Holograph Studio |
|---|---|---|---|
| **Local build prerequisites on this PC** | Needs only `Rustlang.Rustup` (~250 MB); MSVC 14.44, WinSDK 10.0.26100, WebView2 already present | Zero new compilers (works today with Node 26 + `npm.cmd`) | Minimal delta (~2 min setup for Tauri 2) |
| **Shell installer overhead** *(on top of ~140 MB compressed Python + TinyTeX)* | **+4–8 MB** compressed (~15–20 MB installed) | **+100–130 MB** compressed (~250–350 MB installed) | **Major win for Tauri 2**: keeps zero-install base installer around ~180–220 MB instead of ~320–360 MB |
| **Idle RAM footprint** | **~50–90 MB** | **~220–380 MB** | **Major win for Tauri 2**: preserves RAM/VRAM headroom during concurrent XeLaTeX + PyMuPDF + PyTorch CUDA profiling |
| **macOS Apple-native UX** | Native `NSWindow`, `titleBarStyle: "Overlay"`, vibrancy, native menus/dialogs, native WKWebView scrolling/gestures | Custom Chromium window emulation; heavier feel & higher battery drain | **Strong match** for Texifier / Apple-native studio aesthetic |
| **Cross-platform Web engine parity** | WebView2 (Chromium) on Windows vs WKWebView (WebKit) on macOS | Identical Chromium on both OSes | Mitigable (see §2.3): never rely on browser-native `<iframe type="application/pdf">`; render paginated preview via sidecar PNG/SVG or PDF.js canvas |
| **Sidecar & OS process control** | Native Rust Win32 Job Objects (`KILL_ON_JOB_CLOSE`) + Unix process groups; zero Node runtime overhead | Node `child_process` (requires extra native helper or `taskkill` for reliable Win32 tree cleanup) | **Cleaner in Tauri 2** for orphan-free Python + XeLaTeX cleanup |
| **Security & IPC boundary** | Fine-grained Tauri v2 Capabilities/Permissions; Rust injects sidecar bearer token directly via IPC command | Preload `contextBridge`; must carefully harden `nodeIntegration: false` & `sandbox: true` | **Stronger defaults in Tauri 2** |
| **Cold build / CI time** | Rust cold compile ~2–4 min (cached in GHA ~45s) | JS bundle ~30s | Minor CI trade-off; fully mitigated by `Swatinem/rust-cache` |

### 2.3 Recommendation

**Strongly recommend Tauri 2 (`@tauri-apps/api` v2 + Rust host + React/TypeScript/Vite frontend).**

1. It directly satisfies the user's stated architecture preference, Apple-native aesthetic, and minimal footprint goals.
2. With MSVC 14.44 + Windows SDK 10.0.26100 + WebView2 already installed on this machine, the sole missing dependency (`Rustlang.Rustup`) is lightweight and low-risk.
3. **Cross-engine rendering rule (WebView2 vs WKWebView)**: To guarantee pixel-identical preview rendering on Windows and macOS, the live preview pane MUST render either high-DPI rasterized page images / vector SVG returned by the Python sidecar (PyMuPDF already produces both PDF and crisp PNG pages!) or `pdfjs-dist` on `<canvas>` — **never** the browser's built-in PDF plugin iframe.
4. **Contingency**: Only fall back to Electron if the coordinator explicitly forbids installing `Rustlang.Rustup` (~250 MB).

---

## 3. Zero-Install Architecture & Custom Data Root Strategy

### 3.1 Critical Upstream Constraint Found in Source Audit

Inspection of `vendor/holograph/holograph/env.py`, `p6/texmath.py`, `p8/figure.py`, `p11/read.py`, and `holograph/cli.py` revealed a critical packaging constraint:

- Upstream `env.find_root()` locates `HOLOGRAPH_HOME` by checking `os.path.isdir(os.path.join(d, "p1")) and os.path.isdir(os.path.join(d, "p3"))`, then `env.setup()` calls **`os.chdir(ROOT)`**.
- Upstream modules read and write relative paths inside `cwd`:
  - `data/p1/*`, `data/p3/preset_*`, `data/p3/<user_hand>` (presets + personal hands)
  - `data/p6/texmath_cache.pkl`, `data/p8/fig_cache.pkl` (mutable layout caches!)
  - `data/p9/textures/` (optional photo desk textures; overridable via `FN_TEXTURES`)
  - `data/p11/export/<name>/` and `tmp/sheet_photos/<name>/` (mutable profiling intermediates)
  - `data/sdt/` (`HOLOGRAPH_SDT_DATA`), `data/sdt_en/`, `runs/b2/recog*.pt`, `third_party/sdt/` (`FN_SDT`)
  - `glyphsheet/p11/*.pdf` and `glyphsheet/index.html` (read-only blank sheets)

Inside a properly installed desktop application (`C:\Program Files\Holograph Studio\` or `/Applications/Holograph Studio.app/Contents/Resources/`):
1. The app bundle directory is **read-only** for standard Windows users and **cryptographically sealed** by macOS code signing — mutating files inside it fails with `PermissionError` or breaks macOS codesign validation.
2. Users explicitly require selecting a custom drive/folder (e.g., `E:\HolographData`) for models, preset data, caches, and outputs.

### 3.2 Immutable App Bundle vs Mutable User Data Root

Holograph Studio cleanly separates the **read-only application bundle** from the **user-chosen writable Data Root**:

```text
[READ-ONLY APP BUNDLE: <app_resources_dir>]
  Windows: %LOCALAPPDATA%\Programs\Holograph Studio\resources\  (or C:\Program Files\...)
  macOS:   /Applications/Holograph Studio.app/Contents/Resources/
├── runtime/
│   ├── python/                 # python-build-standalone 3.12 + core CPU wheels + sitecustomize.py
│   │   └── ...                 # includes pypandoc_binary (pandoc) + fastapi/uvicorn
│   └── tinytex/                # minimal XeLaTeX + STIX2 + Fandol + Holograph TeX packages
│       ├── bin/windows/        # (Win) xelatex.exe, kpsewhich.exe, ...
│       ├── bin/universal-darwin/ # (macOS) xelatex, kpsewhich, ...
│       ├── texmf-dist/
│       ├── texmf-var/
│       └── texmf-config/
├── app/
│   ├── holograph/              # read-only upstream source (holograph/, p1..p11/, glyphsheet/)
│   └── backend/                # Holograph Studio FastAPI sidecar service
└── THIRD_PARTY_LICENSES.md     # bundled legal notices & license texts
```

```text
[TINY BOOTSTRAP POINTER: <os_app_config_dir>/bootstrap.json]  (~500 bytes, never moves)
  Windows: %APPDATA%\HolographStudio\bootstrap.json
  macOS:   ~/Library/Application Support/HolographStudio/bootstrap.json
  Schema:
  {
    "version": 1,
    "dataRoot": "E:\\HolographData",
    "paths": {
      "modelsDir": "E:\\HolographData\\data",
      "cacheDir":  "E:\\HolographData\\cache",
      "outputDir": "E:\\HolographData\\outputs",
      "mlExtDir":  "E:\\HolographData\\ml-ext"
    }
  }
```

```text
[WRITABLE USER DATA ROOT: <data_root>, e.g., E:\HolographData]
├── studio-config.json          # UI preferences, theme, language, mirror URL, recent docs
├── glyphsheet/                 # Version-stamped copy (~3.7 MB) synced from app/holograph/glyphsheet/
├── data/
│   ├── p1/                     # cjk_307_t045.pkl, mw_symbols*.pkl (from holograph-data-v1)
│   ├── p3/                     # preset_neat/..preset_neatest/ + user personal hand profiles
│   ├── p7/                     # mw_symbols_clean.pkl
│   ├── p9/textures/            # Optional photo desk textures
│   ├── p11/export/             # Parsed user glyph sheets
│   └── sdt/ & sdt_en/          # Optional SDT content files & EN checkpoint
├── runs/
│   └── b2/                     # recog.pt, recog_eval.pt (from holograph-models-v1)
├── cache/
│   ├── texmath_cache.pkl       # Redirected p6.texmath cache
│   ├── fig_cache.pkl           # Redirected p8.figure cache
│   ├── texmf-var/              # Writable TeX / fontconfig cache
│   ├── texmf-config/           # Isolated user TeX config
│   ├── texmf-home/             # Isolated empty TEXMFHOME
│   ├── xdg/                    # XDG_CACHE_HOME for fontconfig
│   └── previews/               # Ephemeral preview renders (auto-pruned by LRU size cap)
├── ml-ext/
│   ├── manifest.json           # Installed PyTorch/CUDA wheel & SDT version metadata
│   ├── site-packages/          # Isolated optional PyTorch/CUDA + [gpu,photo] overlay
│   └── sdt/                    # Optional SDT repo + model_zoo/Chinese checkpoint (FN_SDT)
├── projects/                   # Saved Studio documents & auto-save snapshots
├── outputs/                    # Default exported PDFs / PNGs / JPGs
├── tmp/                        # Working temp dir (auto-cleaned on startup/shutdown)
└── logs/                       # Rotating sidecar + XeLaTeX diagnostic logs
```

### 3.3 Workspace Bridge (Zero Upstream Edits, Zero Windows Symlinks)

To avoid requiring Windows admin/Developer Mode symlinks AND avoid modifying `vendor/holograph/`:
1. Bundled Python ships a tiny `site-packages/sitecustomize.py` activated **only** when `HOLOGRAPH_DATA_ROOT` is set in the environment:
   - Prepends `HOLOGRAPH_APP_DIR` (`<resources>/app/holograph`) and `HOLOGRAPH_BACKEND_DIR` (`<resources>/app/backend`) to `sys.path`.
   - If `<ml_ext_dir>/site-packages` exists and `HOLOGRAPH_ML_ENABLED=1`, appends it to `sys.path` (and calls `os.add_dll_directory` on Windows for `torch/lib` if needed).
   - Installs a lightweight import hook (or monkey-patch at sidecar boot + subprocess boot) so `holograph.env.find_root()` returns `HOLOGRAPH_DATA_ROOT` instead of requiring `p1/` and `p3/` inside `DATA_ROOT`.
2. Sidecar redirects `p6.texmath` and `p8.figure` cache paths to `<cache_dir>/texmath_cache.pkl` and `<cache_dir>/fig_cache.pkl` (overriding `TexMath(cache_path=...)` and `p8.figure.CACHE`), and sets `FN_TEXTURES`, `FN_SDT`, `HOLOGRAPH_SDT_DATA`, `FN_TEXBIN`, and `FN_PANDOC`.
3. On startup / version upgrade, sidecar copies the ~3.7 MB read-only `glyphsheet/` assets into `<data_root>/glyphsheet/` if missing or outdated (so `cmd_sheet` and `p11.read` resolve `glyphsheet/p11/*.pdf` natively).
4. **Result**: Both in-process calls AND subprocess calls (`python -m p11.read`, `python -m p11.build`) run cleanly with `cwd=<data_root>`, writing 100% of mutable files into user storage while keeping the installed app directory strictly read-only.

### 3.4 Custom Directory Selection & Safe Relocation Flow

- **First-Run Wizard**: Before downloading the 202 MB preset pack, prompts the user to confirm or change `Data Root` (showing drive free space, warning if `< 2 GB` free or `< 7 GB` if enabling ML training).
- **In-App Relocation** (Settings → Storage):
  1. Quiesce active render/training jobs and display progress modal.
  2. Verify target path is writable, not inside the app install dir, not a subfolder of the current data root, and has `>= 1.2×` current data size free.
  3. Copy directory contents with file-count + size verification (or instant atomic move if same volume).
  4. Atomically write `bootstrap.json.tmp` → `os.replace` → `bootstrap.json`.
  5. Restart Python sidecar with new `HOLOGRAPH_DATA_ROOT` and run `/api/v1/health` verification.
  6. Offer one-click cleanup of old data directory only after new location passes health check.

---

## 4. Bundled Minimal XeLaTeX (TinyTeX) Strategy & Isolation

### 4.1 Exact Upstream TeX & Font Dependency Audit

Derived directly from `p6/texmath.py`, `p8/figure.py`, `p9/papers.py`, and `tests/courses/*.tex`:

| Category | Exact Upstream Requirement | TeX Live / `tlmgr` Packages |
|---|---|---|
| **Engine & Tools** | `xelatex`, `kpsewhich` (called by `p6/texmath.py:_font()` and `p9/papers.py:_fandol()`) | `xetex`, `latex-bin`, `kpathsea`, `dvipdfmx`, `tex-ini-files`, `hyphen-base`, `unicode-data` |
| **Core Math & Formatting** (`p6/texmath.py`) | `article`, `amsmath`, `mathtools`, `xcolor`, `l3kernel`, `l3packages` | `latex`, `amsmath`, `mathtools`, `amsfonts`, `xcolor`, `graphics`, `tools`, `etoolbox`, `l3kernel`, `l3packages`, `l3backend`, `iftex`, `xkeyval`, `kvoptions`, `infwarerr`, `epstopdf-pkg` |
| **Chemistry, Units & Physics** (`p6/texmath.py`) | `\usepackage[version=4]{mhchem}`, `\usepackage{siunitx}`, `\usepackage{physics}` | `mhchem`, `chemgreek`, `siunitx`, `translations`, `physics`, `calc` |
| **Unicode Math & CJK** (`p6/texmath.py`) | `\usepackage{unicode-math}`, `\usepackage{xeCJK}` | `unicode-math`, `fontspec`, `xecjk`, `filehook`, `lm`, `lm-math`, `ctex` *(or minimal `xecjk` + `fandol` + `zhnumber`)* |
| **Mandatory OpenType Fonts** (`p6/texmath.py` & `p9/papers.py`) | `STIXTwoMath-Regular.otf`, `STIXTwoText-{Regular,Bold,Italic}.otf`, `FandolSong-Regular.otf`, **`FandolHei-Regular.otf`** | **`stix2-otf`**, **`fandol`** *(verified via `kpsewhich`)* |
| **TikZ & Scientific Figures** (`p8/figure.py`) | `standalone`, `tikz` (`arrows.meta`, `calc`, `angles`, `quotes`, `decorations.pathreplacing`, `positioning`, `shapes`), `pgfplots` (`compat=1.18`), `circuitikz`, `chemfig`, `tikz-cd` | `standalone`, `pgf`, `pgfplots`, `circuitikz`, `chemfig`, `simplekv`, `tikz-cd`, `xstring`, `ms`, `pgfopts`, `varwidth`, `preview` |
| **Common Course / Pandoc Preamble Packages** (`tests/courses/*.tex`) | Common math/table macros in user `.tex`/`.md` files | `booktabs`, `array`, `longtable`, `parskip`, `microtype`, `upquote`, `bookmark`, `hyperref`, `xurl`, `geometry`, `enumitem`, `cancel`, `bm`, `cases`, `esint`, `stmaryrd`, `mathrsfs`, `dsfont`, `multirow` |

### 4.2 Deterministic TinyTeX Build Pipeline

Verified upstream release assets from `rstudio/tinytex-releases` (`v2026.12.04`):
- **Windows x64 base**: `TinyTeX-0-windows-v2026.12.04.exe` (**23.2 MB**, minimal TeX Live infra + `tlmgr`)
- **macOS base (Universal arm64 + x64)**: `TinyTeX-0-darwin-v2026.12.04.tar.xz` (**1.6 MB**, `universal-darwin` universal Mach-O binaries + `tlmgr`)

Build steps (implemented in `scripts/build-tinytex.ps1` for Windows and `scripts/build-tinytex.sh` for macOS):
1. Extract pinned `TinyTeX-0` release into `build/staging/tinytex/`.
2. Configure `tlmgr` for minimal footprint and reproducibility:
   - `tlmgr option docfiles 0`
   - `tlmgr option srcfiles 0`
   - `tlmgr option autobackup 0`
   - Pin TeX Live repository snapshot or verify release date in lock metadata.
3. Install all packages from `scripts/tinytex-packages.txt` via `tlmgr install`.
4. Pre-generate `xelatex.fmt` (`fmtutil-sys --byfmt xelatex`) and rebuild filename database (`mktexlsr`).
5. **Security hardening**: Write `shell_escape = f` into `texmf-config/web2c/texmf.cnf` so arbitrary user `.md`/`.tex` input can never execute host shell commands via `\write18`.
6. **Prune bloat**: Remove `tlpkg/backups`, `texmf-dist/doc`, `texmf-dist/source`, unused `pdftex`/`luatex` format files, and `tlmgr` temp logs.
   - Expected footprint: **~120–160 MB uncompressed**, **~50–70 MB compressed** inside NSIS/DMG.
7. **Mandatory Build-Time Smoke Test** (runs inside clean isolated env, fails CI if any test breaks):
   - `kpsewhich STIXTwoMath-Regular.otf STIXTwoText-Regular.otf FandolSong-Regular.otf FandolHei-Regular.otf` — all 4 must resolve inside `build/staging/tinytex/`.
   - Compile `p6.texmath` test batch: `\frac{a+b}{\sqrt{x^2+1}}`, `\begin{pmatrix}1&2\\3&4\end{pmatrix}`, `\ce{2H2 + O2 -> 2H2O}`, `\SI{9.81}{m/s^2}`, `\pdv{u}{t} = \alpha \laplacian u`, `\text{由牛顿第二定律 } F=ma`.
   - Compile `p8.figure` test batch: `tikzpicture` (with `arrows.meta`, `angles`, `quotes`), `pgfplots` `axis`, `circuitikz`, `chemfig`, and `tikz-cd`.

### 4.3 Runtime `PATH`, `TEXMF` & Fontconfig Isolation

A user may already have MiKTeX, full TeX Live, or MacTeX installed with conflicting `TEXMF*` variables, broken `~/texmf`, or different font versions. Before spawning the Python sidecar (and inherited by all `xelatex`/`kpsewhich` subprocesses), the Tauri shell builds a **sanitized TeX environment**:

1. **Strip** inherited host variables: `TEXMF`, `TEXMFMAIN`, `TEXMFDIST`, `TEXMFROOT`, `TEXMFLOCAL`, `TEXMFHOME`, `TEXMFVAR`, `TEXMFCONFIG`, `TEXMFSYSVAR`, `TEXMFSYSCONFIG`, `TEXMFCNF`, `TEXINPUTS`, `BIBINPUTS`, `BSTINPUTS`, `OSFONTDIR`, `FONTCONFIG_FILE`, `FONTCONFIG_PATH`.
2. **Inject** strictly scoped bundled variables:

| Environment Variable | Value | Purpose |
|---|---|---|
| `FN_TEXBIN` | `<resources>/runtime/tinytex/bin/windows` (Win) or `.../bin/universal-darwin` (macOS) | Upstream `p1.paths.texbin()` honors `FN_TEXBIN` with #1 priority |
| `PATH` | `<FN_TEXBIN>` prepended to minimal OS system path | Ensures `xelatex` invokes bundled `xdvipdfmx` & helper scripts, never system MiKTeX/TeX Live |
| `TEXMFROOT` | `<resources>/runtime/tinytex` | Anchors kpathsea root inside bundle |
| `TEXMFDIST` | `<resources>/runtime/tinytex/texmf-dist` | Read-only bundled TeX packages & OTF fonts |
| `TEXMFSYSVAR` | `<resources>/runtime/tinytex/texmf-var` | Pre-built `xelatex.fmt` & `ls-R` |
| `TEXMFSYSCONFIG` | `<resources>/runtime/tinytex/texmf-config` | Bundled hardened `texmf.cnf` (`shell_escape = f`) |
| `TEXMFCNF` | `<resources>/runtime/tinytex/texmf-config:<resources>/runtime/tinytex/texmf-dist/web2c` *(semicolon `;` on Windows)* | Prevents kpathsea from reading `/etc/texmf` or host TeX Live `texmf.cnf` |
| `TEXMFVAR` | `<data_root>/cache/texmf-var` | Writable runtime cache |
| `TEXMFCONFIG` | `<data_root>/cache/texmf-config` | Writable isolated config |
| `TEXMFHOME` | `<data_root>/cache/texmf-home` | Isolated empty user tree (blocks host `~/texmf` interference) |
| `XDG_CACHE_HOME` | `<data_root>/cache/xdg` | Writable fontconfig cache (prevents read-only bundle write errors) |

> **Windows fontconfig note**: On Windows, `xelatex` uses fontconfig (`fc-cache`). Pre-generating a relocatable `fonts.conf` pointing directly to `<TEXMFDIST>/fonts/opentype/public/stix2-otf` and `<TEXMFDIST>/fonts/opentype/public/fandol` (and storing its cache in `<data_root>/cache/xdg/fontconfig`) avoids a 10–30 second first-run scan of `C:\Windows\Fonts`!

---

## 5. Bundled Portable Python & Sidecar Lifecycle Management

### 5.1 Portable Python Runtime Selection

**Selected Runtime**: **`astral-sh/python-build-standalone`** (`cpython-3.12.16`, `install_only_stripped` flavor).

Verified release artifacts from tag `20261201`:
- Windows x64: `cpython-3.12.16+20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz` (**21.3 MB**)
- macOS Apple Silicon: `cpython-3.12.16+20261201-aarch64-apple-darwin-install_only_stripped.tar.gz` (**24.1 MB**)
- macOS Intel: `cpython-3.12.16+20261201-x86_64-apple-darwin-install_only_stripped.tar.gz` (**23.8 MB**)

**Why `python-build-standalone` beats alternatives**:
- **vs Windows Official Embeddable ZIP**: Embeddable Python restricts `sys.path` via `._pth`, omits `pip`/`venv`/`ensurepip`, and frequently fails on native C-extension wheel installs (crucial for our optional on-demand PyTorch/CUDA extension pack). `python-build-standalone` provides a uniform, full-stdlib, relocatable Python 3.12 across Windows and both macOS architectures.
- **vs PyInstaller / Nuitka one-file binary**: Freezing breaks dynamic loading of the optional PyTorch/CUDA overlay, complicates `pymupdf`/`cv2`/`matplotlib` data files, triggers false-positive Windows Defender alerts on self-extracting EXEs, and adds 2–5s decompression latency on every launch.

### 5.2 Bundled Core Python Dependencies & Size Budget

Installed into `<resources>/runtime/python/` at build time from a pinned lockfile (`scripts/requirements-core.lock`):
- **Upstream Holograph Core (CPU-only, no PyTorch)**: `numpy`, `scipy`, `pillow`, `opencv-python-headless`, `matplotlib`, `pymupdf`, `fonttools`, `pypandoc_binary` (bundles `pandoc`, exposed explicitly via `FN_PANDOC`), `tqdm`
- **Sidecar Web Server**: `fastapi`, `uvicorn`, `pydantic` (pure-Python `uvicorn` + `h11` avoids extra native `uvloop`/`httptools` portability issues on Windows)
- **Bundle Pruning**:
  - Remove `tests/` directories inside `numpy`, `scipy`, `matplotlib`, `fontTools`, plus unused `matplotlib/mpl-data/sample_data` and `.dist-info/RECORD` bloat (keep `LICENSE*`/`METADATA` for license compliance!).
  - Pre-compile bytecode with `python -m compileall -q` (do **not** use `-OO` — FastAPI, Pydantic, and Matplotlib rely on docstrings!).
  - Estimated Python + wheels footprint: **~150–190 MB uncompressed**, **~65–85 MB compressed**.

**Python Environment Isolation** (set by Tauri before spawning):
- Unset: `PYTHONPATH`, `PYTHONHOME`, `PYTHONSTARTUP`, `VIRTUAL_ENV`, `CONDA_PREFIX`, `CONDA_DEFAULT_ENV`
- Set: `PYTHONNOUSERSITE=1`, `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`, `MPLCONFIGDIR=<data_root>/cache/matplotlib`, `FN_PANDOC=<bundled_pandoc_exe>`

### 5.3 Sidecar Lifecycle Management (Tauri Rust Host ↔ Python FastAPI)

```text
[Tauri Rust Host]                                [Python Sidecar Process]
  1. Generate 256-bit random token (getrandom)
  2. Read bootstrap.json -> data_root
  3. Build isolated env (Python + TinyTeX + token)
  4. Spawn python -m backend.server --host 127.0.0.1 --port 0
     - Windows: CREATE_NO_WINDOW + Win32 Job Object (KILL_ON_JOB_CLOSE)
     - macOS:   new process group + stdin watchdog pipe
                                                  5. Bind 127.0.0.1:0 (OS assigns free port)
                                                  6. Verify env, sync glyphsheet, init FastAPI
                                                  7. Emit single stdout JSON line:
                                                     {"event":"ready","port":54321,"pid":9876}
  8. Parse readiness line (timeout: 15s)
  9. Store { baseUrl, token } in Rust AppState
 10. Expose via Tauri IPC `get_sidecar_connection()`
 11. Poll GET /api/v1/health every 10s
  ...
[Graceful Exit / Crash Recovery]
  - On app exit: POST /api/v1/shutdown -> close stdin -> wait 3s -> kill process tree
  - On app crash: Win32 Job Object / macOS stdin-EOF watchdog immediately terminates Python + child xelatex
  - On sidecar crash: exponential backoff restart (1s, 2s, 5s; max 3 retries/60s) + emit `sidecar:restarted` event
```

Key engineering invariants:
1. **Ephemeral Port Without Race**: Sidecar binds `127.0.0.1:0` directly and reports the chosen port on stdout (eliminates TOCTOU race from pre-probing ports).
2. **Per-Session Auth Token**: Passed **only** via `HOLOGRAPH_SIDECAR_TOKEN` environment variable (never CLI flags, avoiding leakage via `tasklist`/`ps`). Every HTTP & SSE endpoint validates `Authorization: Bearer <token>` (or `X-Holograph-Token` for EventSource / custom fetch streams) and restricts CORS origins strictly to `tauri://localhost`, `http://tauri.localhost`, and dev `http://localhost:5173`.
3. **Zero Zombie Processes**:
   - **Windows**: Attach sidecar handle to an unnamed Win32 Job Object configured with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. Closing or crashing the Tauri process guarantees the Windows kernel immediately terminates Python **and** any active `xelatex.exe` / `pandoc.exe` grandchildren.
   - **Windows Window Suppression**: Always spawn with `CREATE_NO_WINDOW` (`0x08000000`) in Rust and in Python's `subprocess.run` wrapper (monkey-patched/configured for `xelatex`/`kpsewhich`/`pandoc` on Windows) so no console flashes interrupt the UI.
   - **macOS**: Keep stdin pipe open from Tauri to Python; a lightweight daemon thread in Python reads stdin (`sys.stdin.buffer.read(1)`). On EOF (parent died), Python sends `SIGTERM` to its own process group (`os.killpg(0, SIGTERM)`) and exits.

---

## 6. Storage, Preset Data Pack & Optional ML/CUDA Extension Pack

### 6.1 Preset Handwriting Data Pack (`holograph-data-v1.tar.gz`, 201.63 MB)

Verified upstream release asset: `https://github.com/Feynman724/holograph/releases/download/data-v1/holograph-data-v1.tar.gz` (**201.63 MB**) + `SHA256SUMS`. License: **CC BY-NC-SA 4.0** (contains MathWriting strokes).

#### Distribution Trade-Off: First-Run Verified Download vs Pre-Bundled Offline Installer

| Strategy | Installer Size | Update Experience | Legal Boundary (CC BY-NC-SA 4.0) | Recommendation |
|---|---|---|---|---|
| **A. First-Run Verified Download + Mirror & Offline `.tar.gz` Import** | **~180–230 MB** | App updates (~180 MB) never re-download the 202 MB data pack | **Clean separation**: explicit CC BY-NC-SA 4.0 notice & attribution shown before download; installer ships code/runtime only | **Primary Default Installer** |
| **B. Pre-Bundled Offline Drop-in / `-full` Bundle** | **~385–430 MB** | Every app update re-ships 202 MB | Combined installer must display CC BY-NC-SA 4.0 terms prominently at install time | **Secondary Optional Artifact** (air-gapped / China offline users) |

**Unified Implementation Supporting Both Seamlessly**:
- On startup, if `<data_root>/data/p3/preset_neat/gen.pkl` is absent:
  1. **Offline Auto-Preload Check**: Check if `holograph-data-v1.tar.gz` exists in `<resources>/preload/` or adjacent to the installer/executable. If present, verify SHA-256 and extract offline automatically!
  2. **First-Run Guided Download**: Otherwise show a clean first-run sheet displaying:
     - Destination folder (`<data_root>`, editable before download) & free disk space
     - Data license notice (**CC BY-NC-SA 4.0**, attribution: *"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"*)
     - Download source selector: **Official GitHub Releases** (default), **Custom Mirror URL** (crucial for mainland China users where GitHub Releases can be slow), or **"Import local `holograph-data-v1.tar.gz`"** button
     - Streaming progress bar (MB/s, ETA, pause/retry via HTTP `Range` resume), strict **SHA-256 verification** against pinned `SHA256SUMS`, path-traversal validation (`tarfile.extractall(..., filter="data")` + rejecting any member outside `data/`), and atomic extraction via temp dir rename.

### 6.2 Optional On-Demand ML / PyTorch / CUDA Extension Pack

Personal handwriting profiling (`holograph profile`) and on-the-fly missing Chinese character generation require **PyTorch + CUDA + SDT + CASIA-trained recognisers** (~3.5–4.5 GB disk total). This is **never** bundled in the base installer.

#### Platform Capability Detection

| Platform / Hardware | Runtime Detection | Studio Capability Mode |
|---|---|---|
| **Windows + NVIDIA GPU** (e.g., RTX 4060 Ti 8 GB, Driver `617.42`, CUDA `13.4`) | `nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader` | **Full Studio + Local GPU Training** (can install ML Extension Pack & build personal hand profiles locally, plus export `.holograph-hand` bundles) |
| **Windows (CPU-only / AMD / Intel GPU)** | No NVIDIA CUDA driver detected | **Render & Import Mode** (all 15 presets + import `.holograph-hand` profiles; ML training badge explains NVIDIA CUDA requirement) |
| **macOS (Apple Silicon / Intel)** | `platform == darwin` (`env.gpu_ok()` requires CUDA) | **Render & Import Mode** (all 15 presets + native import of `.holograph-hand` profiles built on a Windows/Linux NVIDIA PC; personal training UI clearly communicates Win-train → Mac-import workflow) |

#### Isolated Extension Pack Installer Architecture (`<data_root>/ml-ext/`)

Triggered only when the user clicks **"Install Personal Handwriting GPU Pack"** in Settings → Runtime Manager or "我的字迹":
1. **Preflight Check**: Verify NVIDIA GPU VRAM (`>= 6 GB` recommended, `>= 4 GB` minimum), CUDA driver compatibility, and `>= 6 GB` free space on `<data_root>` drive.
2. **Component 1 — PyTorch CUDA + `[gpu,photo]` Python Overlay (~2.5–3.0 GB)**:
   - Installs into isolated target `<data_root>/ml-ext/site-packages` (via bundled Python `pip install --target` or bundled single-file `uv` binary for 5–10× faster resolution/download, using PyTorch wheel index matched to detected CUDA UMD, e.g. `cu126`/`cu128`, with optional mirror URL):
     - `torch>=2.1`, `torchvision>=0.16` (CUDA wheel)
     - `easydict`, `einops`, `pyyaml`, `lmdb`, `pillow-heif`
   - Base bundled Python directory remains **100% unmodified**.
3. **Component 2 — Upstream Recognisers (`holograph-models-v1.tar.gz`, 114.28 MB)**:
   - Displays explicit **Non-Commercial Research Use Only** notice (`DATA_LICENSE.md`, CASIA-OLHWDB trained).
   - Downloads from `Feynman724/holograph` release `data-v1` (or local file import), verifies against `SHA256SUMS`, extracts `runs/b2/recog.pt`, `runs/b2/recog_eval.pt`, and `data/p3/casia_char_freq.json` into `<data_root>/`.
4. **Component 3 — SDT Code & Checkpoints (`FN_SDT` & `HOLOGRAPH_SDT_DATA`)**:
   - Upstream `DATA_LICENSE.md` explicitly prohibits redistributing SDT checkpoints in Holograph releases.
   - Studio provides a guided 3-step SDT setup panel inside the ML Extension Wizard:
     - Auto-fetches MIT-licensed SDT code archive (`https://github.com/dailenson/SDT`) into `<data_root>/ml-ext/sdt/`.
     - Guides user to download/import the official SDT weights (`checkpoint-iter199999.pth`, `checkpoint-iter91999.pth`) and content packs (`Chinese_content.pkl`, `English_content.pkl`) via drag-and-drop file picker or official link, validates filenames/integrity, and places them into `<data_root>/ml-ext/sdt/model_zoo/Chinese/`, `<data_root>/data/sdt_en/`, and `<data_root>/data/sdt/`.
5. **Clean Uninstall**: Deleting `<data_root>/ml-ext/` and `<data_root>/runs/b2/` cleanly removes the entire ML extension without affecting preset rendering or already-built personal hand profiles (which only need `data/p3/<name>/{kit.pkl,gen.pkl,calib.json,targets.json}` to render on CPU!).

---

## 7. Complete License & Legal Compliance Matrix

Audited directly against `vendor/holograph/LICENSE`, `DATA_LICENSE.md`, and `NOTICE.md`:

| Component | License | Bundled in Base Installer? | Compliance Requirement for Holograph Studio |
|---|---|---|---|
| **Holograph core code** (`holograph/`, `p1..p11/`) | **MIT** | Yes | Preserve `LICENSE` copyright notice (© 2026 Feynman Sun) |
| **Tauri 2** & Rust crates | **MIT / Apache-2.0** | Yes | Include license notices in `THIRD_PARTY_LICENSES.md` |
| **python-build-standalone** (CPython 3.12) | **PSF-2.0** (+ OpenSSL Apache-2.0, zlib, libffi) | Yes | Include PSF & bundled C-lib notices |
| **PyMuPDF (`fitz`)** | **AGPL-3.0** (or Artifex commercial) | **Yes** | **CRITICAL (`NOTICE.md`)**: Distributing Holograph Studio bundled with PyMuPDF triggers **AGPL-3.0** for the combined desktop distribution. Holograph Studio must ship full corresponding source code under AGPL-3.0 compatible terms (open-source GitHub repo + in-app source link), OR replace PyMuPDF / acquire a commercial license if ever distributed closed-source. |
| **pypandoc_binary (`pandoc`)** | MIT wrapper + **GPL-2.0-or-later** (`pandoc`) | Yes | Compatible with AGPL-3.0 (via GPLv3 upgrade); include GPL-2.0+/GPL-3.0 text & source offer |
| **NumPy, SciPy, Pillow, OpenCV, Matplotlib, fontTools, tqdm, FastAPI, Uvicorn** | BSD-3 / MIT / Apache-2.0 / MPL-2.0 | Yes | Include attribution notices |
| **TinyTeX / TeX Live packages** | **LPPL-1.3c**, GPL, MIT | Yes | Include LPPL/GPL notices & TeX Live manifest |
| **STIX Two Fonts** (`stix2-otf`) | **SIL OFL 1.1** | Yes (in TinyTeX) | Preserve OFL copyright & license text; do not sell font standalone |
| **Fandol Fonts** (`fandol`) | **GPL-3.0 with Font Exception** | Yes (in TinyTeX) | Preserve GPL-3.0 + font exception notice |
| **Preset Data (`holograph-data-v1.tar.gz`)** | **CC BY-NC-SA 4.0** (MathWriting by Google) | Downloaded on first run (or optional `-full`) | Display **Non-Commercial, Attribution, ShareAlike** notice before download & in About screen: *"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"*. |
| **Recognisers (`holograph-models-v1.tar.gz`)** | **Non-commercial research use only** (CASIA-OLHWDB) | Optional on-demand ML pack | Explicit non-commercial research notice before download; never bundle in base installer |
| **SDT Code & Weights** (`dailenson/SDT`) | Code: **MIT**; Checkpoints: upstream external | Optional user-fetched ML pack | Never redistribute SDT checkpoints or CASIA data inside Holograph Studio repos or releases |

**In-App Compliance Features Required**:
1. Ship `THIRD_PARTY_LICENSES.md` inside app resources and expose a readable **Open Source & Data Licenses** panel in Settings.
2. Show the **CC BY-NC-SA 4.0** attribution notice in the First-Run Data Download Wizard and About dialog.
3. Show the **Non-Commercial Research** notice when installing the optional ML/CUDA Extension Pack.

---

## 8. Cross-Platform Build Pipeline & GitHub Actions Matrix

### 8.1 Target Artifact Matrix

| Target | CI Runner | Installer Format | Architecture Strategy & Rationale | Est. Base Size |
|---|---|---|---|---|
| **Windows x64** | `windows-latest` | **NSIS `.exe`** (`Holograph-Studio_<ver>_x64-setup.exe`) + optional portable `.zip` | Supports per-user install (no UAC admin required!) AND custom install directory, with native Simplified Chinese + English NSIS installer UI | **~185–230 MB** |
| **macOS Apple Silicon** | `macos-14` (`arm64`) | **`.dmg`** (`Holograph-Studio_<ver>_aarch64.dmg`) | Separate per-arch DMGs strongly preferred over Universal fat DMG: fat-bundling dual-arch Python + NumPy/SciPy/OpenCV/PyMuPDF wheels would add **+160 MB wasted weight** to every download; TinyTeX is already `universal-darwin`. | **~185–235 MB** |
| **macOS Intel** | `macos-15-intel` *(or `macos-13`)* (`x86_64`) | **`.dmg`** (`Holograph-Studio_<ver>_x64.dmg`) | Native x86_64 Python wheels + x86_64 Tauri binary | **~185–235 MB** |

### 8.2 Planned Repository Layout (Owned by `platform-engineer`)

```text
e:\Holograph\
├── src-tauri/                  # Tauri 2 Rust host (sidecar manager, Win32 Job Object, IPC, NSIS/DMG config)
│   ├── Cargo.toml
│   ├── tauri.conf.json
│   ├── entitlements.plist      # macOS Hardened Runtime entitlements for bundled Python
│   ├── capabilities/
│   └── src/
│       ├── main.rs
│       ├── lib.rs
│       ├── config.rs           # bootstrap.json + custom data root management
│       ├── sidecar.rs          # isolated env, port/token handshake, health monitor, crash recovery
│       └── process_guard.rs    # Win32 Job Object / macOS process-group cleanup
├── scripts/
│   ├── tinytex-packages.txt    # Pinned TeX package manifest
│   ├── requirements-core.txt   # Pinned core CPU Python + FastAPI dependencies
│   ├── build-tinytex.ps1       # Windows TinyTeX staging + smoke test
│   ├── build-tinytex.sh        # macOS TinyTeX staging + smoke test
│   ├── build-python.ps1        # Windows python-build-standalone staging + wheel pruning
│   ├── build-python.sh         # macOS python-build-standalone staging + wheel pruning
│   ├── stage-resources.ps1     # Assemble src-tauri/resources/ for local Windows build
│   ├── stage-resources.sh      # Assemble src-tauri/resources/ for macOS build
│   └── smoke-test-bundle.ps1   # Verify isolated xelatex + kpsewhich + sidecar health
└── .github/
    └── workflows/
        ├── ci.yml              # PR checks: frontend build, backend pytest, cargo check
        └── release.yml         # Tag v* -> 3-target matrix (Win NSIS + macOS arm64/x64 DMG) -> Draft Release
```

### 8.3 macOS Hardened Runtime & Code Signing Requirements

Bundling `python-build-standalone` + native `.so`/`.dylib` wheels (`numpy`, `scipy`, `cv2`, `pymupdf`) inside a notarized macOS `.app` requires:
1. **`src-tauri/entitlements.plist`**:
   - `com.apple.security.cs.allow-unsigned-executable-memory` (for Python ctypes/libffi & PyMuPDF/OpenCV JIT paths)
   - `com.apple.security.cs.disable-library-validation` (required so bundled Python can `dlopen` native extension wheels and optional `<data_root>/ml-ext/` libraries)
2. **Deep Signing Order before DMG creation**: Sign all nested `.dylib`, `.so`, `python3`, `pandoc`, `xelatex`, `kpsewhich`, and `xdvipdfmx` binaries inside `Contents/Resources/runtime/` first, then sign the outer `.app` bundle with `APPLE_SIGNING_IDENTITY`, then notarize via `xcrun notarytool submit --wait` and `xcrun stapler staple`.
3. **Unsigned Community / Local Dev Builds**: If Apple Developer secrets are absent in CI, build cleanly with ad-hoc signing (`-`) and document `xattr -cr "/Applications/Holograph Studio.app"` in release notes.

### 8.4 GitHub Actions Caching Strategy

To keep CI release builds fast (~6–10 minutes per runner):
- Cache `build/tinytex-cache/` keyed by `hashFiles('scripts/tinytex-packages.txt', 'scripts/build-tinytex.*')` + OS.
- Cache `build/python-cache/` keyed by `hashFiles('scripts/requirements-core.txt', 'scripts/build-python.*')` + OS + Arch.
- Cache Cargo/Rust targets via `Swatinem/rust-cache@v2` (`workspaces: src-tauri`) and npm via `actions/setup-node` cache (`frontend/package-lock.json`).

---

## 9. Phase 2 Readiness & Decision Needed from Coordinator

1. **Confirm Desktop Shell**: Approve **Tauri 2** (strongly recommended) as the desktop shell in `e:\Holograph\src-tauri\`.
2. **Approve Minimal Toolchain Install on Local Machine**: Approve installing **`Rustlang.Rustup` (~250 MB via `winget` or `rustup-init.exe`)** — the sole missing prerequisite, since VS 2022 MSVC `14.44.35207`, Windows SDK `10.0.26100.0`, and WebView2 `158.0.4370.45` are already installed on `E:\`.
3. **Confirm Data Pack Default**: Confirm **Strategy A** (base installer ~185–230 MB + First-Run Verified Download with mirror & offline `.tar.gz` import + optional `-full` offline bundle) to keep clean CC BY-NC-SA 4.0 separation and fast app updates.
