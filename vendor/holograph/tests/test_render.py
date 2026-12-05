"""End to end: one homework with a preset hand, every look. Skipped until `holograph download` has put the
preset hands in data/ and XeLaTeX is installed."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAVE_DATA = os.path.exists(os.path.join(ROOT, "data/p3/preset_neat/gen.pkl"))


def _tex():
    sys.path.insert(0, ROOT)
    from p1.paths import texbin
    return texbin()


@pytest.mark.skipif(not HAVE_DATA, reason="run `holograph download` first")
@pytest.mark.skipif(not _tex(), reason="XeLaTeX not installed")
def test_render_all_looks(tmp_path):
    out = tmp_path / "prob"
    r = subprocess.run([sys.executable, "-m", "holograph", "render", "tests/courses/prob_zh.md", "--hand", "preset:neat",
                        "--look", "ipad", "pdf", "photo", "scan", "scanapp", "--pages", "1", "--out", str(out)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    for f in ("prob_1_ipad.png", "prob.pdf", "prob_1_photo.jpg", "prob_1_scan.jpg", "prob_1_scanapp.jpg"):
        assert (tmp_path / f).stat().st_size > 10_000, f
