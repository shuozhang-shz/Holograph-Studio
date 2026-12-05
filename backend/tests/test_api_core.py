"""Tests for auth, CORS, health, catalogs, settings, sheet generation, and API error handling."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from holograph_studio_server.config import StudioConfig
from conftest import TEST_TOKEN, make_synthetic_profile


def test_auth_enforcement_and_cors(client: TestClient, auth_headers: dict[str, str]):
    # Missing token -> 401
    r = client.get("/api/v1/health")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"

    # Wrong token -> 401
    r_bad = client.get("/api/v1/health", headers={"Authorization": "Bearer wrong-token"})
    assert r_bad.status_code == 401

    # Valid Bearer, X-Holograph-Token, and query token -> 200
    assert client.get("/api/v1/health", headers=auth_headers).status_code == 200
    assert client.get("/api/v1/health", headers={"X-Holograph-Token": TEST_TOKEN}).status_code == 200
    assert client.get(f"/api/v1/health?token={TEST_TOKEN}").status_code == 200

    # CORS preflight for Vite & Tauri origins
    for origin in ("http://localhost:5173", "tauri://localhost", "http://tauri.localhost"):
        pref = client.options(
            "/api/v1/health",
            headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
        )
        assert pref.status_code == 200
        assert pref.headers.get("access-control-allow-origin") == origin

    evil = client.options(
        "/api/v1/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert evil.headers.get("access-control-allow-origin") != "https://evil.example"


def test_health_and_catalog_endpoints(client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig):
    make_synthetic_profile(studio_config.data_root, "myhand")

    h = client.get("/api/v1/health", headers=auth_headers).json()
    assert h["status"] == "ok"
    assert h["apiVersion"] == "v1"
    assert h["pandoc"]["available"] is True
    assert h["sidecar"]["healthy"] is True
    assert h["presetPack"]["presetsTotal"] == 15

    hands = client.get("/api/v1/hands", headers=auth_headers).json()
    assert len(hands["presets"]) == 15
    assert {p["slug"] for p in hands["presets"]} >= {"neatest", "neat", "hurried", "cursive", "small", "big"}
    assert [p["name"] for p in hands["profiles"]] == ["myhand"]

    papers_res = client.get("/api/v1/papers", headers=auth_headers).json()
    papers = papers_res["papers"]
    assert len(papers) == 27
    dark = {p["id"]: p["screenOnly"] for p in papers if p["id"].startswith("dark_")}
    assert dark == {"dark_ruled": True, "dark_dots": True}
    assert papers_res["aliases"]["grid5"] == "grid5_blue"

    pens_res = client.get("/api/v1/pens", headers=auth_headers).json()
    assert [p["id"] for p in pens_res["pens"]] == ["gel", "ballpoint", "fountain", "pencil"]
    assert len(pens_res["inks"]) == 7
    assert len(pens_res["looks"]) == 5

    tpls = client.get("/api/v1/templates", headers=auth_headers).json()["templates"]
    ids = {t["id"] for t in tpls}
    assert "continuum_mechanics_zh" in ids
    assert "prob_zh" in ids
    assert "physics_fig_zh" in ids

    lic = client.get("/api/v1/licenses", headers=auth_headers).json()
    lic_names = " ".join(c["license"] for c in lic["components"])
    assert "MIT" in lic_names
    assert "CC BY-NC-SA 4.0" in lic_names
    assert "AGPL-3.0" in lic_names
    assert "holograph2026" in lic["citationBibtex"]


def test_sheets_generate_all_six_and_web_sheet(client: TestClient, auth_headers: dict[str, str], tmp_path: Path):
    out_dir = tmp_path / "exported_sheets"
    res = client.post(
        "/api/v1/sheets/generate",
        headers=auth_headers,
        json={"sheets": ["short_zh", "long_zh", "short_en", "long_en", "supp_zh", "supp_en"], "format": "both", "outDir": str(out_dir)},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["files"]) == 7  # 6 PDFs + 1 HTML
    for item in body["files"]:
        assert Path(item["path"]).is_file()
        assert Path(item["path"]).stat().st_size > 1000
    assert (out_dir / "说明.txt").is_file()

    web = client.get("/api/v1/sheets/web", headers=auth_headers)
    assert web.status_code == 200
    assert "holograph" in web.text.lower()


def test_settings_paths_update_and_cache_clear(client: TestClient, auth_headers: dict[str, str], tmp_path: Path):
    new_out = tmp_path / "custom_out"
    new_cache = tmp_path / "custom_cache"
    put = client.put(
        "/api/v1/settings/paths",
        headers=auth_headers,
        json={"outputDir": str(new_out), "cacheDir": str(new_cache)},
    )
    assert put.status_code == 200
    assert Path(put.json()["outputDir"]).resolve() == new_out.resolve()
    assert Path(put.json()["cacheDir"]).resolve() == new_cache.resolve()

    # Seed cache files and clear them
    (new_cache / "texmath_cache.pkl").write_bytes(b"cache")
    (new_cache / "fig_cache.pkl").write_bytes(b"cache")
    clr = client.post("/api/v1/cache/clear", headers=auth_headers, json={"targets": ["texmath", "figures", "renders"]})
    assert clr.status_code == 200
    assert set(clr.json()["cleared"]) >= {"texmath", "figures"}
    assert not (new_cache / "texmath_cache.pkl").exists()


def test_config_honors_tauri_directory_env_vars(tmp_path: Path, monkeypatch):
    root = tmp_path / "root"
    models = tmp_path / "env_models"
    cache = tmp_path / "env_cache"
    out = tmp_path / "env_out"
    mlext = tmp_path / "env_mlext"
    monkeypatch.setenv("HOLOGRAPH_DATA_ROOT", str(root))
    monkeypatch.setenv("HOLOGRAPH_MODELS_DIR", str(models))
    monkeypatch.setenv("HOLOGRAPH_CACHE_DIR", str(cache))
    monkeypatch.setenv("HOLOGRAPH_OUTPUT_DIR", str(out))
    monkeypatch.setenv("HOLOGRAPH_ML_EXT_DIR", str(mlext))
    cfg = StudioConfig.load()
    assert cfg.models_dir == models.resolve()
    assert cfg.cache_dir == cache.resolve()
    assert cfg.output_dir == out.resolve()
    assert cfg.ml_ext_dir == mlext.resolve()


def test_render_and_profile_error_handling(client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig):
    # Unknown hand -> HAND_NOT_FOUND
    r1 = client.post(
        "/api/v1/render",
        headers=auth_headers,
        json={"content": "hello", "options": {"hand": "nonexistent_hand", "paper": "ruled_cream", "looks": ["pdf"]}},
    )
    assert r1.status_code == 400
    assert r1.json()["error"]["code"] == "HAND_NOT_FOUND"

    # Dark screen-only paper with physical-only look -> SCREEN_ONLY_CONFLICT
    make_synthetic_profile(studio_config.data_root, "alice")
    r2 = client.post(
        "/api/v1/render",
        headers=auth_headers,
        json={"content": "hello", "options": {"hand": "alice", "paper": "dark_ruled", "looks": ["photo"]}},
    )
    assert r2.status_code == 400
    assert r2.json()["error"]["code"] == "SCREEN_ONLY_CONFLICT"

    # Profile build without CUDA/ML pack -> clean actionable 400 error
    dummy_pdf = studio_config.data_root / "tmp" / "sample.pdf"
    dummy_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
    r3 = client.post(
        "/api/v1/profiles/build",
        headers=auth_headers,
        json={"name": "new_hand", "sourceType": "pdfs", "inputPaths": [str(dummy_pdf)], "mode": "fast"},
    )
    assert r3.status_code == 400
    assert r3.json()["error"]["code"] in ("CUDA_UNAVAILABLE", "ML_PACK_MISSING")

    # Nonexistent job -> 404
    r4 = client.get("/api/v1/jobs/job_does_not_exist", headers=auth_headers)
    assert r4.status_code == 404
    assert r4.json()["error"]["code"] == "JOB_NOT_FOUND"
