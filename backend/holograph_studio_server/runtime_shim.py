"""Runtime isolation, TinyTeX/Pandoc/GPU discovery, and Windows upstream bug shims.

IMPORTANT: Never modifies any files under vendor/holograph/. All upstream fixes are
applied cleanly in-memory at runtime after putting vendor/holograph on sys.path[0]
and switching cwd to the user's writable HOLOGRAPH_DATA_ROOT.
"""

from __future__ import annotations

import glob
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .config import StudioConfig, clean_win_path, detect_repo_root

_PATCHED = False
_ACTIVE_CONFIG: StudioConfig | None = None
_ACTIVE_TEXMATH_CACHE: str = "data/p6/texmath_cache.pkl"
_ACTIVE_GLYPHSHEET_P11: Path | None = None
_ACTIVE_HEADER_LAYOUT: dict[str, Any] = {"align": "right", "pos": None}

_PROBE_LOCK = threading.Lock()
_TEX_CACHE: tuple[str | None, float, dict[str, Any]] | None = None
_PANDOC_CACHE: tuple[str | None, float, dict[str, Any]] | None = None
_GPU_CACHE: tuple[str, float, dict[str, Any]] | None = None
_PROBE_TTL_SEC = 20.0


def invalidate_probe_caches() -> None:
    """Clear cached TeX, Pandoc, and GPU/PyTorch probe results immediately after runtime/asset changes."""
    global _TEX_CACHE, _PANDOC_CACHE, _GPU_CACHE
    with _PROBE_LOCK:
        _TEX_CACHE = None
        _PANDOC_CACHE = None
        _GPU_CACHE = None


def set_active_header_layout(align: str = "right", pos: dict[str, float] | None = None) -> None:
    """Configure Page-1 header alignment & normalized center (x, y) for the next Doc.header() call."""
    norm = str(align or "right").strip().lower()
    _ACTIVE_HEADER_LAYOUT["align"] = norm if norm in ("left", "center", "right", "custom") else "right"
    if isinstance(pos, dict) and "x" in pos and "y" in pos:
        _ACTIVE_HEADER_LAYOUT["pos"] = {"x": float(pos["x"]), "y": float(pos["y"])}
    else:
        _ACTIVE_HEADER_LAYOUT["pos"] = None

REQUIRED_TEX_FONTS = (
    "STIXTwoMath-Regular.otf",
    "STIXTwoText-Regular.otf",
    "FandolSong-Regular.otf",
    "FandolHei-Regular.otf",
)

CORE_TEX_PACKAGES = (
    "amsmath",
    "mathtools",
    "xcolor",
    "mhchem",
    "siunitx",
    "physics",
    "unicode-math",
    "xeCJK",
    "standalone",
    "tikz",
    "pgfplots",
    "circuitikz",
    "chemfig",
    "tikz-cd",
)


def no_window_kwargs() -> dict[str, Any]:
    """Suppress console window flashes when spawning child CLI tools on Windows."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _tex_exe(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def is_valid_texbin(directory: str | Path | None) -> bool:
    """Verify BOTH xelatex and kpsewhich exist in directory."""
    cleaned = clean_win_path(directory)
    if not cleaned:
        return False
    p = Path(cleaned)
    return (p / _tex_exe("xelatex")).is_file() and (p / _tex_exe("kpsewhich")).is_file()


def discover_texbin(config: StudioConfig) -> str | None:
    """Locate TinyTeX / TeX Live bin directory containing both xelatex and kpsewhich."""
    repo_root = detect_repo_root()
    plat_subdirs = (
        ("windows", "win32", "x86_64-windows")
        if os.name == "nt"
        else ("universal-darwin", "x86_64-darwin", "arm64-darwin")
        if sys.platform == "darwin"
        else ("x86_64-linux", "aarch64-linux")
    )

    candidates: list[str | Path | None] = [
        clean_win_path(config.tex_bin_dir),
        clean_win_path(os.environ.get("FN_TEXBIN")),
    ]

    # Bundled TinyTeX in repo, resources, or user data_root
    for base in (
        repo_root / "runtime" / "tinytex" / "bin",
        config.data_root / "runtime" / "tinytex" / "bin",
        config.vendor_dir.parent.parent / "runtime" / "tinytex" / "bin",
        Path(clean_win_path(sys.executable) or sys.executable).resolve().parent.parent / "tinytex" / "bin",
    ):
        for sub in plat_subdirs:
            candidates.append(base / sub)
        if base.is_dir():
            for child in sorted(base.iterdir()):
                if child.is_dir():
                    candidates.append(child)

    # System PATH
    which_xe = shutil.which("xelatex")
    if which_xe:
        candidates.append(Path(which_xe).parent)

    # Standard OS TeX Live / TinyTeX / MacTeX installs
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            for sub in plat_subdirs:
                candidates.append(Path(appdata) / "TinyTeX" / "bin" / sub)
        for pat in (r"C:\texlive\*\bin\windows", r"C:\texlive\*\bin\win32"):
            candidates.extend(sorted(glob.glob(pat), reverse=True))
    else:
        candidates.append("/Library/TeX/texbin")
        candidates.append(Path.home() / "Library" / "TinyTeX" / "bin" / "universal-darwin")
        candidates.append(Path.home() / ".TinyTeX" / "bin" / "x86_64-linux")
        for pat in (
            "/usr/local/texlive/*/bin/*",
            "/opt/texlive/*/bin/*",
            str(Path.home() / "texlive" / "*" / "bin" / "*"),
        ):
            candidates.extend(sorted(glob.glob(pat), reverse=True))

    for cand in candidates:
        cleaned = clean_win_path(cand)
        if cleaned and is_valid_texbin(cleaned):
            resolved = str(Path(cleaned).resolve())
            return clean_win_path(resolved) or resolved
    return None


def configure_isolated_tex_env(texbin_dir: str, config: StudioConfig) -> None:
    """Set FN_TEXBIN and isolate bundled TinyTeX TEXMF trees if TinyTeX root is detected."""
    texbin_dir = clean_win_path(texbin_dir) or texbin_dir
    os.environ["FN_TEXBIN"] = texbin_dir
    tb = Path(texbin_dir)
    # Check if <root>/bin/<arch> has a sibling texmf-dist (bundled TinyTeX layout)
    tinytex_root = tb.parent.parent
    if (tinytex_root / "texmf-dist").is_dir():
        sep = ";" if os.name == "nt" else ":"
        os.environ["TEXMFROOT"] = str(tinytex_root)
        os.environ["TEXMFDIST"] = str(tinytex_root / "texmf-dist")
        if (tinytex_root / "texmf-var").is_dir():
            os.environ["TEXMFSYSVAR"] = str(tinytex_root / "texmf-var")
        if (tinytex_root / "texmf-config").is_dir():
            os.environ["TEXMFSYSCONFIG"] = str(tinytex_root / "texmf-config")
            os.environ["TEXMFCNF"] = sep.join(
                [str(tinytex_root / "texmf-config"), str(tinytex_root / "texmf-dist" / "web2c")]
            )
        tex_cache = config.cache_dir / "texmf-var"
        tex_cfg = config.cache_dir / "texmf-config"
        tex_home = config.cache_dir / "texmf-home"
        xdg_cache = config.cache_dir / "xdg"
        for d in (tex_cache, tex_cfg, tex_home, xdg_cache):
            d.mkdir(parents=True, exist_ok=True)
        os.environ["TEXMFVAR"] = str(tex_cache)
        os.environ["TEXMFCONFIG"] = str(tex_cfg)
        os.environ["TEXMFHOME"] = str(tex_home)
        os.environ["XDG_CACHE_HOME"] = str(xdg_cache)
        cur_path = os.environ.get("PATH", "")
        if texbin_dir not in cur_path.split(os.pathsep):
            os.environ["PATH"] = texbin_dir + os.pathsep + cur_path


def _resolve_existing_exe(cand: str | None) -> str | None:
    cleaned = clean_win_path(cand)
    if not cleaned:
        return None
    if os.path.isfile(cleaned):
        return clean_win_path(str(Path(cleaned).resolve()))
    if os.name == "nt" and not cleaned.lower().endswith(".exe") and os.path.isfile(cleaned + ".exe"):
        return clean_win_path(str(Path(cleaned + ".exe").resolve()))
    return None


def discover_pandoc(config: StudioConfig) -> str | None:
    for cand in (config.pandoc_bin, os.environ.get("FN_PANDOC"), shutil.which("pandoc")):
        resolved = _resolve_existing_exe(cand)
        if resolved:
            return resolved
    try:
        import pypandoc

        resolved = _resolve_existing_exe(pypandoc.get_pandoc_path())
        if resolved:
            return resolved
    except Exception:
        pass
    return None


def probe_tex(texbin_dir: str | None, *, force_refresh: bool = False) -> dict[str, Any]:
    """Inspect XeLaTeX version, kpsewhich availability, core OTF fonts, and key packages (TTL cached)."""
    global _TEX_CACHE
    norm_dir = clean_win_path(texbin_dir)
    if not force_refresh:
        with _PROBE_LOCK:
            if _TEX_CACHE is not None and _TEX_CACHE[0] == norm_dir and (time.monotonic() - _TEX_CACHE[1]) < _PROBE_TTL_SEC:
                return dict(_TEX_CACHE[2])

    if not is_valid_texbin(norm_dir):
        res = {
            "available": False,
            "binDir": norm_dir or "",
            "xelatex": "",
            "kpsewhich": "",
            "version": "",
            "fontsVerified": [],
            "missingFonts": list(REQUIRED_TEX_FONTS),
            "packagesVerified": [],
        }
        with _PROBE_LOCK:
            _TEX_CACHE = (norm_dir, time.monotonic(), res)
        return dict(res)

    assert norm_dir is not None
    xe = str(Path(norm_dir) / _tex_exe("xelatex"))
    kp = str(Path(norm_dir) / _tex_exe("kpsewhich"))

    version = ""
    try:
        r = subprocess.run([xe, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10, **no_window_kwargs())
        if r.returncode == 0 and r.stdout:
            version = r.stdout.splitlines()[0].strip()
    except Exception:
        pass

    # Query fonts + packages in ONE single kpsewhich subprocess call (cuts cold /health latency in half!)
    pkg_files = [f"{p}.sty" if p != "standalone" else "standalone.cls" for p in CORE_TEX_PACKAGES]
    fonts_ok: list[str] = []
    missing_fonts: list[str] = []
    pkgs_ok: list[str] = []
    try:
        r = subprocess.run(
            [kp, *REQUIRED_TEX_FONTS, *pkg_files],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            **no_window_kwargs(),
        )
        found_names = {Path(ln.strip()).name.lower() for ln in r.stdout.splitlines() if ln.strip()}
        for f in REQUIRED_TEX_FONTS:
            if f.lower() in found_names:
                fonts_ok.append(f)
            else:
                missing_fonts.append(f)
        for pkg, fname in zip(CORE_TEX_PACKAGES, pkg_files):
            if fname.lower() in found_names:
                pkgs_ok.append(pkg)
    except Exception:
        missing_fonts = list(REQUIRED_TEX_FONTS)

    res = {
        "available": True,
        "binDir": norm_dir,
        "xelatex": xe,
        "kpsewhich": kp,
        "version": version or "XeLaTeX",
        "fontsVerified": fonts_ok,
        "missingFonts": missing_fonts,
        "packagesVerified": pkgs_ok,
    }
    with _PROBE_LOCK:
        _TEX_CACHE = (norm_dir, time.monotonic(), res)
    return dict(res)


def probe_pandoc(pandoc_path: str | None, *, force_refresh: bool = False) -> dict[str, Any]:
    global _PANDOC_CACHE
    resolved = _resolve_existing_exe(pandoc_path)
    if not force_refresh:
        with _PROBE_LOCK:
            if _PANDOC_CACHE is not None and _PANDOC_CACHE[0] == resolved and (time.monotonic() - _PANDOC_CACHE[1]) < _PROBE_TTL_SEC:
                return dict(_PANDOC_CACHE[2])
    if not resolved:
        res = {"available": False, "path": "", "version": ""}
    else:
        ver = ""
        try:
            r = subprocess.run([resolved, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=8, **no_window_kwargs())
            if r.returncode == 0 and r.stdout:
                ver = r.stdout.splitlines()[0].strip()
        except Exception:
            pass
        res = {"available": True, "path": resolved, "version": ver or "pandoc"}
    with _PROBE_LOCK:
        _PANDOC_CACHE = (resolved, time.monotonic(), res)
    return dict(res)


def _probe_torch_isolated(ml_site_packages: Path | None) -> dict[str, Any]:
    """Probe torch & ML helper packages cleanly in an isolated child process.

    Avoids loading ~400 MB of CUDA DLLs into the FastAPI sidecar process AND avoids stale
    sys.modules['torch'] caching right after replacing CPU torch with CUDA torch.
    """
    has_torch_dir = (ml_site_packages is not None and (ml_site_packages / "torch").is_dir()) or (
        importlib.util.find_spec("torch") is not None
    )
    ml_sp_str = str(ml_site_packages) if (ml_site_packages and ml_site_packages.is_dir()) else ""
    if not has_torch_dir and not ml_sp_str:
        return {
            "torchInstalled": False,
            "torchVersion": "",
            "cudaAvailable": False,
            "cudaVersion": "",
            "deviceName": "",
            "vramMb": 0,
            "installedPackages": {},
            "missingPackages": ["torch-cuda", "torchvision", "easydict", "einops", "pyyaml", "lmdb", "pillow-heif", "six"],
        }

    probe_code = (
        "import importlib.util, json, sys\n"
        "sp = sys.argv[1]\n"
        "if sp and sp not in sys.path: sys.path.append(sp)\n"
        "out = {'torchInstalled': False, 'torchVersion': '', 'cudaAvailable': False, 'cudaVersion': '', "
        "'deviceName': '', 'vramMb': 0, 'installedPackages': {}}\n"
        "for mod, pkg in [('torchvision','torchvision'),('easydict','easydict'),('einops','einops'),"
        "('yaml','pyyaml'),('lmdb','lmdb'),('pillow_heif','pillow-heif'),('six','six')]:\n"
        "    out['installedPackages'][pkg] = importlib.util.find_spec(mod) is not None\n"
        "try:\n"
        "    import torch\n"
        "    out['torchInstalled'] = True\n"
        "    out['torchVersion'] = getattr(torch, '__version__', '')\n"
        "    out['cudaVersion'] = getattr(torch.version, 'cuda', None) or ''\n"
        "    out['cudaAvailable'] = bool(torch.cuda.is_available())\n"
        "    if out['cudaAvailable']:\n"
        "        out['deviceName'] = torch.cuda.get_device_name(0)\n"
        "        out['vramMb'] = int(torch.cuda.get_device_properties(0).total_memory // (1024 * 1024))\n"
        "except Exception as e:\n"
        "    out['torchError'] = str(e)\n"
        "print(json.dumps(out))\n"
    )
    try:
        r = subprocess.run(
            [sys.executable, "-c", probe_code, ml_sp_str],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            **no_window_kwargs(),
        )
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout.strip().splitlines()[-1])
            missing: list[str] = []
            if not data.get("torchInstalled") or not data.get("cudaAvailable"):
                missing.append("torch-cuda")
            for pkg in ("torchvision", "easydict", "einops", "pyyaml", "lmdb", "pillow-heif", "six"):
                if not (data.get("installedPackages") or {}).get(pkg, False):
                    missing.append(pkg)
            data["missingPackages"] = missing
            return data
    except Exception:
        pass
    return {
        "torchInstalled": False,
        "torchVersion": "",
        "cudaAvailable": False,
        "cudaVersion": "",
        "deviceName": "",
        "vramMb": 0,
        "installedPackages": {},
        "missingPackages": ["torch-cuda", "torchvision", "easydict", "einops", "pyyaml", "lmdb", "pillow-heif"],
    }


def probe_gpu(config: StudioConfig | None = None, *, force_refresh: bool = False) -> dict[str, Any]:
    """Detect NVIDIA GPU via nvidia-smi and PyTorch CUDA readiness cleanly (TTL cached)."""
    global _GPU_CACHE
    cfg = config or _ACTIVE_CONFIG
    ml_sp = cfg.ml_site_packages if cfg is not None else None
    cache_key = str(ml_sp or "")
    if not force_refresh:
        with _PROBE_LOCK:
            if _GPU_CACHE is not None and _GPU_CACHE[0] == cache_key and (time.monotonic() - _GPU_CACHE[1]) < _PROBE_TTL_SEC:
                return dict(_GPU_CACHE[2])

    nvidia_detected = False
    device_name = ""
    vram_mb = 0
    driver_version = ""
    driver_cuda_version = ""

    nvsmi = shutil.which("nvidia-smi")
    if nvsmi:
        try:
            r = subprocess.run(
                [nvsmi, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=6,
                **no_window_kwargs(),
            )
            if r.returncode == 0 and r.stdout.strip():
                parts = [p.strip() for p in r.stdout.strip().splitlines()[0].split(",")]
                if len(parts) >= 3:
                    nvidia_detected = True
                    device_name = parts[0]
                    vram_mb = int(float(parts[1]))
                    driver_version = parts[2]
        except Exception:
            pass
        if nvidia_detected:
            try:
                r2 = subprocess.run(
                    [nvsmi],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    **no_window_kwargs(),
                )
                if r2.returncode == 0:
                    m_cu = re.search(r"CUDA(?:\s+UMD)?\s+Version:\s*([0-9]+\.[0-9]+)", r2.stdout)
                    if m_cu:
                        driver_cuda_version = m_cu.group(1)
            except Exception:
                pass

    tp = _probe_torch_isolated(ml_sp)
    torch_installed = bool(tp.get("torchInstalled"))
    torch_version = str(tp.get("torchVersion") or "")
    cuda_available = bool(tp.get("cudaAvailable"))
    cuda_version = str(tp.get("cudaVersion") or "")
    if cuda_available and not device_name:
        device_name = str(tp.get("deviceName") or "")
        vram_mb = int(tp.get("vramMb") or 0)
        nvidia_detected = True

    res = {
        "available": cuda_available or nvidia_detected,
        "cudaAvailable": cuda_available,
        "torchInstalled": torch_installed,
        "torchVersion": torch_version,
        "cudaVersion": cuda_version or driver_cuda_version or None,
        "driverCudaVersion": driver_cuda_version or None,
        "nvidiaSmiDetected": nvidia_detected,
        "deviceName": device_name or ("CPU / Apple Silicon (Render-Only)" if sys.platform == "darwin" else "No NVIDIA GPU Detected"),
        "name": device_name or ("Apple Silicon / CPU" if sys.platform == "darwin" else "No NVIDIA GPU"),
        "vramMb": vram_mb,
        "vramGb": round(vram_mb / 1024.0, 1) if vram_mb else 0.0,
        "driverVersion": driver_version or None,
        "missingPackages": list(tp.get("missingPackages") or []),
        "installedPackages": dict(tp.get("installedPackages") or {}),
    }
    with _PROBE_LOCK:
        _GPU_CACHE = (cache_key, time.monotonic(), res)
    return dict(res)


def apply_upstream_shims(config: StudioConfig) -> None:
    """Apply clean in-memory patches for upstream Windows bugs and read-only bundle paths.

    Zero files in vendor/holograph/ are ever modified.
    """
    global _PATCHED, _ACTIVE_CONFIG, _ACTIVE_TEXMATH_CACHE, _ACTIVE_GLYPHSHEET_P11
    _ACTIVE_CONFIG = config
    _ACTIVE_TEXMATH_CACHE = str(config.cache_dir / "texmath_cache.pkl")
    _ACTIVE_GLYPHSHEET_P11 = config.vendor_dir / "glyphsheet" / "p11"

    vdir = str(config.vendor_dir)
    if vdir not in sys.path:
        sys.path.insert(0, vdir)

    # Allow isolated optional ML/CUDA overlay site-packages (<dataRoot>/ml-ext/site-packages)
    ml_sp = str(config.ml_site_packages)
    if config.ml_site_packages.is_dir() and ml_sp not in sys.path:
        sys.path.append(ml_sp)

    os.chdir(config.data_root)
    os.environ["MPLCONFIGDIR"] = str(config.cache_dir / "matplotlib")
    os.environ["FN_SDT"] = str(config.sdt_dir)
    os.environ["HOLOGRAPH_SDT_DATA"] = str(config.sdt_data_dir)
    if config.textures_dir:
        os.environ["FN_TEXTURES"] = config.textures_dir

    texbin = discover_texbin(config)
    if texbin:
        configure_isolated_tex_env(texbin, config)

    pandoc = discover_pandoc(config)
    if pandoc:
        os.environ["FN_PANDOC"] = pandoc

    # --- Patch 1: holograph.env (Windows trailing-backslash glob bug + writable ROOT) ---
    import holograph.env as h_env

    h_env.ROOT = str(config.data_root)

    def _patched_setup():
        h_env.ROOT = str(config.data_root)
        os.chdir(config.data_root)
        if vdir not in sys.path:
            sys.path.insert(0, vdir)
        return h_env.ROOT

    def _patched_profiles():
        out = []
        for d in sorted(glob.glob(os.path.join("data", "p3", "*"))):
            if not os.path.isdir(d):
                continue
            n = os.path.basename(d.rstrip("/\\"))
            if not n or n.startswith("preset_") or n in h_env._NOT_PROFILES or not h_env.profile_ready(d):
                continue
            src = (
                "收集单"
                if os.path.exists(os.path.join(d, "sheet_profile.json"))
                else "导入档案"
                if os.path.exists(os.path.join(d, "import_meta.json"))
                else "作业 PDF"
                if os.path.exists(os.path.join(d, "source.txt"))
                else ""
            )
            out.append((n, os.path.exists(os.path.join(d, "calib.json")), src))
        return out

    h_env.setup = _patched_setup
    h_env.profiles = _patched_profiles

    # --- Patch 2: p3.auto.Paths.__init__ (safe writable dataRoot + graceful read-only guard) ---
    import p3.auto as p3_auto

    def _patched_paths_init(self, name):
        self.d = os.path.join("data", "p3", name)
        os.makedirs(self.d, exist_ok=True)
        self.runs = os.path.join("runs", "p5", name)
        try:
            os.makedirs(self.runs, exist_ok=True)
        except OSError:
            pass

    p3_auto.Paths.__init__ = _patched_paths_init

    # --- Patch 3: p3.write.Profile.borrow (Windows backslash normalization) ---
    import pickle
    import p3.write as p3_write

    def _patched_borrow(self, chars):
        got = {}
        order = sorted(
            glob.glob(os.path.join("data", "p3", "preset_*", "gen.pkl")),
            key=lambda f: ("neat" not in f, f),
        )
        for f in order:
            parent_name = os.path.basename(os.path.dirname(os.path.normpath(f)))
            if parent_name == self.name or not chars:
                continue
            try:
                with open(f, "rb") as fp:
                    lib = pickle.load(fp)["cjk"]
            except Exception:
                continue
            for c in [c for c in chars if lib.get(c)]:
                got[c] = lib[c]
            chars = [c for c in chars if c not in got]
        self.gen["cjk"].update(got)
        return set(got)

    p3_write.Profile.borrow = _patched_borrow

    # --- Patch 4: p9.papers.font_path (prefer bundled FandolHei via kpsewhich + Windows CJK fallback) ---
    import p9.papers as p9_papers

    def _patched_font_path():
        if p9_papers._FONT is None:
            fandol = p9_papers._fandol()
            if fandol and os.path.exists(fandol):
                p9_papers._FONT = fandol
            else:
                cands = [
                    "/System/Library/Fonts/STHeiti Light.ttc",
                    "/System/Library/Fonts/PingFang.ttc",
                    "/System/Library/Fonts/Hiragino Sans GB.ttc",
                    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                    r"C:\Windows\Fonts\msyh.ttc",
                    r"C:\Windows\Fonts\simhei.ttf",
                    r"C:\Windows\Fonts\simsun.ttc",
                ]
                p9_papers._FONT = next((c for c in cands if os.path.exists(c)), "")
        return p9_papers._FONT

    p9_papers._FONT = None
    p9_papers.font_path = _patched_font_path

    # --- Patch 5: p6.texmath & p8.figure cache paths -> custom cacheDir ---
    import p6.texmath as p6_texmath
    import p8.figure as p8_figure

    fig_cache = str(config.cache_dir / "fig_cache.pkl")
    p8_figure.CACHE = fig_cache

    if not getattr(p6_texmath.TexMath, "_studio_patched", False):
        _orig_texmath_init = p6_texmath.TexMath.__init__

        def _patched_texmath_init(self, preamble_extra="", cache_path="data/p6/texmath_cache.pkl"):
            if cache_path == "data/p6/texmath_cache.pkl":
                cache_path = _ACTIVE_TEXMATH_CACHE
            _orig_texmath_init(self, preamble_extra=preamble_extra, cache_path=cache_path)

        p6_texmath.TexMath.__init__ = _patched_texmath_init
        p6_texmath.TexMath._studio_patched = True
    p6_texmath._DEFAULT = None

    # --- Patch 6: p11.read blank PDF lookup from read-only vendor/holograph/glyphsheet/p11 ---
    import p11.read as p11_read

    if not getattr(p11_read, "_studio_patched", False):
        _orig_read_pdf = p11_read.read_pdf

        def _patched_read_pdf(pdf, sheet=None):
            orig_join = p11_read.os.path.join

            def _join_proxy(*parts):
                if len(parts) >= 2 and parts[0] == "glyphsheet/p11" and _ACTIVE_GLYPHSHEET_P11 is not None:
                    return str(_ACTIVE_GLYPHSHEET_P11 / parts[1])
                return orig_join(*parts)

            p11_read.os.path.join = _join_proxy
            try:
                return _orig_read_pdf(pdf, sheet=sheet)
            finally:
                p11_read.os.path.join = orig_join

        p11_read.read_pdf = _patched_read_pdf
        p11_read._studio_patched = True

    # --- Patch 7: Windows CREATE_NO_WINDOW + stdin=DEVNULL on subprocess calls inside p6/p8/p9 ---
    if not _PATCHED:
        _orig_sub_run = subprocess.run

        def _quiet_run(*args, **kwargs):
            if os.name == "nt":
                kwargs.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
            if "input" not in kwargs and "stdin" not in kwargs:
                kwargs["stdin"] = subprocess.DEVNULL
            return _orig_sub_run(*args, **kwargs)

        p6_texmath.subprocess.run = _quiet_run
        p8_figure.subprocess.run = _quiet_run
        import p6.doc as p6_doc

        p6_doc.subprocess.run = _quiet_run

        def _safe_fandol():
            from p1.paths import texbin as _tb

            d = _tb()
            if not d:
                return ""
            try:
                r = _quiet_run([os.path.join(d, "kpsewhich"), "FandolHei-Regular.otf"], capture_output=True, text=True, timeout=20)
                return r.stdout.strip()
            except Exception:
                return ""

        p9_papers._fandol = _safe_fandol

    # --- Patch 8: p8.figure.compile_fig Windows WinError 32 fix (close pymupdf doc before TemporaryDirectory cleanup) ---
    if not getattr(p8_figure, "_studio_compile_patched", False):
        import tempfile
        import numpy as np

        def _safe_compile_fig(tex):
            import pymupdf
            from p6.texmath import BP2PT, _merge_hpieces, _merge_pieces, page_glyphs, texbin

            src = p8_figure._preamble() + "\\begin{document}\n" + p8_figure.source(tex) + "\n\\end{document}\n"
            with tempfile.TemporaryDirectory(prefix="fn_fig", ignore_cleanup_errors=True) as d:
                tex_file = os.path.join(d, "f.tex")
                with open(tex_file, "w", encoding="utf-8") as fp:
                    fp.write(src)
                r = p8_figure.subprocess.run(
                    [os.path.join(texbin(), "xelatex"), "-interaction=nonstopmode", "-halt-on-error", "f.tex"],
                    cwd=d,
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=300,
                )
                pdf = os.path.join(d, "f.pdf")
                if not os.path.exists(pdf):
                    log_path = os.path.join(d, "f.log")
                    if os.path.exists(log_path):
                        with open(log_path, encoding="utf-8", errors="replace") as lf:
                            log = lf.read()
                    else:
                        log = r.stdout
                    err = next((ln for ln in log.split("\n") if ln.startswith("!")), "TeX failed")
                    return {"error": err}
                with pymupdf.open(pdf) as doc:
                    page = doc[0]
                    u = lambda x, y: (x * BP2PT, y * BP2PT)
                    glyphs = _merge_hpieces(_merge_pieces(page_glyphs(page, u)))
                    paths, masks = [], []
                    for dr in page.get_drawings():
                        fill = dr.get("fill")
                        kind = dr.get("type", "s")
                        if kind == "f" and fill is not None and min(fill) > 0.9:
                            q = dr["rect"]
                            if max(q.width, q.height) * BP2PT < 60:
                                masks.append({"box": [q.x0 * BP2PT, q.y0 * BP2PT, q.x1 * BP2PT, q.y1 * BP2PT], "after": len(paths)})
                            continue
                        pts, polys = [], []

                        def flush():
                            if len(pts) >= 2:
                                polys.append(np.array(pts, float))
                            pts.clear()

                        for it in dr["items"]:
                            op = it[0]
                            if op == "l":
                                a, b = it[1], it[2]
                                seg = [(a.x, a.y), (b.x, b.y)]
                            elif op == "c":
                                a, c1, c2, b = it[1], it[2], it[3], it[4]
                                t = np.linspace(0, 1, 14)[:, None]
                                P = (
                                    (1 - t) ** 3 * np.array([a.x, a.y])
                                    + 3 * (1 - t) ** 2 * t * np.array([c1.x, c1.y])
                                    + 3 * (1 - t) * t ** 2 * np.array([c2.x, c2.y])
                                    + t ** 3 * np.array([b.x, b.y])
                                )
                                seg = [tuple(p) for p in P]
                            elif op == "re":
                                q = it[1]
                                seg = [(q.x0, q.y0), (q.x1, q.y0), (q.x1, q.y1), (q.x0, q.y1), (q.x0, q.y0)]
                                flush()
                            elif op == "qu":
                                q = it[1]
                                seg = [(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y), (q.ul.x, q.ul.y)]
                                flush()
                            else:
                                continue
                            if pts and np.hypot(pts[-1][0] - seg[0][0], pts[-1][1] - seg[0][1]) > 0.3:
                                flush()
                            pts.extend(seg if not pts else seg[1:])
                        flush()
                        for P in polys:
                            P = P * BP2PT
                            paths.append(
                                {
                                    "pts": P,
                                    "closed": bool(dr.get("closePath")) or np.hypot(*(P[0] - P[-1])) < 0.3,
                                    "fill": kind in ("f", "fs"),
                                    "stroke": kind in ("s", "fs"),
                                    "width": (dr.get("width") or 0.4) * BP2PT,
                                    "kind": "curve" if any(it[0] == "c" for it in dr["items"]) else "line",
                                }
                            )
                    w, h = page.rect.width * BP2PT, page.rect.height * BP2PT
            return {"w": w, "h": h, "paths": paths, "glyphs": glyphs, "masks": masks}

        p8_figure.compile_fig = _safe_compile_fig
        p8_figure._studio_compile_patched = True

    # --- Patch 9: p3.write.Doc.header flexible Page-1 positioning (left / center / right / custom 2D) ---
    if not getattr(p3_write.Doc, "_studio_header_patched", False):
        import numpy as np

        _orig_doc_header = p3_write.Doc.header

        def _snap_one_rng(rng):
            if rng is None:
                return None
            if hasattr(rng, "bit_generator"):
                return ("np", rng.bit_generator.state)
            if hasattr(rng, "getstate"):
                return ("py", rng.getstate())
            return None

        def _restore_one_rng(rng, saved):
            if rng is None or saved is None:
                return
            kind, state = saved
            if kind == "np":
                rng.bit_generator.state = state
            elif kind == "py":
                rng.setstate(state)

        def _studio_doc_header(self, text):
            if not text or not str(text).strip():
                self._studio_header_meta = None
                return

            p = self.cur
            W = float(self.W)
            H = float(self.H)
            SAFE_X = 0.025 * W
            SAFE_Y = 0.018 * H
            page_left = float(p.x0)
            page_right = float(self._right(p))

            align = str(_ACTIVE_HEADER_LAYOUT.get("align") or "right").strip().lower()
            if align not in ("left", "center", "right", "custom"):
                align = "right"
            pos = _ACTIVE_HEADER_LAYOUT.get("pos")

            def _box_from_glyphs(g_start: int):
                pts = [q for g in p.glyphs[g_start:] for q in g["strokes"] if len(q)]
                if not pts:
                    return None
                P = np.concatenate(pts)
                return (float(P[:, 0].min()), float(P[:, 1].min()), float(P[:, 0].max()), float(P[:, 1].max()))

            def _norm_box(x0: float, y0: float, x1: float, y1: float) -> dict[str, float]:
                bx0 = max(0.0, min(1.0, x0 / W))
                by0 = max(0.0, min(1.0, y0 / H))
                bx1 = max(bx0, min(1.0, x1 / W))
                by1 = max(by0, min(1.0, y1 / H))
                bw = bx1 - bx0
                bh = by1 - by0
                return {
                    "x": round(bx0, 5),
                    "y": round(by0, 5),
                    "w": round(bw, 5),
                    "h": round(bh, 5),
                    "cx": round(bx0 + bw / 2.0, 5),
                    "cy": round(by0 + bh / 2.0, 5),
                }

            def _clamp_center(cx: float, cy: float, half_w: float, half_h: float) -> tuple[float, float]:
                min_cx = SAFE_X + half_w
                max_cx = W - SAFE_X - half_w
                out_cx = (W / 2.0) if min_cx > max_cx else max(min_cx, min(max_cx, cx))
                min_cy = SAFE_Y + half_h
                max_cy = H - SAFE_Y - half_h
                out_cy = (H / 2.0) if min_cy > max_cy else max(min_cy, min(max_cy, cy))
                return out_cx, out_cy

            # Preserve upstream printed form-field filling on answer_sheet / lab_report when align == "right"
            if p.paper.get("fields") and align == "right":
                g0 = len(p.glyphs)
                _orig_doc_header(self, text)
                fb = _box_from_glyphs(g0)
                if fb is not None:
                    hbox = _norm_box(*fb)
                    span_w = max(fb[2] - fb[0], float(p.em))
                    anchor_left_cx, anchor_y = _clamp_center(page_left + span_w * 0.25, (fb[1] + fb[3]) / 2.0, span_w * 0.25, (fb[3] - fb[1]) / 2.0)
                    anchor_center_cx, _ = _clamp_center((page_left + page_right) / 2.0, anchor_y, span_w * 0.25, (fb[3] - fb[1]) / 2.0)
                    anchor_right_cx, _ = _clamp_center(page_right - span_w * 0.25, anchor_y, span_w * 0.25, (fb[3] - fb[1]) / 2.0)
                    self._studio_header_meta = {
                        "headerAlign": "right",
                        "headerPos": {"x": hbox["cx"], "y": hbox["cy"]},
                        "headerBox": hbox,
                        "headerAnchors": {
                            "left": {"x": round(anchor_left_cx / W, 5), "y": round(anchor_y / H, 5)},
                            "center": {"x": round(anchor_center_cx / W, 5), "y": round(anchor_y / H, 5)},
                            "right": {"x": round(anchor_right_cx / W, 5), "y": round(anchor_y / H, 5)},
                        },
                        "headerUsedFormFields": True,
                    }
                else:
                    self._studio_header_meta = None
                return

            initial_y = float(p.y)
            em = float(p.em)

            def _save_rngs():
                return (
                    _snap_one_rng(getattr(p, "rng", None)),
                    _snap_one_rng(getattr(getattr(p, "src", None), "rng", None)),
                    _snap_one_rng(getattr(getattr(p, "pen", None), "rng", None)),
                    _snap_one_rng(getattr(getattr(p, "math", None), "rng", None)),
                )

            def _restore_rngs(saved):
                _restore_one_rng(getattr(p, "rng", None), saved[0])
                _restore_one_rng(getattr(getattr(p, "src", None), "rng", None), saved[1])
                _restore_one_rng(getattr(getattr(p, "pen", None), "rng", None), saved[2])
                _restore_one_rng(getattr(getattr(p, "math", None), "rng", None), saved[3])

            # Pass 1A: Measure default top-row vertical position & line advance on this paper
            s_base = self.snap()
            rng_base = _save_rngs()
            g0 = len(p.glyphs)
            p.line(text, 0.0)
            default_y_after = float(p.y)
            line_bbox = _box_from_glyphs(g0)
            self.undo(s_base)
            _restore_rngs(rng_base)

            top_cy = (line_bbox[1] + line_bbox[3]) / 2.0 if line_bbox is not None else max(SAFE_Y + em * 0.5, initial_y + 0.35 * em)

            # Pass 1B: Measure exact p.write ink extent & origin-to-center offsets with bit-identical RNG state
            x_ref = W * 0.25
            base_ref = H * 0.25
            s_probe = self.snap()
            rng_probe = _save_rngs()
            g0 = len(p.glyphs)
            p.write(text, x_ref, base_ref, p.em)
            probe_bbox = _box_from_glyphs(g0)
            self.undo(s_probe)
            _restore_rngs(rng_probe)

            if probe_bbox is not None:
                ink_w = max(probe_bbox[2] - probe_bbox[0], 1.0)
                ink_h = max(probe_bbox[3] - probe_bbox[1], 1.0)
                dx_center = (probe_bbox[0] + probe_bbox[2]) / 2.0 - x_ref
                dy_center = (probe_bbox[1] + probe_bbox[3]) / 2.0 - base_ref
            else:
                ink_w = max(float(p3_write.text_width(p, text, p.em)), em)
                ink_h = em
                dx_center = ink_w / 2.0
                dy_center = -0.35 * em

            half_w = ink_w / 2.0
            half_h = ink_h / 2.0
            anchor_left_cx, anchor_y = _clamp_center(page_left + half_w, top_cy, half_w, half_h)
            anchor_center_cx, _ = _clamp_center((page_left + page_right) / 2.0, top_cy, half_w, half_h)
            anchor_right_cx, _ = _clamp_center(page_right - 0.5 * em - half_w, top_cy, half_w, half_h)

            if align == "left":
                target_cx, target_cy = anchor_left_cx, anchor_y
            elif align == "center":
                target_cx, target_cy = anchor_center_cx, anchor_y
            elif align == "right":
                target_cx, target_cy = anchor_right_cx, anchor_y
            else:
                if isinstance(pos, dict) and "x" in pos and "y" in pos:
                    req_x = max(0.0, min(1.0, float(pos["x"])))
                    req_y = max(0.0, min(1.0, float(pos["y"])))
                    target_cx, target_cy = _clamp_center(req_x * W, req_y * H, half_w, half_h)
                else:
                    target_cx, target_cy = anchor_right_cx, anchor_y

            # Pass 2: Draw final header strokes at exact clamped target center
            x_write = target_cx - dx_center
            base_write = target_cy - dy_center
            g0 = len(p.glyphs)
            p.write(text, x_write, base_write, p.em)
            final_bbox = _box_from_glyphs(g0)
            if final_bbox is not None:
                fx0, fy0, fx1, fy1 = final_bbox
            else:
                fx0, fy0, fx1, fy1 = target_cx - half_w, target_cy - half_h, target_cx + half_w, target_cy + half_h

            # Body cursor / two-column clearance rules
            if align in ("left", "center", "right"):
                p.y = max(initial_y, default_y_after)
                self.gap(0.3)
                if getattr(p, "cols", None):
                    p.y_top = max(p.y_top, p.y)
            else:
                # In custom mode, reserve top space only if placed inside the first-line header band;
                # otherwise float freely at exact (x, y) without shifting body text.
                if fy1 > initial_y - 0.1 * em and fy0 < initial_y + 1.5 * em and fy1 < initial_y + 2.6 * em:
                    p.y = max(initial_y, fy1 + 0.35 * em)
                    if getattr(p, "cols", None) and fx1 > p.cols[1][0] - 0.5 * em:
                        p.y_top = max(p.y_top, p.y)

            hbox = _norm_box(fx0, fy0, fx1, fy1)
            anchors = {
                "left": {"x": round(anchor_left_cx / W, 5), "y": round(anchor_y / H, 5)},
                "center": {"x": round(anchor_center_cx / W, 5), "y": round(anchor_y / H, 5)},
                "right": {"x": round(anchor_right_cx / W, 5), "y": round(anchor_y / H, 5)},
            }
            self._studio_header_meta = {
                "headerAlign": align,
                "headerPos": {"x": hbox["cx"], "y": hbox["cy"]},
                "headerBox": hbox,
                "headerAnchors": anchors,
                "headerUsedFormFields": False,
            }

        p3_write.Doc.header = _studio_doc_header
        p3_write.Doc._studio_header_patched = True

    # --- Patch 10: p3.homework.extract Windows-safe PDF extraction (close fitz.open + avoid spawn fork-bomb) ---
    try:
        import p3.homework as p3_homework

        if not getattr(p3_homework, "_studio_extract_patched", False):
            def _safe_extract_one(args):
                import fitz
                from p3.paper_pdf import centre_line_pairs

                path, pno = args
                with fitz.open(path) as doc:
                    pg = doc[pno]
                    ink, rules, lines, rule_x = p3_homework.page_paths(pg, with_lines=True)
                    strokes = []
                    for fill in ink:
                        for rings in p3_homework.split_rings(fill):
                            c = centre_line_pairs(rings)
                            if c:
                                strokes.append(c[0])
                    strokes += lines
                    if not strokes:
                        strokes = p3_homework.raster_ink(pg)
                    return {
                        "file": os.path.basename(path),
                        "page": pno,
                        "size_mm": (pg.rect.width * p3_homework.PT_MM, pg.rect.height * p3_homework.PT_MM),
                        "rules": rules,
                        "rule_x": rule_x,
                        "strokes": strokes,
                    }

            def _safe_extract(args):
                import fitz

                jobs = []
                for p in sorted(glob.glob(os.path.join(args.pdfs, "*.pdf"))):
                    with fitz.open(p) as doc:
                        jobs += [(p, i) for i in range(doc.page_count)]
                pages = []
                # On Windows, multiprocessing.Pool spawns full Python interpreters (expensive + Defender scan);
                # run cleanly in-process for small/medium homework sets or when procs <= 1.
                if os.name == "nt" or getattr(args, "procs", 1) <= 1 or len(jobs) <= 8:
                    for k, jb in enumerate(jobs):
                        pages.append(_safe_extract_one(jb))
                        if k % 5 == 0 or k + 1 == len(jobs):
                            print(f"{k + 1}/{len(jobs)} pages", flush=True)
                else:
                    from multiprocessing import Pool

                    with Pool(min(int(args.procs), len(jobs))) as pool:
                        for k, r in enumerate(pool.imap_unordered(p3_homework._extract_one, jobs, chunksize=1)):
                            pages.append(r)
                            if k % 20 == 0 or k + 1 == len(jobs):
                                print(f"{k + 1}/{len(jobs)} pages", flush=True)
                pages.sort(key=lambda r: (r["file"], r["page"]))
                with open(args.out_pages, "wb") as fp:
                    pickle.dump(pages, fp)
                print(f"{len(pages)} pages, {sum(len(p['strokes']) for p in pages)} strokes -> {args.out_pages}", flush=True)

            p3_homework.extract = _safe_extract
            p3_homework._studio_extract_patched = True
    except Exception:
        pass

    # --- Patch 11: p11.build quiet subprocess (never flash console / inherit stdin) ---
    try:
        import p11.build as p11_build

        if not getattr(p11_build, "_studio_subproc_patched", False):
            _orig_p11_run = p11_build.subprocess.run

            def _quiet_p11_run(*args, **kwargs):
                if os.name == "nt":
                    kwargs.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
                if "input" not in kwargs and "stdin" not in kwargs:
                    kwargs["stdin"] = subprocess.DEVNULL
                return _orig_p11_run(*args, **kwargs)

            p11_build.subprocess.run = _quiet_p11_run
            p11_build._studio_subproc_patched = True
    except Exception:
        pass

    # --- Patch 12: p11.paper / p11.read resolve blank collection sheet PDFs from vendor_dir ---
    # Upstream p11/read.py opens os.path.join("glyphsheet/p11", PDF_NAME[sh]) relative to cwd,
    # which fails whenever cwd is HolographData instead of vendor/holograph.
    try:
        import p11.paper as p11_paper
        import p11.read as p11_read

        vendor_p11_dir = config.vendor_dir / "glyphsheet" / "p11"
        if vendor_p11_dir.is_dir():
            p11_paper.OUT = str(vendor_p11_dir)

        if not getattr(p11_read, "_studio_read_pdf_patched", False):
            def _studio_read_pdf(pdf, sheet=None):
                import fitz
                import numpy as np
                from p11.paper import PDF_NAME, layout
                from p3.paper import smooth
                from p3.paper_pdf import assign, centre_line_pairs

                given = sheet
                docs, found, n_strokes, n_out = {}, [], 0, 0
                blanks = {}
                try:
                    with fitz.open(pdf) as doc:
                        for pi, page in enumerate(doc):
                            paths = p11_read._paths(page)
                            code = p11_read._page_code(paths)
                            if code is None:
                                if given is None or pi >= len(layout(given)):
                                    print(f"page {pi + 1}: no page code, skipped", flush=True)
                                    continue
                                code = (given, pi)
                            sh, pno = code
                            sheet = sheet or sh
                            if sh not in blanks:
                                cand_vendor = vendor_p11_dir / PDF_NAME[sh]
                                cand_cwd = Path("glyphsheet") / "p11" / PDF_NAME[sh]
                                blank_path = cand_vendor if cand_vendor.is_file() else cand_cwd
                                blanks[sh] = fitz.open(str(blank_path))
                            printed = p11_read._printed(paths, p11_read._paths(blanks[sh][pno]))
                            ink = [p for p, pr in zip(paths, printed) if not pr]
                            strokes = []
                            for kd, subs, w, *_ in ink:
                                if kd == "f":
                                    cl = centre_line_pairs(subs)
                                    if cl:
                                        strokes.append(cl)
                                else:
                                    strokes.append(subs)
                            cells = layout(sh)[pno]["cells"]
                            where = assign(strokes, cells)
                            n_strokes += len(strokes)
                            n_out += sum(w is None for w in where)
                            by_cell = {}
                            for s, i in zip(strokes, where):
                                if i is not None:
                                    by_cell.setdefault(i, []).extend(s)
                            for i, c in enumerate(cells):
                                S = by_cell.get(i)
                                if not S:
                                    continue
                                u = c["w"] if c["kind"] == "box" else c["h"]
                                st = [
                                    [
                                        [round((x - c["x"]) / u, 4), round((y - c["y"]) / u, 4), 0]
                                        for x, y in smooth(np.asarray(p) * 10) / 10
                                    ]
                                    for p in S
                                    if len(p)
                                ]
                                docs.setdefault(c["key"], p11_read._doc(c))["samples"].append(
                                    {"strokes": st, "w": 0, "h": 0, "pointer": "pdf", "at": c["sample"]}
                                )
                            found.append(pno + 1)
                finally:
                    for bdoc in blanks.values():
                        try:
                            bdoc.close()
                        except Exception:
                            pass

                for d in docs.values():
                    d["samples"].sort(key=lambda s: s["at"])
                print(
                    f"{pdf}: pages {found} of {sheet}; {n_strokes} strokes, {n_strokes - n_out} placed, {n_out} outside every area",
                    flush=True,
                )
                return sheet, docs, {"pages": found, "strokes": n_strokes, "outside": n_out}

            p11_read.read_pdf = _studio_read_pdf
            p11_read._studio_read_pdf_patched = True
    except Exception:
        pass

    # --- Patch 13: TORCH_HOME isolation + offline SDT loader (skip wasted 44.7 MB resnet18 download) ---
    # dailenson/SDT calls torchvision.models.resnet18(pretrained=True) inside SDT_Generator.__init__
    # and Content_TR.__init__, immediately followed by _reset_parameters() and strict load_state_dict(ckpt).
    # Patching load_sdt lazily ensures 100% offline, instant SDT loading with bit-identical weights.
    os.environ.setdefault("TORCH_HOME", str(config.cache_dir / "torch"))
    try:
        import p3.write as p3_write

        if not getattr(p3_write.Profile, "_studio_ensure_patched", False):
            _orig_profile_ensure = p3_write.Profile.ensure

            def _studio_profile_ensure(self, chars, *args, **kwargs):
                cjk = self.gen.get("cjk") or {}
                own_cjk = self.gen.get("own_cjk") or {}
                need = [c for c in chars if "\u4e00" <= c <= "\u9fff" and not cjk.get(c) and not own_cjk.get(c)]
                if need:
                    apply_ml_worker_shims(config)
                return _orig_profile_ensure(self, chars, *args, **kwargs)

            p3_write.Profile.ensure = _studio_profile_ensure
            p3_write.Profile._studio_ensure_patched = True
    except Exception:
        pass

    _PATCHED = True


def apply_ml_worker_shims(config: StudioConfig) -> None:
    """Apply GPU/SDT shims that touch torch/torchvision (called in worker_profile & lazily on SDT load)."""
    os.environ.setdefault("TORCH_HOME", str(config.cache_dir / "torch"))
    ml_sp = config.ml_site_packages
    if ml_sp.is_dir() and str(ml_sp) not in sys.path:
        sys.path.append(str(ml_sp))
    try:
        import inspect
        import math
        import p2.generate as p2_gen

        if not getattr(p2_gen, "_studio_load_sdt_patched", False):
            _orig_load_sdt = p2_gen.load_sdt

            def _patch_sdt_temperature_inference() -> None:
                import torch
                from einops import rearrange
                import models.model as sdt_model_mod
                from models.gmm import get_seq_from_gmm

                cls = sdt_model_mod.SDT_Generator
                if getattr(cls, "_studio_temp_inference_patched", False):
                    return
                if len(inspect.signature(cls.inference).parameters) >= 5:
                    cls._studio_temp_inference_patched = True
                    return

                def _sample_seq_from_gmm(gmm_pred, temp: float = 0.0):
                    if temp is None or float(temp) <= 0.0:
                        return get_seq_from_gmm(gmm_pred)
                    tau = float(temp)
                    gmm_pred = gmm_pred.reshape(-1, 123)
                    z_pen_logits = gmm_pred[:, 0:3]
                    z_pi_raw, z_mu1, z_mu2, z_s1_raw, z_s2_raw, z_corr_raw = torch.split(gmm_pred[:, 3:], 20, 1)
                    pi = torch.softmax(z_pi_raw / tau, dim=-1)
                    idx = torch.multinomial(pi, num_samples=1).squeeze(1)
                    row = torch.arange(gmm_pred.shape[0], device=gmm_pred.device, dtype=torch.long)
                    mu1 = z_mu1[row, idx]
                    mu2 = z_mu2[row, idx]
                    scale = math.sqrt(tau)
                    s1 = torch.clamp(torch.exp(z_s1_raw[row, idx]), max=500.0) * scale
                    s2 = torch.clamp(torch.exp(z_s2_raw[row, idx]), max=500.0) * scale
                    rho = torch.tanh(z_corr_raw[row, idx]).clamp(-0.999, 0.999)
                    z1 = torch.randn_like(mu1)
                    z2 = torch.randn_like(mu2)
                    next_x1 = mu1 + s1 * z1
                    next_x2 = mu2 + s2 * (rho * z1 + torch.sqrt(1.0 - rho * rho) * z2)
                    pen_probs = torch.softmax(z_pen_logits / max(tau, 1e-3), dim=-1)
                    pen_idx = torch.multinomial(pen_probs, num_samples=1).squeeze(1)
                    pen_state = torch.nn.functional.one_hot(pen_idx, num_classes=3).to(gmm_pred)
                    return torch.cat([next_x1.unsqueeze(1), next_x2.unsqueeze(1), pen_state], dim=-1)

                def _inference_with_temp(self, style_imgs, char_img, max_len, temp=0.0):
                    batch_size, num_imgs, in_planes, h, w = style_imgs.shape
                    style_imgs = style_imgs.view(-1, in_planes, h, w)
                    style_embe = self.Feat_Encoder(style_imgs)
                    feat_st = style_embe.reshape(batch_size * num_imgs, 512, -1).permute(2, 0, 1)
                    feat_st_enc = self.add_position(feat_st)
                    memory = self.base_encoder(feat_st_enc)
                    memory_writer = rearrange(self.writer_head(memory), "t (b n) c -> (t n) b c", b=batch_size)
                    memory_glyph = rearrange(self.glyph_head(memory), "t (b n) c -> (t n) b c", b=batch_size)

                    char_emb = self.content_encoder(char_img)
                    char_emb = torch.mean(char_emb, 0)
                    src_tensor = torch.zeros(max_len + 1, batch_size, 512).to(char_emb)
                    pred_sequence = torch.zeros(max_len, batch_size, 5).to(char_emb)
                    src_tensor[0] = char_emb
                    tgt_mask = sdt_model_mod.generate_square_subsequent_mask(sz=max_len + 1).to(char_emb)
                    for i in range(max_len):
                        src_tensor[i] = self.add_position(src_tensor[i], step=i)
                        wri_hs = self.wri_decoder(src_tensor, memory_writer, tgt_mask=tgt_mask)
                        hs = self.gly_decoder(wri_hs[-1], memory_glyph, tgt_mask=tgt_mask)
                        output_hid = hs[-1][i]
                        gmm_pred = self.EmbtoSeq(output_hid)
                        pred_sequence[i] = _sample_seq_from_gmm(gmm_pred, temp)
                        pen_state = pred_sequence[i, :, 2:]
                        seq_emb = self.SeqtoEmb(pred_sequence[i])
                        src_tensor[i + 1] = seq_emb
                        if sum(pen_state[:, -1]) == batch_size:
                            break
                    return pred_sequence.transpose(0, 1)

                cls.inference = _inference_with_temp
                cls._studio_temp_inference_patched = True

            def _offline_load_sdt(cfg_file, ckpt):
                import torchvision.models as tv_models

                orig_resnet18 = tv_models.resnet18

                def _resnet18_no_download(*args, **kwargs):
                    kwargs.pop("pretrained", None)
                    kwargs["weights"] = None
                    return orig_resnet18(*args, **kwargs)

                tv_models.resnet18 = _resnet18_no_download
                try:
                    m = _orig_load_sdt(cfg_file, ckpt)
                finally:
                    tv_models.resnet18 = orig_resnet18
                _patch_sdt_temperature_inference()
                return m

            p2_gen.load_sdt = _offline_load_sdt
            p2_gen._studio_load_sdt_patched = True
    except Exception:
        pass


def platform_name() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def arch_name() -> str:
    return platform.machine().lower() or "x86_64"
