"""Runtime isolation, TinyTeX/Pandoc/GPU discovery, and Windows upstream bug shims.

IMPORTANT: Never modifies any files under vendor/holograph/. All upstream fixes are
applied cleanly in-memory at runtime after putting vendor/holograph on sys.path[0]
and switching cwd to the user's writable HOLOGRAPH_DATA_ROOT.
"""

from __future__ import annotations

import glob
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import StudioConfig, detect_repo_root

_PATCHED = False
_ACTIVE_CONFIG: StudioConfig | None = None
_ACTIVE_TEXMATH_CACHE: str = "data/p6/texmath_cache.pkl"
_ACTIVE_GLYPHSHEET_P11: Path | None = None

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
    if not directory:
        return False
    p = Path(directory)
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
        config.tex_bin_dir,
        os.environ.get("FN_TEXBIN"),
    ]

    # Bundled TinyTeX in repo, resources, or user data_root
    for base in (
        repo_root / "runtime" / "tinytex" / "bin",
        config.data_root / "runtime" / "tinytex" / "bin",
        config.vendor_dir.parent.parent / "runtime" / "tinytex" / "bin",
        Path(sys.executable).resolve().parent.parent / "tinytex" / "bin",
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
        if is_valid_texbin(cand):
            return str(Path(cand).resolve())
    return None


def configure_isolated_tex_env(texbin_dir: str, config: StudioConfig) -> None:
    """Set FN_TEXBIN and isolate bundled TinyTeX TEXMF trees if TinyTeX root is detected."""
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
    if not cand:
        return None
    if os.path.isfile(cand):
        return str(Path(cand).resolve())
    if os.name == "nt" and not cand.lower().endswith(".exe") and os.path.isfile(cand + ".exe"):
        return str(Path(cand + ".exe").resolve())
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


def probe_tex(texbin_dir: str | None) -> dict[str, Any]:
    """Inspect XeLaTeX version, kpsewhich availability, core OTF fonts, and key packages."""
    if not is_valid_texbin(texbin_dir):
        return {
            "available": False,
            "binDir": texbin_dir or "",
            "xelatex": "",
            "kpsewhich": "",
            "version": "",
            "fontsVerified": [],
            "missingFonts": list(REQUIRED_TEX_FONTS),
            "packagesVerified": [],
        }

    assert texbin_dir is not None
    xe = str(Path(texbin_dir) / _tex_exe("xelatex"))
    kp = str(Path(texbin_dir) / _tex_exe("kpsewhich"))

    version = ""
    try:
        r = subprocess.run([xe, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10, **no_window_kwargs())
        if r.returncode == 0 and r.stdout:
            version = r.stdout.splitlines()[0].strip()
    except Exception:
        pass

    fonts_ok: list[str] = []
    missing_fonts: list[str] = []
    try:
        r = subprocess.run([kp, *REQUIRED_TEX_FONTS], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15, **no_window_kwargs())
        found_lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
        found_names = {Path(ln).name.lower() for ln in found_lines}
        for f in REQUIRED_TEX_FONTS:
            if f.lower() in found_names:
                fonts_ok.append(f)
            else:
                missing_fonts.append(f)
    except Exception:
        missing_fonts = list(REQUIRED_TEX_FONTS)

    pkg_files = [f"{p}.sty" if p != "standalone" else "standalone.cls" for p in CORE_TEX_PACKAGES]
    pkgs_ok: list[str] = []
    try:
        r = subprocess.run([kp, *pkg_files], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15, **no_window_kwargs())
        found_names = {Path(ln.strip()).name.lower() for ln in r.stdout.splitlines() if ln.strip()}
        for pkg, fname in zip(CORE_TEX_PACKAGES, pkg_files):
            if fname.lower() in found_names:
                pkgs_ok.append(pkg)
    except Exception:
        pass

    return {
        "available": True,
        "binDir": texbin_dir,
        "xelatex": xe,
        "kpsewhich": kp,
        "version": version or "XeLaTeX",
        "fontsVerified": fonts_ok,
        "missingFonts": missing_fonts,
        "packagesVerified": pkgs_ok,
    }


def probe_pandoc(pandoc_path: str | None) -> dict[str, Any]:
    resolved = _resolve_existing_exe(pandoc_path)
    if not resolved:
        return {"available": False, "path": "", "version": ""}
    ver = ""
    try:
        r = subprocess.run([resolved, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=8, **no_window_kwargs())
        if r.returncode == 0 and r.stdout:
            ver = r.stdout.splitlines()[0].strip()
    except Exception:
        pass
    return {"available": True, "path": resolved, "version": ver or "pandoc"}


def probe_gpu() -> dict[str, Any]:
    """Detect NVIDIA GPU via nvidia-smi and PyTorch CUDA readiness without failing on CPU-only machines."""
    nvidia_detected = False
    device_name = ""
    vram_mb = 0
    driver_version = ""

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

    torch_installed = False
    torch_version = ""
    cuda_available = False
    cuda_version = ""
    try:
        import torch

        torch_installed = True
        torch_version = getattr(torch, "__version__", "")
        cuda_available = bool(torch.cuda.is_available())
        cuda_version = getattr(torch.version, "cuda", None) or ""
        if cuda_available and not device_name:
            device_name = torch.cuda.get_device_name(0)
            props = torch.cuda.get_device_properties(0)
            vram_mb = int(props.total_memory // (1024 * 1024))
            nvidia_detected = True
    except Exception:
        pass

    return {
        "available": cuda_available or nvidia_detected,
        "cudaAvailable": cuda_available,
        "torchInstalled": torch_installed,
        "torchVersion": torch_version,
        "cudaVersion": cuda_version or None,
        "nvidiaSmiDetected": nvidia_detected,
        "deviceName": device_name or ("CPU / Apple Silicon (Render-Only)" if sys.platform == "darwin" else "No NVIDIA GPU Detected"),
        "name": device_name or ("Apple Silicon / CPU" if sys.platform == "darwin" else "No NVIDIA GPU"),
        "vramMb": vram_mb,
        "vramGb": round(vram_mb / 1024.0, 1) if vram_mb else 0.0,
        "driverVersion": driver_version or None,
    }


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

    _PATCHED = True


def platform_name() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def arch_name() -> str:
    return platform.machine().lower() or "x86_64"
