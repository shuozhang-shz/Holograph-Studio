"""Regression tests for ML extension pack installer, UNC path stripping, RemoteZip extraction, and granular health API."""

from __future__ import annotations

import http.server
import io
import json
import pickle
import socketserver
import threading
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from holograph_studio_server.assets import (
    _extract_single_member_from_remote_zip,
    _purge_stale_ml_packages,
    _resolve_cuda_wheel_urls,
    inspect_assets,
)
from holograph_studio_server.config import StudioConfig, clean_win_path
from holograph_studio_server.jobs import JobManager
from holograph_studio_server.profiles import _update_progress_from_training_log


def test_clean_win_path_and_studio_config_unc_self_heal(tmp_path: Path):
    """Verify \\\\?\\ UNC prefixes from Tauri resource_dir are stripped and self-healed on config load."""
    import os

    if os.name == "nt":
        assert clean_win_path(r"\\?\E:\Holograph Studio\runtime\tinytex\bin\windows") == r"E:\Holograph Studio\runtime\tinytex\bin\windows"
        assert clean_win_path(r"\\?\UNC\server\share\dir") == r"\\server\share\dir"

    cfg_file = tmp_path / "studio-config.json"
    droot = tmp_path / "data"
    cfg_file.write_text(
        json.dumps(
            {
                "dataRoot": str(droot),
                "texBinDir": r"\\?\E:\Holograph Studio\runtime\tinytex\bin\windows",
            }
        ),
        encoding="utf-8",
    )
    cfg = StudioConfig.load(data_root=str(droot), config_file=str(cfg_file))
    if os.name == "nt":
        assert cfg.tex_bin_dir == r"E:\Holograph Studio\runtime\tinytex\bin\windows"
        reloaded = json.loads(cfg_file.read_text(encoding="utf-8"))
        assert not str(reloaded.get("texBinDir", "")).startswith(r"\\?\\")


def test_health_ml_pack_granular_schema(client: TestClient, auth_headers: dict[str, str]):
    """Verify GET /api/v1/health exposes granular mlPack fields and supports ?fresh=1."""
    r = client.get("/api/v1/health?fresh=1", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    ml = body["mlPack"]
    for key in (
        "installed",
        "healthy",
        "ready",
        "gpuAvailable",
        "gpuName",
        "vramMb",
        "torchInstalled",
        "torchVersion",
        "cudaAvailable",
        "torchCudaReady",
        "recognisersReady",
        "modelsInstalled",
        "sdtCodeReady",
        "sdtWeightsReady",
        "sdtContentReady",
        "missingPackages",
        "missingCheckpoints",
        "missingMlFiles",
        "reason",
    ):
        assert key in ml, f"Missing key {key} in health.mlPack"
    assert isinstance(ml["missingPackages"], list)
    assert isinstance(ml["missingCheckpoints"], list)
    assert isinstance(ml["reason"], str) and len(ml["reason"]) > 0


def test_resolve_cuda_wheel_urls_selects_matched_pair_never_cpu(monkeypatch):
    """Verify wheel resolver picks matched (torch+cu, torchvision+cu) pair and honors driver CUDA version."""
    aliyun_cu128 = (
        '<a href="torch-2.9.1&#43;cu128-cp312-cp312-win_amd64.whl">torch</a>'
        '<a href="torchvision-0.24.1&#43;cu128-cp312-cp312-win_amd64.whl">tv-match</a>'
        '<a href="torchvision-0.26.0&#43;cu128-cp312-cp312-win_amd64.whl">tv-newer-mismatch</a>'
    )
    aliyun_cu124 = (
        '<a href="torch-2.6.0&#43;cu124-cp312-cp312-win_amd64.whl">torch</a>'
        '<a href="torchvision-0.21.0&#43;cu124-cp312-cp312-win_amd64.whl">tv</a>'
    )

    def _fake_fetch(url: str, timeout: int = 15, retries: int = 2) -> str:
        if "cu128" in url:
            return aliyun_cu128
        if "cu124" in url:
            return aliyun_cu124
        raise RuntimeError("404")

    monkeypatch.setattr("holograph_studio_server.assets._fetch_text_with_retry", _fake_fetch)
    monkeypatch.setattr("holograph_studio_server.assets._wheel_platform_tag", lambda: ("cp312", "win_amd64"))

    jm = JobManager()
    job = jm.create("ml_install")

    # Modern driver (CUDA 13.4) -> selects matched 2.9.1+cu128 + 0.24.1+cu128 (NOT mismatched 0.26.0!)
    t_url, tv_url, tag = _resolve_cuda_wheel_urls({"driverCudaVersion": "13.4"}, mirror="cn", jobs=jm, job=job)
    assert "torch-2.9.1+cu128" in t_url
    assert "torchvision-0.24.1+cu128" in tv_url
    assert "+cu128" in tag

    # Older driver (CUDA 12.5) -> prefers matched 2.6.0+cu124 + 0.21.0+cu124
    t_url2, tv_url2, tag2 = _resolve_cuda_wheel_urls({"driverCudaVersion": "12.5"}, mirror="cn", jobs=jm, job=job)
    assert "torch-2.6.0+cu124" in t_url2
    assert "torchvision-0.21.0+cu124" in tv_url2
    assert "+cu124" in tag2


def test_purge_stale_ml_packages_keeps_pillow_heif_removes_cpu_torch_and_numpy(tmp_path: Path):
    sp = tmp_path / "site-packages"
    sp.mkdir()
    for name in (
        "torch",
        "torch-2.15.0.dist-info",
        "torchvision",
        "numpy",
        "numpy-2.5.5.dist-info",
        "PIL",
        "pillow-13.0.0.dist-info",
        "pillow_heif",
        "pillow_heif-1.9.0.dist-info",
        "easydict",
    ):
        (sp / name).mkdir()

    jm = JobManager()
    job = jm.create("ml_install")
    _purge_stale_ml_packages(sp, jm, job)

    remaining = {p.name for p in sp.iterdir()}
    assert remaining == {"pillow_heif", "pillow_heif-1.9.0.dist-info", "easydict"}


def test_remote_zip_range_extraction_reads_only_requested_member(tmp_path: Path):
    """Verify _extract_single_member_from_remote_zip pulls Chinese_content.pkl via HTTP 206 Range cleanly."""
    zbuf = io.BytesIO()
    sample_content = {ch: [i] for i, ch in enumerate("永我的是你们国说道题解得数想写")}
    with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("home/mdisk/daigang/StyleWriting/data/CASIA_CHINESE/other_big.bin", b"\x00" * (256 * 1024))
        zf.writestr("home/mdisk/daigang/StyleWriting/data/CASIA_CHINESE/Chinese_content.pkl", pickle.dumps(sample_content))
    zip_bytes = zbuf.getvalue()

    class RangeHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                s_str, e_str = rng[6:].split("-", 1)
                start = int(s_str)
                end = int(e_str) if e_str else len(zip_bytes) - 1
                end = min(end, len(zip_bytes) - 1)
                chunk = zip_bytes[start : end + 1]
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(zip_bytes)}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
            else:
                self.send_response(200)
                self.send_header("Content-Length", str(len(zip_bytes)))
                self.end_headers()
                self.wfile.write(zip_bytes)

        def log_message(self, *args):
            pass

    srv = socketserver.TCPServer(("127.0.0.1", 0), RangeHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        jm = JobManager()
        job = jm.create("ml_install")
        dst = tmp_path / "CASIA_CHINESE" / "Chinese_content.pkl"
        _extract_single_member_from_remote_zip(
            f"http://127.0.0.1:{port}/CASIA_CHINESE.zip",
            "/Chinese_content.pkl",
            dst,
            jm,
            job,
            label="test-range",
        )
        assert dst.is_file()
        loaded = pickle.loads(dst.read_bytes())
        assert loaded == sample_content
    finally:
        srv.shutdown()
        srv.server_close()


def test_training_log_progress_parser():
    jm = JobManager()
    job = jm.create("profile_build", total_steps=3)
    _update_progress_from_training_log(jm, job, "[kit] ...", stage="prepare", base_progress=0.1, end_progress=0.8)
    assert 0.35 < job.progress < 0.50

    _update_progress_from_training_log(
        jm,
        job,
        "step 750 train 0.812 test 0.905",
        stage="prepare",
        base_progress=0.1,
        end_progress=0.8,
        total_finetune_steps=1500,
    )
    assert "750/1500" in job.stage_label
    assert job.progress > 0.50

    _update_progress_from_training_log(jm, job, "round 3: median rel err 0.120", stage="calibrate", base_progress=0.8, end_progress=0.98)
    assert "3/6" in job.stage_label
    assert job.progress > 0.85

    _update_progress_from_training_log(jm, job, "pregen progress: 250/500 (cached 250)", stage="pregen", base_progress=0.05, end_progress=0.98)
    assert "250/500" in job.stage_label


def test_ml_pack_status_and_invalid_action(client: TestClient, auth_headers: dict[str, str]):
    r_st = client.post("/api/v1/assets/ml-pack", headers=auth_headers, json={"action": "status"})
    assert r_st.status_code == 200
    assert "assets" in r_st.json()
    assert "gpu" in r_st.json()

    r_bad = client.post("/api/v1/assets/ml-pack", headers=auth_headers, json={"action": "unknown_action"})
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["code"] == "INVALID_REQUEST"


def test_p11_read_pdf_resolves_vendor_blank_sheet_from_arbitrary_cwd(tmp_path: Path, monkeypatch):
    """Patch 12 must allow p11.read.read_pdf to locate official blank PDFs when cwd is HolographData."""
    from holograph_studio_server.config import StudioConfig
    from holograph_studio_server.runtime_shim import apply_upstream_shims
    import p11.paper as p11_paper
    import p11.read as p11_read

    cfg = StudioConfig.load(data_root=tmp_path / "empty_data_root")
    apply_upstream_shims(cfg)
    assert Path(p11_paper.OUT).is_dir()
    blank_short = cfg.vendor_dir / "glyphsheet" / "p11" / p11_paper.PDF_NAME["short_zh"]
    assert blank_short.is_file()

    # Run read_pdf against the blank PDF from a clean temp cwd that has NO glyphsheet/ directory
    monkeypatch.chdir(cfg.data_root)
    sheet, docs, extra = p11_read.read_pdf(str(blank_short), "short_zh")
    assert sheet == "short_zh"
    assert extra["pages"] == [1]
    assert extra["strokes"] == 0
    assert docs == {}


def test_lightweight_ml_pkgs_includes_six_and_excludes_core_stack():
    """LIGHTWEIGHT_ML_PKGS must include six (needed by dailenson/SDT) and never shadow bundled numpy/PIL."""
    from holograph_studio_server.assets import LIGHTWEIGHT_ML_PKGS

    low = {p.lower() for p in LIGHTWEIGHT_ML_PKGS}
    assert "six" in low
    assert "easydict" in low
    assert "einops" in low
    assert "pyyaml" in low
    assert "lmdb" in low
    assert "numpy" not in low
    assert "pillow" not in low
