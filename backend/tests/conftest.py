"""Shared pytest fixtures for Holograph Studio backend tests."""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from holograph_studio_server.app import create_app
from holograph_studio_server.config import StudioConfig, detect_vendor_dir

TEST_TOKEN = "test-holograph-bearer-token-2026"


@pytest.fixture()
def studio_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> StudioConfig:
    data_root = tmp_path / "data_root"
    vendor_dir = detect_vendor_dir()
    monkeypatch.setenv("HOLOGRAPH_DATA_ROOT", str(data_root))
    monkeypatch.setenv("HOLOGRAPH_VENDOR_DIR", str(vendor_dir))
    cfg = StudioConfig.load(data_root=str(data_root), vendor_dir=str(vendor_dir))
    return cfg


@pytest.fixture()
def client(studio_config: StudioConfig) -> TestClient:
    app = create_app(studio_config, token=TEST_TOKEN)
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TEST_TOKEN}"}


def make_synthetic_profile(
    data_root: Path,
    name: str,
    *,
    with_private_raw: bool = True,
    with_finetuned: bool = True,
) -> Path:
    """Create a realistic synthetic personal hand profile directory on disk."""
    prof_dir = data_root / "data" / "p3" / name
    prof_dir.mkdir(parents=True, exist_ok=True)

    stroke = np.array([[0.0, 0.0], [10.0, 5.0], [20.0, 12.0]], dtype=np.float64)
    kit: dict[str, Any] = {
        "zh_style": np.full((15, 64, 64), 255, dtype=np.uint8),
        "kit_zh": [("永", [stroke]), ("学", [stroke])],
        "kit_digits": [("0", [stroke]), ("1", [stroke])],
        "kit_letters": [("a", [stroke]), ("x", [stroke])],
        "kit_ops": [("+", [stroke])],
        "kit_ops_latex": [("+", [stroke])],
        "style": {"rel_h_digit": 0.72, "slant_deg": 4.2},
        "paper": {"hc_over_spacing": 0.65, "bottom_above_rule": 0.08, "spacing_mm": 8.0, "start_offset_mm": 2.0, "hc_mm": 5.2},
        "files": [r"C:\Users\Alice\PrivateHomework\hw1.pdf"],
        "sheet": {"sheet": "short_zh", "how": "pdf", "export": r"E:\SecretLocalPath\export\alice"},
    }
    gen: dict[str, Any] = {
        "cjk": {"力": [[stroke]], "学": [[stroke]], "数": [[stroke]]},
        "en": {"a": [[stroke]], "b": [[stroke]], "0": [[stroke]]},
        "own_cjk": {"永": [[stroke]], "我": [[stroke]]},
        "own_warp": {"0": [[stroke]], "1": [[stroke]], "a": [[stroke]]},
        "ops_warp": {"+": [[stroke]], "=": [[stroke]]},
        "ops_latex": {"+": [[stroke]], "=": [[stroke]]},
        "words": {},
        "label_scale": {},
    }

    with open(prof_dir / "kit.pkl", "wb") as f:
        pickle.dump(kit, f, protocol=4)
    with open(prof_dir / "gen.pkl", "wb") as f:
        pickle.dump(gen, f, protocol=4)

    (prof_dir / "calib.json").write_text(json.dumps({"pen_px": 3.8, "irreg": {"size_sd": 0.1}}), encoding="utf-8")
    (prof_dir / "targets.json").write_text(json.dumps({"pen_px": 3.8, "rows": {"n_rows": 12}}), encoding="utf-8")
    (prof_dir / "sheet_profile.json").write_text(
        json.dumps({"sheet": "short_zh", "how": "pdf", "mode": "fast"}), encoding="utf-8"
    )

    if with_finetuned:
        (prof_dir / "sdt_ft.pt").write_bytes(b"FAKE_TORCH_WEIGHTS_HEADER_123456")

    if with_private_raw:
        (prof_dir / "pages.pkl").write_bytes(b"RAW_HOMEWORK_PAGES")
        (prof_dir / "chars.pkl").write_bytes(b"RAW_CHARS")
        (prof_dir / "source.txt").write_text(r"E:\Private\MyHomeworkPDFs", encoding="utf-8")

    return prof_dir
