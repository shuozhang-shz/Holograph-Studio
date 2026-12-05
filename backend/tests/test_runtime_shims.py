"""Tests for runtime_shim: Windows upstream bug fixes, cache redirection, and TinyTeX discovery."""

from __future__ import annotations

import os
import pickle
from pathlib import Path

import numpy as np

from holograph_studio_server.config import StudioConfig
from holograph_studio_server.runtime_shim import apply_upstream_shims, discover_texbin, is_valid_texbin
from conftest import make_synthetic_profile


def test_windows_profiles_glob_shim_returns_real_names(studio_config: StudioConfig):
    """Verify upstream holograph/env.py:178 Windows trailing-backslash bug is fixed at runtime."""
    apply_upstream_shims(studio_config)
    make_synthetic_profile(studio_config.data_root, "alice")
    make_synthetic_profile(studio_config.data_root, "bob")

    import holograph.env as h_env

    found = h_env.profiles()
    names = [n for n, _calib, _src in found]
    assert names == ["alice", "bob"]
    assert all(n != "" for n in names)
    assert all(calib for _n, calib, _src in found)


def test_profile_borrow_windows_backslash_shim(studio_config: StudioConfig):
    """Verify p3/write.py:464 Profile.borrow skips self on Windows paths and borrows from presets."""
    apply_upstream_shims(studio_config)
    stroke_self = np.array([[0.0, 0.0], [5.0, 5.0]], dtype=np.float64)
    stroke_donor = np.array([[1.0, 2.0], [8.0, 9.0]], dtype=np.float64)

    # Create two synthetic presets under data_root
    p_self = studio_config.data_root / "data" / "p3" / "preset_alpha"
    p_donor = studio_config.data_root / "data" / "p3" / "preset_neat"
    p_self.mkdir(parents=True, exist_ok=True)
    p_donor.mkdir(parents=True, exist_ok=True)
    with open(p_self / "gen.pkl", "wb") as f:
        pickle.dump({"cjk": {"自": [[stroke_self]]}}, f)
    with open(p_donor / "gen.pkl", "wb") as f:
        pickle.dump({"cjk": {"借": [[stroke_donor]], "自": [[stroke_donor]]}}, f)

    import p3.write as p3_write

    class DummyProf:
        name = "preset_alpha"
        gen = {"cjk": {"自": [[stroke_self]]}}

    dummy = DummyProf()
    got = p3_write.Profile.borrow(dummy, ["借"])
    assert got == {"借"}
    assert "借" in dummy.gen["cjk"]
    # Self's existing char must remain untouched
    assert np.allclose(dummy.gen["cjk"]["自"][0][0], stroke_self)


def test_paths_and_caches_stay_inside_writable_data_root(studio_config: StudioConfig):
    """Verify p3.auto.Paths, p6.texmath cache, and p8.figure cache write inside data_root/cache_dir."""
    apply_upstream_shims(studio_config)
    assert Path(os.getcwd()).resolve() == studio_config.data_root.resolve()

    from p3.auto import Paths
    import p6.texmath as p6_texmath
    import p8.figure as p8_figure

    p = Paths("probe_user")
    assert (studio_config.data_root / "data" / "p3" / "probe_user").is_dir()
    assert (studio_config.data_root / "runs" / "p5" / "probe_user").is_dir()
    assert not (studio_config.vendor_dir / "data" / "p3" / "probe_user").exists()

    tm = p6_texmath.TexMath()
    assert Path(tm.cache_path).resolve() == (studio_config.cache_dir / "texmath_cache.pkl").resolve()
    assert Path(p8_figure.CACHE).resolve() == (studio_config.cache_dir / "fig_cache.pkl").resolve()


def test_discover_texbin_requires_both_xelatex_and_kpsewhich(studio_config: StudioConfig, tmp_path: Path, monkeypatch):
    """FN_TEXBIN validation must reject dirs missing kpsewhich and accept dirs with both binaries."""
    ext = ".exe" if os.name == "nt" else ""
    only_xe = tmp_path / "only_xe"
    only_xe.mkdir()
    (only_xe / f"xelatex{ext}").write_bytes(b"")

    both = tmp_path / "both_bins"
    both.mkdir()
    (both / f"xelatex{ext}").write_bytes(b"")
    (both / f"kpsewhich{ext}").write_bytes(b"")

    assert not is_valid_texbin(only_xe)
    assert is_valid_texbin(both)

    monkeypatch.setenv("FN_TEXBIN", str(both))
    studio_config.tex_bin_dir = None
    assert Path(discover_texbin(studio_config) or "").resolve() == both.resolve()


def test_real_tinytex_formula_and_tikz_figure_windows_shim(studio_config: StudioConfig):
    """If bundled runtime/tinytex is installed locally, verify real XeLaTeX math + TikZ figure compile without WinError 32."""
    import pytest

    texbin = discover_texbin(studio_config)
    if not texbin:
        pytest.skip("Local TinyTeX not installed")

    apply_upstream_shims(studio_config)
    import p6.texmath as p6_texmath
    import p8.figure as p8_figure

    glyphs, rules = p6_texmath.layout(r"\frac{\partial \sigma_{ij}}{\partial x_j} + \rho b_i = \rho \frac{Dv_i}{Dt}", 60.0)
    assert len(glyphs) > 10
    assert len(rules) >= 2
    assert (studio_config.cache_dir / "texmath_cache.pkl").is_file()

    fig = p8_figure.layout(
        r"\begin{tikzpicture}\draw[->,thick] (0,0) -- (2,0) node[right] {$\sigma_{xx}$};\end{tikzpicture}"
    )
    assert "error" not in fig, fig
    assert len(fig["paths"]) >= 1
    assert len(fig["glyphs"]) >= 1
    assert (studio_config.cache_dir / "fig_cache.pkl").is_file()


def test_worker_line_capturing_stream_never_recurses_on_redirected_stdout():
    """Regression test for #42: print() to redirected sys.stdout must emit exactly one @@LOG line without recursing."""
    import io
    import json
    import sys

    from holograph_studio_server.worker_render import _LineCapturingStream, _emit

    sink = io.StringIO()
    diags: list[dict] = []
    capture = _LineCapturingStream(diags, out_stream=sink)

    orig = sys.stdout
    sys.stdout = capture
    try:
        print("warning: dark_ruled exists only on a screen (no real paper is dark); no photo")
        print("warning: The `fitz` API is deprecated and will be removed in future. Use `import pymupdf` instead.")
        print("TeX error: \\unknowncmd -> Undefined control sequence")
        print("plain log line with \\backslash")
        # Even calling _emit directly without out_stream while sys.stdout is redirected must unwrap safely!
        _emit("PROGRESS", {"stage": "test", "progress": 0.5})
        capture.flush()
    finally:
        sys.stdout = orig

    lines = [ln for ln in sink.getvalue().splitlines() if ln.strip()]
    assert len(lines) == 5, lines
    assert lines[0].startswith("@@LOG ")
    assert json.loads(lines[0][6:]) == {
        "level": "warn",
        "line": "warning: dark_ruled exists only on a screen (no real paper is dark); no photo",
    }
    assert json.loads(lines[1][6:])["level"] == "info"  # fitz deprecation suppressed from user warnings
    assert json.loads(lines[2][6:])["level"] == "warn"
    assert json.loads(lines[3][6:]) == {"level": "info", "line": r"plain log line with \backslash"}
    assert lines[4].startswith("@@PROGRESS ")
    assert len(diags) == 2
    assert {d["kind"] for d in diags} == {"screen_only", "tex"}
