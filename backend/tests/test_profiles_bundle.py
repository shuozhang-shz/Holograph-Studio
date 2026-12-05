"""Tests for personal hand profile CRUD and .holograph-hand export/import round-trip & security."""

from __future__ import annotations

import json
import pickle
import zipfile
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from holograph_studio_server.config import StudioConfig
from conftest import make_synthetic_profile


def test_holograph_hand_export_import_roundtrip_and_privacy(
    client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig, tmp_path: Path
):
    make_synthetic_profile(studio_config.data_root, "alice", with_private_raw=True, with_finetuned=True)

    # 1. Export without fine-tuned weights (default Win -> Mac CPU transfer mode)
    bundle_out = tmp_path / "alice_portable.holograph-hand"
    exp = client.post(
        "/api/v1/profiles/alice/export",
        headers=auth_headers,
        json={"targetPath": str(bundle_out), "includeFinetunedModel": False},
    )
    assert exp.status_code == 200
    assert bundle_out.is_file()
    manifest = exp.json()["manifest"]
    assert manifest["format"] == "holograph-hand"
    assert manifest["schemaVersion"] == 1
    assert manifest["includesFinetunedModel"] is False
    assert manifest["runtime"]["pickleProtocol"] == 4

    # Verify privacy scrubbing inside ZIP archive
    with zipfile.ZipFile(bundle_out, "r") as zf:
        members = set(zf.namelist())
        assert {"manifest.json", "kit.pkl", "gen.pkl", "calib.json", "targets.json", "sheet_profile.json"} <= members
        assert "sdt_ft.pt" not in members
        assert "pages.pkl" not in members
        assert "chars.pkl" not in members
        assert "source.txt" not in members

        # Ensure absolute local paths were stripped from kit.pkl
        scrubbed_kit = pickle.loads(zf.read("kit.pkl"))
        assert scrubbed_kit["files"] == []
        assert "export" not in scrubbed_kit["sheet"]

    # 2. Export WITH fine-tuned model (Win -> Win GPU transfer mode)
    bundle_gpu = tmp_path / "alice_gpu.holograph-hand"
    exp_gpu = client.post(
        "/api/v1/profiles/alice/export",
        headers=auth_headers,
        json={"targetPath": str(bundle_gpu), "includeFinetunedModel": True},
    )
    assert exp_gpu.status_code == 200
    assert exp_gpu.json()["manifest"]["includesFinetunedModel"] is True
    with zipfile.ZipFile(bundle_gpu, "r") as zf:
        assert "sdt_ft.pt" in zf.namelist()

    # 3. Conflict check when importing over existing name without overwrite
    imp_conflict = client.post(
        "/api/v1/profiles/import",
        headers=auth_headers,
        json={"bundlePath": str(bundle_out), "overwrite": False},
    )
    assert imp_conflict.status_code == 409
    assert imp_conflict.json()["error"]["code"] == "PROFILE_EXISTS"

    # 4. Import under a new name (simulating macOS target machine)
    imp_ok = client.post(
        "/api/v1/profiles/import",
        headers=auth_headers,
        json={"bundlePath": str(bundle_out), "targetName": "alice_mac"},
    )
    assert imp_ok.status_code == 200
    prof = imp_ok.json()["profile"]
    assert prof["name"] == "alice_mac"
    assert prof["source"] == "imported"
    assert prof["calibrated"] is True
    assert prof["ownCjkCount"] == 2
    assert prof["generatedCjkCount"] == 3

    # Verify NumPy arrays survived round-trip identically
    with open(studio_config.data_root / "data" / "p3" / "alice" / "gen.pkl", "rb") as f1, open(
        studio_config.data_root / "data" / "p3" / "alice_mac" / "gen.pkl", "rb"
    ) as f2:
        g1, g2 = pickle.load(f1), pickle.load(f2)
    assert np.allclose(g1["cjk"]["力"][0][0], g2["cjk"]["力"][0][0])

    # 5. Multipart upload import
    with open(bundle_out, "rb") as bf:
        imp_up = client.post(
            "/api/v1/profiles/import",
            headers=auth_headers,
            files={"file": ("alice.holograph-hand", bf, "application/octet-stream")},
            data={"targetName": "alice_uploaded"},
        )
    assert imp_up.status_code == 200
    assert imp_up.json()["profile"]["name"] == "alice_uploaded"


def test_holograph_hand_import_rejects_tampered_and_traversal_bundles(
    client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig, tmp_path: Path
):
    make_synthetic_profile(studio_config.data_root, "valid_src")
    good = tmp_path / "good.holograph-hand"
    client.post("/api/v1/profiles/valid_src/export", headers=auth_headers, json={"targetPath": str(good)})

    # Path traversal archive
    bad_trav = tmp_path / "traversal.holograph-hand"
    with zipfile.ZipFile(bad_trav, "w") as zf:
        zf.writestr("../escape.txt", "boom")
    r_trav = client.post("/api/v1/profiles/import", headers=auth_headers, json={"bundlePath": str(bad_trav)})
    assert r_trav.status_code == 400
    assert r_trav.json()["error"]["code"] == "PROFILE_INVALID_BUNDLE"

    # Tampered SHA-256 archive
    bad_sha = tmp_path / "tampered.holograph-hand"
    with zipfile.ZipFile(good, "r") as zin, zipfile.ZipFile(bad_sha, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "calib.json":
                data = b'{"pen_px": 999.0}'
            zout.writestr(item.filename, data)
    r_sha = client.post(
        "/api/v1/profiles/import",
        headers=auth_headers,
        json={"bundlePath": str(bad_sha), "targetName": "tampered_hand"},
    )
    assert r_sha.status_code == 400
    assert r_sha.json()["error"]["code"] == "PROFILE_INVALID_BUNDLE"


def test_profile_rename_delete_and_preset_protection(
    client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig
):
    make_synthetic_profile(studio_config.data_root, "old_name")

    ren = client.patch("/api/v1/profiles/old_name", headers=auth_headers, json={"newName": "new_name"})
    assert ren.status_code == 200
    assert ren.json()["profile"]["name"] == "new_name"
    assert not (studio_config.data_root / "data" / "p3" / "old_name").exists()
    assert (studio_config.data_root / "data" / "p3" / "new_name").is_dir()

    # Cannot delete preset_* names
    bad_del = client.delete("/api/v1/profiles/preset_neat", headers=auth_headers)
    assert bad_del.status_code == 400

    ok_del = client.delete("/api/v1/profiles/new_name", headers=auth_headers)
    assert ok_del.status_code == 200
    assert ok_del.json()["deleted"] is True
    assert not (studio_config.data_root / "data" / "p3" / "new_name").exists()
