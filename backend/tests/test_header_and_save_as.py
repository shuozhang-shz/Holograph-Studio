"""Tests for Page-1 flexible header positioning (left/center/right/custom) and Word-style Save As export."""

from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import TEST_TOKEN, make_synthetic_profile
from holograph_studio_server.app import create_app
from holograph_studio_server.config import StudioConfig
from holograph_studio_server.jobs import JobManager
from holograph_studio_server.runtime_shim import apply_upstream_shims, discover_texbin, set_active_header_layout


def test_header_request_validation(client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig):
    make_synthetic_profile(studio_config.data_root, "alice")

    # Invalid headerAlign -> 400 INVALID_REQUEST
    r1 = client.post(
        "/api/v1/render",
        headers=auth_headers,
        json={
            "content": "hello",
            "options": {"hand": "alice", "paper": "ruled_cream", "looks": ["pdf"], "header": "张三", "headerAlign": "top"},
        },
    )
    assert r1.status_code == 400
    assert r1.json()["error"]["code"] == "INVALID_REQUEST"

    # Out-of-range headerPos -> 400 INVALID_REQUEST
    for bad_pos in ({"x": 1.2, "y": 0.1}, {"x": -0.05, "y": 0.1}, {"x": 0.5}, {"x": "bad", "y": 0.2}):
        r_bad = client.post(
            "/api/v1/render",
            headers=auth_headers,
            json={
                "content": "hello",
                "options": {
                    "hand": "alice",
                    "paper": "ruled_cream",
                    "looks": ["pdf"],
                    "header": "张三",
                    "headerAlign": "custom",
                    "headerPos": bad_pos,
                },
            },
        )
        assert r_bad.status_code == 400, f"Expected 400 for {bad_pos}"
        assert r_bad.json()["error"]["code"] == "INVALID_REQUEST"


def test_header_positioning_unit_left_center_right_custom_and_clamping(studio_config: StudioConfig):
    """Verify patched Doc.header places left/center/right/custom accurately, clamps margins, and handles 2-col & form papers."""
    apply_upstream_shims(studio_config)
    import p3.write as p3_write

    class FakePen:
        def __init__(self) -> None:
            self.ink = np.zeros((16, 16), dtype=np.uint8)
            self.log: list = []
            self.rng = np.random.default_rng(7)

    class FakePage:
        def __init__(self, *, fields=None) -> None:
            self.paper = {
                "columns_mm": [(7.06, 99.84), (110.8, 203.2)],
                **({"fields": fields} if fields else {}),
            }
            self.x0 = 120.0
            self.right = 1150.0  # column 0 right on 2-col paper
            self.cols = [(84.0, 1160.0), (1308.0, 2380.0)]
            self.col = 0
            self.y = 220.0
            self.y_top = 220.0
            self.em = 60.0
            self.line_id = 0
            self.glyphs: list[dict] = []
            self.boxes: list[dict] = []
            self.images: list = []
            self.deep = None
            self.pen = FakePen()
            self.rng = random.Random(42)

        def write(self, text: str, x: float, baseline: float, em: float, drift: bool = True) -> float:
            self.line_id += 1
            cur_x = float(x)
            for ch in text:
                if ch == " ":
                    cur_x += 0.35 * em
                    continue
                w_ch = 0.9 * em
                pts = np.array(
                    [[cur_x, baseline - 0.8 * em], [cur_x + w_ch, baseline - 0.8 * em], [cur_x + w_ch, baseline + 0.1 * em], [cur_x, baseline + 0.1 * em]],
                    dtype=np.float64,
                )
                self.glyphs.append({"ch": ch, "kind": "cjk", "origin": "test", "strokes": [pts], "line": self.line_id})
                cur_x += w_ch + 0.12 * em
            return cur_x - float(x)

        def line(self, text: str, indent: float) -> None:
            self.write(text, self.x0 + indent * self.em, self.y + 0.85 * self.em, self.em)
            self.y += 1.35 * self.em

    class FakeDoc(p3_write.Doc):
        def __init__(self, *, fields=None) -> None:
            self.W = 2480
            self.H = 3507
            self.mm = 300.0 / 25.4
            self.seed = 1
            self.pages = [FakePage(fields=fields)]
            self.cur = self.pages[0]

        def _right(self, p) -> float:
            return 2360.0

    def _run_case(align: str, pos=None, *, fields=None):
        doc = FakeDoc(fields=fields)
        set_active_header_layout(align, pos)
        try:
            doc.header("张三 2023010101")
        finally:
            set_active_header_layout("right", None)
        return doc, doc._studio_header_meta

    try:
        doc_l, meta_l = _run_case("left")
        doc_c, meta_c = _run_case("center")
        doc_r, meta_r = _run_case("right")
        doc_custom, meta_custom = _run_case("custom", {"x": 0.25, "y": 0.18})
        doc_tl, meta_tl = _run_case("custom", {"x": 0.0, "y": 0.0})
        doc_br, meta_br = _run_case("custom", {"x": 1.0, "y": 1.0})

        assert meta_l["headerAlign"] == "left"
        assert meta_c["headerAlign"] == "center"
        assert meta_r["headerAlign"] == "right"
        assert meta_custom["headerAlign"] == "custom"

        # Strict left < center < right ordering across full page width
        assert meta_l["headerBox"]["cx"] < meta_c["headerBox"]["cx"] < meta_r["headerBox"]["cx"]
        assert abs(meta_l["headerBox"]["x"] - (120.0 / 2480.0)) < 0.005
        assert abs(meta_c["headerBox"]["cx"] - 0.5) < 0.01
        assert meta_r["headerBox"]["x"] + meta_r["headerBox"]["w"] <= 2360.0 / 2480.0 + 0.005
        assert meta_r["headerBox"]["cx"] > 0.70

        # Two-column top clearance updated for left/center/right so column 2 never overlaps header
        assert doc_r.cur.y_top > 220.0
        assert doc_c.cur.y_top > 220.0

        # Custom 2D placement lands accurately at (0.25, 0.18) and floats without pushing body cursor down
        assert abs(meta_custom["headerBox"]["cx"] - 0.25) < 0.002
        assert abs(meta_custom["headerBox"]["cy"] - 0.18) < 0.002
        assert abs(meta_custom["headerPos"]["x"] - 0.25) < 0.002
        assert abs(meta_custom["headerPos"]["y"] - 0.18) < 0.002
        assert doc_custom.cur.y == 220.0

        # Extreme corners (0,0) and (1,1) clamp cleanly inside safe margins (2.5% X, 1.8% Y)
        assert meta_tl["headerBox"]["x"] >= 0.024
        assert meta_tl["headerBox"]["y"] >= 0.017
        assert meta_br["headerBox"]["x"] + meta_br["headerBox"]["w"] <= 0.976
        assert meta_br["headerBox"]["y"] + meta_br["headerBox"]["h"] <= 0.983

        # headerAnchors ordering
        anc = meta_r["headerAnchors"]
        assert anc["left"]["x"] < anc["center"]["x"] < anc["right"]["x"]

        # Form-field paper: align="right" preserves upstream printed fields, align="custom" overrides explicitly
        _df, meta_fields_default = _run_case("right", fields=[(24.0, 14.0), (80.0, 14.0)])
        assert meta_fields_default["headerUsedFormFields"] is True
        _dfc, meta_fields_custom = _run_case("custom", {"x": 0.30, "y": 0.22}, fields=[(24.0, 14.0), (80.0, 14.0)])
        assert meta_fields_custom["headerUsedFormFields"] is False
        assert abs(meta_fields_custom["headerBox"]["cx"] - 0.30) < 0.002
        assert abs(meta_fields_custom["headerBox"]["cy"] - 0.22) < 0.002
    finally:
        set_active_header_layout("right", None)


def test_real_tinytex_render_header_moves_across_positions(tmp_path: Path):
    """End-to-end real TinyTeX + Holograph render verifying Page-1 header ink actually moves across left/center/right/custom."""
    real_data_root = Path(r"E:\Holograph\HolographData")
    if not (real_data_root / "data" / "p3" / "preset_neat" / "gen.pkl").is_file():
        pytest.skip("Real preset pack not installed at E:\\Holograph\\HolographData")

    cfg = StudioConfig.load(
        data_root=real_data_root,
        config_file=tmp_path / "studio-config.json",
    )
    cfg.cache_dir = tmp_path / "cache"
    cfg.output_dir = tmp_path / "exports"
    cfg.ensure_directories()
    if not discover_texbin(cfg):
        pytest.skip("Local TinyTeX not installed")

    app = create_app(cfg, token=TEST_TOKEN)
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}

    with TestClient(app) as c:
        results = {}
        for key, extra_opts in (
            ("left", {"headerAlign": "left"}),
            ("center", {"headerAlign": "center"}),
            ("right", {"headerAlign": "right"}),
            ("custom", {"headerAlign": "custom", "headerPos": {"x": 0.25, "y": 0.18}}),
        ):
            r = c.post(
                "/api/v1/render",
                headers=headers,
                json={
                    "sync": True,
                    "content": "# 测试\n\n已知 $F = ma$。",
                    "format": "markdown",
                    "filename": f"hdr_{key}.md",
                    "options": {
                        "hand": "preset:neat",
                        "paper": "ruled_cream",
                        "looks": ["pdf", "ipad"],
                        "pages": 1,
                        "seed": 7,
                        "header": "张三 2023010101",
                        **extra_opts,
                    },
                },
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["headerBox"] is not None
            assert body["headerAnchors"] is not None
            results[key] = body

            # Verify dark ink pixels actually exist inside the reported headerBox on Page 1 iPad PNG!
            png_res = c.get(f"/api/v1/render/{body['jobId']}/pages/1/ipad", headers=headers)
            assert png_res.status_code == 200
            img_path = tmp_path / f"page1_{key}.png"
            img_path.write_bytes(png_res.content)
            arr = np.asarray(Image.open(img_path).convert("L"))
            H_px, W_px = arr.shape
            hb = body["headerBox"]
            x0 = max(0, int(hb["x"] * W_px))
            y0 = max(0, int(hb["y"] * H_px))
            x1 = min(W_px, int((hb["x"] + hb["w"]) * W_px) + 1)
            y1 = min(H_px, int((hb["y"] + hb["h"]) * H_px) + 1)
            crop = arr[y0:y1, x0:x1]
            dark_pixels = int((crop < 120).sum())
            assert dark_pixels > 400, f"Expected real handwritten header ink inside headerBox for {key}, got {dark_pixels} dark px"

        # Verify actual rendered ink bounding box coordinates moved cleanly
        cx_l = results["left"]["headerBox"]["cx"]
        cx_c = results["center"]["headerBox"]["cx"]
        cx_r = results["right"]["headerBox"]["cx"]
        cx_custom = results["custom"]["headerBox"]["cx"]
        cy_custom = results["custom"]["headerBox"]["cy"]

        assert cx_l < 0.30
        assert abs(cx_c - 0.50) < 0.03
        assert cx_r > 0.70
        assert cx_l < cx_c < cx_r
        assert abs(cx_custom - 0.25) < 0.015
        assert abs(cy_custom - 0.18) < 0.015

        # Also verify photo look accepts custom header positioning cleanly
        r_photo = c.post(
            "/api/v1/render",
            headers=headers,
            json={
                "sync": True,
                "content": "测试照片表头。",
                "format": "markdown",
                "filename": "hdr_photo.md",
                "options": {
                    "hand": "preset:neat",
                    "paper": "ruled_cream",
                    "looks": ["photo"],
                    "pages": 1,
                    "seed": 7,
                    "header": "张三 2023010101",
                    "headerAlign": "custom",
                    "headerPos": {"x": 0.25, "y": 0.18},
                },
            },
        )
        assert r_photo.status_code == 200, r_photo.text
        p_hb = r_photo.json()["headerBox"]
        assert abs(p_hb["cx"] - 0.25) < 0.015
        assert abs(p_hb["cy"] - 0.18) < 0.015


def _seed_fake_render_job(jobs: JobManager, cache_dir: Path, *, pages: int, looks: list[str]) -> str:
    job = jobs.create("render", total_steps=4)
    out_dir = cache_dir / job.job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_files: list[str] = []
    page_files: dict[int, dict] = {}
    pdf_file: str | None = None

    if "pdf" in looks:
        pdf_p = out_dir / "doc.pdf"
        pdf_p.write_bytes(b"%PDF-1.4\n%fake-pdf-content\n%%EOF\n")
        raw_files.append(str(pdf_p))
        pdf_file = pdf_p.name
        for pno in range(1, pages + 1):
            prev = out_dir / f"doc_{pno}_pdfpreview.png"
            Image.new("RGB", (64, 90), color=(250, 248, 240)).save(prev, format="PNG")
            page_files.setdefault(pno, {})["pdf"] = {"file": prev.name, "thumb": prev.name, "mimeType": "image/png"}

    for lk in looks:
        if lk == "pdf":
            continue
        ext = "png" if lk == "ipad" else "jpg"
        fmt = "PNG" if ext == "png" else "JPEG"
        for pno in range(1, pages + 1):
            fp = out_dir / f"doc_{pno}_{lk}.{ext}"
            Image.new("RGB", (64, 90), color=(240, 240, 240)).save(fp, format=fmt)
            raw_files.append(str(fp))
            page_files.setdefault(pno, {})[lk] = {
                "file": fp.name,
                "thumb": fp.name,
                "mimeType": "image/png" if ext == "png" else "image/jpeg",
            }

    jobs.mark_succeeded(
        job,
        {
            "jobId": job.job_id,
            "pageCount": pages,
            "looksRendered": looks,
            "_internal": {
                "outDir": str(out_dir),
                "pdfFile": pdf_file,
                "pageFiles": page_files,
                "rawFiles": raw_files,
            },
        },
    )
    return job.job_id


def test_save_as_export_single_pdf_single_image_multipage_and_all(
    client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig, tmp_path: Path
):
    jobs: JobManager = client.app.state.jobs

    # --- Job A: 1-page job with pdf + ipad + photo ---
    jid_1p = _seed_fake_render_job(jobs, studio_config.renders_cache_dir, pages=1, looks=["pdf", "ipad", "photo"])

    # 1. Single PDF Save As exact targetPath (creating nested parent dirs)
    pdf_target = tmp_path / "Homework" / "Week3" / "作业3_最终版.pdf"
    r_pdf = client.post(
        f"/api/v1/render/{jid_1p}/export",
        headers=auth_headers,
        json={"targetPath": str(pdf_target), "format": "pdf"},
    )
    assert r_pdf.status_code == 200, r_pdf.text
    b_pdf = r_pdf.json()
    assert b_pdf["files"] == [str(pdf_target.resolve())]
    assert b_pdf["primaryPath"] == str(pdf_target.resolve())
    assert b_pdf["savedDir"] == str(pdf_target.parent.resolve())
    assert b_pdf["count"] == 1
    assert pdf_target.read_bytes().startswith(b"%PDF-1.4")

    # Overwrite safely when targetPath already exists
    r_pdf2 = client.post(
        f"/api/v1/render/{jid_1p}/export",
        headers=auth_headers,
        json={"targetPath": str(pdf_target)},  # auto-inferred format="pdf" from suffix
    )
    assert r_pdf2.status_code == 200
    assert r_pdf2.json()["primaryPath"] == str(pdf_target.resolve())

    # 2. Single-page PNG Save As exact targetPath
    png_target = tmp_path / "SingleImg" / "第一页高清.png"
    r_png = client.post(
        f"/api/v1/render/{jid_1p}/export",
        headers=auth_headers,
        json={"targetPath": str(png_target), "format": "png"},
    )
    assert r_png.status_code == 200
    assert r_png.json()["files"] == [str(png_target.resolve())]
    with Image.open(png_target) as im:
        assert im.format == "PNG"

    # 3. Single-page JPG Save As exact targetPath
    jpg_target = tmp_path / "SingleImg" / "纸质照片.jpg"
    r_jpg = client.post(
        f"/api/v1/render/{jid_1p}/export",
        headers=auth_headers,
        json={"targetPath": str(jpg_target), "format": "jpg"},
    )
    assert r_jpg.status_code == 200
    assert r_jpg.json()["files"] == [str(jpg_target.resolve())]
    with Image.open(jpg_target) as im:
        assert im.format == "JPEG"

    # 4. All formats Save As targetPath -> <stem>.pdf + <stem>_p1.png + <stem>_photo_p1.jpg
    all_target = tmp_path / "AllBundle" / "连续介质作业.pdf"
    r_all = client.post(
        f"/api/v1/render/{jid_1p}/export",
        headers=auth_headers,
        json={"targetPath": str(all_target), "format": "all"},
    )
    assert r_all.status_code == 200
    b_all = r_all.json()
    assert b_all["count"] == 3
    names_all = {Path(p).name for p in b_all["files"]}
    assert names_all == {"连续介质作业.pdf", "连续介质作业_p1.png", "连续介质作业_photo_p1.jpg"}
    assert b_all["savedDir"] == str(all_target.parent.resolve())

    # --- Job B: 3-page job for multi-page Save As numbering ---
    jid_3p = _seed_fake_render_job(jobs, studio_config.renders_cache_dir, pages=3, looks=["pdf", "ipad", "photo"])

    mp_png = tmp_path / "MultiPng" / "实验报告.png"
    r_mp_png = client.post(
        f"/api/v1/render/{jid_3p}/export",
        headers=auth_headers,
        json={"targetPath": str(mp_png), "format": "png"},
    )
    assert r_mp_png.status_code == 200
    b_mp_png = r_mp_png.json()
    assert b_mp_png["count"] == 3
    assert [Path(p).name for p in b_mp_png["files"]] == ["实验报告_1.png", "实验报告_2.png", "实验报告_3.png"]
    assert Path(b_mp_png["primaryPath"]).name == "实验报告_1.png"

    mp_jpg = tmp_path / "MultiJpg" / "照片合集.jpg"
    r_mp_jpg = client.post(
        f"/api/v1/render/{jid_3p}/export",
        headers=auth_headers,
        json={"targetPath": str(mp_jpg), "format": "jpg"},
    )
    assert r_mp_jpg.status_code == 200
    assert [Path(p).name for p in r_mp_jpg.json()["files"]] == ["照片合集_1.jpg", "照片合集_2.jpg", "照片合集_3.jpg"]

    # --- Job C: PDF-only job ensures PNG & JPG exports write genuine image bytes (never raw PDF bytes) ---
    jid_pdf_only = _seed_fake_render_job(jobs, studio_config.renders_cache_dir, pages=1, looks=["pdf"])
    pdf_as_png = tmp_path / "Converted" / "from_pdf.png"
    r_conv_png = client.post(
        f"/api/v1/render/{jid_pdf_only}/export",
        headers=auth_headers,
        json={"targetPath": str(pdf_as_png), "format": "png"},
    )
    assert r_conv_png.status_code == 200
    with Image.open(pdf_as_png) as im:
        assert im.format == "PNG"

    pdf_as_jpg = tmp_path / "Converted" / "from_pdf.jpg"
    r_conv_jpg = client.post(
        f"/api/v1/render/{jid_pdf_only}/export",
        headers=auth_headers,
        json={"targetPath": str(pdf_as_jpg), "format": "jpg"},
    )
    assert r_conv_jpg.status_code == 200
    with Image.open(pdf_as_jpg) as im:
        assert im.format == "JPEG"

    # Explicitly requesting unrendered physical look "photo" returns 400 FORMAT_NOT_RENDERED
    r_missing = client.post(
        f"/api/v1/render/{jid_pdf_only}/export",
        headers=auth_headers,
        json={"targetPath": str(tmp_path / "Converted" / "nope.jpg"), "format": "jpg", "looks": ["photo"]},
    )
    assert r_missing.status_code == 400
    assert r_missing.json()["error"]["code"] == "FORMAT_NOT_RENDERED"

    # --- Backward compatibility: destDir + fileName and legacy destDir + stem ---
    legacy_dir = tmp_path / "LegacyDir"
    r_leg1 = client.post(
        f"/api/v1/render/{jid_1p}/export",
        headers=auth_headers,
        json={"destDir": str(legacy_dir), "fileName": "custom_fn.pdf"},
    )
    assert r_leg1.status_code == 200
    assert (legacy_dir / "custom_fn.pdf").is_file()

    r_leg2 = client.post(
        f"/api/v1/render/{jid_1p}/export",
        headers=auth_headers,
        json={"destDir": str(legacy_dir), "stem": "legacy_stem", "format": "pdf"},
    )
    assert r_leg2.status_code == 200
    assert (legacy_dir / "legacy_stem.pdf").is_file()
