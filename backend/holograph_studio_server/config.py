"""Configuration, custom storage directory management, and disk statistics."""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def clean_win_path(value: str | Path | None) -> str | None:
    """Strip Windows extended-length UNC prefix (\\\\?\\ or \\\\?\\UNC\\) which breaks kpathsea/TeX & tools."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if os.name == "nt":
        if s.startswith("\\\\?\\UNC\\"):
            s = "\\\\" + s[8:]
        elif s.startswith("\\\\?\\"):
            s = s[4:]
    return s


def _resolved_path(value: str | Path) -> Path:
    cleaned = clean_win_path(value) or str(value)
    p = Path(cleaned).expanduser().resolve()
    c2 = clean_win_path(str(p))
    return Path(c2) if c2 else p


def detect_repo_root() -> Path:
    """Locate the Holograph Studio workspace root relative to this package."""
    # backend/holograph_studio_server/config.py -> repo root is 3 parents up
    here = _resolved_path(__file__)
    for parent in (here.parents[2], here.parents[1], _resolved_path(Path.cwd())):
        if (parent / "vendor" / "holograph" / "holograph").is_dir():
            return parent
    return here.parents[2]


def detect_vendor_dir(explicit: str | None = None) -> Path:
    """Locate upstream vendor/holograph directory (read-only safe)."""
    candidates = [
        explicit,
        os.environ.get("HOLOGRAPH_VENDOR_DIR"),
        os.environ.get("HOLOGRAPH_HOME"),
        str(detect_repo_root() / "vendor" / "holograph"),
        str(_resolved_path(__file__).parents[2] / "vendor" / "holograph"),
    ]
    for c in candidates:
        cleaned = clean_win_path(c)
        if not cleaned:
            continue
        p = _resolved_path(cleaned)
        if (p / "p1").is_dir() and (p / "p3").is_dir():
            return p
    return _resolved_path(detect_repo_root() / "vendor" / "holograph")


def default_data_root() -> Path:
    """Choose a sensible writable default data root without touching Desktop."""
    env_root = clean_win_path(os.environ.get("HOLOGRAPH_DATA_ROOT"))
    if env_root:
        return _resolved_path(env_root)
    repo = detect_repo_root()
    if (repo / "vendor" / "holograph").is_dir():
        return _resolved_path(repo / "data_root")
    if sys.platform == "darwin":
        return _resolved_path(Path.home() / "Library" / "Application Support" / "HolographStudio" / "data")
    local_app = clean_win_path(os.environ.get("LOCALAPPDATA"))
    if local_app:
        return _resolved_path(Path(local_app) / "HolographStudio" / "data")
    return _resolved_path(Path.home() / ".local" / "share" / "holograph-studio")


@dataclass
class StudioConfig:
    data_root: Path
    vendor_dir: Path
    models_dir: Path
    cache_dir: Path
    output_dir: Path
    config_file: Path
    ml_ext_dir: Path | None = None
    tex_bin_dir: str | None = None
    pandoc_bin: str | None = None
    textures_dir: str | None = None

    def __post_init__(self) -> None:
        if self.ml_ext_dir is None:
            self.ml_ext_dir = self.data_root / "ml-ext"

    @classmethod
    def load(
        cls,
        *,
        data_root: str | None = None,
        vendor_dir: str | None = None,
        config_file: str | None = None,
    ) -> "StudioConfig":
        vdir = detect_vendor_dir(vendor_dir)
        droot = _resolved_path(data_root) if clean_win_path(data_root) else default_data_root()
        cfile = (
            _resolved_path(config_file)
            if clean_win_path(config_file)
            else _resolved_path(os.environ.get("HOLOGRAPH_STUDIO_CONFIG", str(droot / "studio-config.json")))
        )

        saved: dict[str, Any] = {}
        had_unc_prefix = False
        if cfile.is_file():
            try:
                raw_txt = cfile.read_text(encoding="utf-8")
                had_unc_prefix = "\\\\?\\" in raw_txt
                saved = json.loads(raw_txt)
            except Exception:
                saved = {}

        if not clean_win_path(data_root) and not clean_win_path(os.environ.get("HOLOGRAPH_DATA_ROOT")) and clean_win_path(saved.get("dataRoot")):
            droot = _resolved_path(saved["dataRoot"])

        saved_matches_root = (
            not clean_win_path(saved.get("dataRoot")) or _resolved_path(saved["dataRoot"]) == droot
        )

        def _pick_dir(saved_key: str, env_key: str, default_sub: str) -> Path:
            if saved_matches_root and clean_win_path(saved.get(saved_key)):
                return _resolved_path(saved[saved_key])
            env_val = clean_win_path(os.environ.get(env_key))
            if env_val:
                return _resolved_path(env_val)
            return _resolved_path(droot / default_sub)

        models = _pick_dir("modelsDir", "HOLOGRAPH_MODELS_DIR", "models")
        cache = _pick_dir("cacheDir", "HOLOGRAPH_CACHE_DIR", "cache")
        output = _pick_dir("outputDir", "HOLOGRAPH_OUTPUT_DIR", "output")
        ml_ext = _pick_dir("mlExtDir", "HOLOGRAPH_ML_EXT_DIR", "ml-ext")

        cfg = cls(
            data_root=droot,
            vendor_dir=vdir,
            models_dir=models,
            cache_dir=cache,
            output_dir=output,
            config_file=cfile,
            ml_ext_dir=ml_ext,
            tex_bin_dir=clean_win_path(saved.get("texBinDir")) or clean_win_path(os.environ.get("FN_TEXBIN")),
            pandoc_bin=clean_win_path(saved.get("pandocBin")) or clean_win_path(os.environ.get("FN_PANDOC")),
            textures_dir=clean_win_path(saved.get("texturesDir")) or clean_win_path(os.environ.get("FN_TEXTURES")),
        )
        cfg.ensure_directories()
        if had_unc_prefix:
            try:
                cfg.save()
            except OSError:
                pass
        return cfg

    def ensure_directories(self) -> None:
        for rel in (
            self.data_root,
            self.data_root / "data",
            self.data_root / "data" / "p1",
            self.data_root / "data" / "p3",
            self.data_root / "data" / "p6",
            self.data_root / "data" / "p7",
            self.data_root / "data" / "p8",
            self.data_root / "data" / "p11" / "export",
            self.data_root / "runs" / "b2",
            self.data_root / "runs" / "p5",
            self.data_root / "tmp",
            self.data_root / "sheets",
            self.ml_ext_dir,
            self.models_dir,
            self.cache_dir,
            self.cache_dir / "renders",
            self.cache_dir / "uploads",
            self.cache_dir / "matplotlib",
            self.output_dir,
        ):
            if rel is not None:
                rel.mkdir(parents=True, exist_ok=True)

    @property
    def ml_site_packages(self) -> Path:
        assert self.ml_ext_dir is not None
        return self.ml_ext_dir / "site-packages"

    @property
    def sdt_dir(self) -> Path:
        env_sdt = os.environ.get("FN_SDT")
        if env_sdt and Path(env_sdt).is_dir():
            return Path(env_sdt).resolve()
        for cand in (
            self.ml_ext_dir / "sdt",
            self.models_dir / "sdt",
            self.data_root / "third_party" / "sdt",
            self.vendor_dir / "third_party" / "sdt",
        ):
            if cand.is_dir():
                return cand
        return self.ml_ext_dir / "sdt"

    @property
    def sdt_data_dir(self) -> Path:
        env_sd = os.environ.get("HOLOGRAPH_SDT_DATA")
        if env_sd and Path(env_sd).is_dir():
            return Path(env_sd).resolve()
        for cand in (
            self.data_root / "data" / "sdt",
            self.models_dir / "sdt_data",
            self.ml_ext_dir / "sdt_data",
        ):
            if cand.is_dir():
                return cand
        return self.data_root / "data" / "sdt"

    @property
    def renders_cache_dir(self) -> Path:
        return self.cache_dir / "renders"

    @property
    def uploads_cache_dir(self) -> Path:
        return self.cache_dir / "uploads"

    @property
    def sheets_dir(self) -> Path:
        return self.data_root / "sheets"

    def save(self) -> None:
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "dataRoot": str(self.data_root),
            "modelsDir": str(self.models_dir),
            "cacheDir": str(self.cache_dir),
            "outputDir": str(self.output_dir),
            "mlExtDir": str(self.ml_ext_dir),
            "texBinDir": self.tex_bin_dir,
            "pandocBin": self.pandoc_bin,
            "texturesDir": self.textures_dir,
        }
        tmp = self.config_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.config_file)

    def update_paths(self, updates: dict[str, Any]) -> None:
        if updates.get("dataRoot"):
            new_root = Path(str(updates["dataRoot"])).expanduser().resolve()
            old_root = self.data_root
            self.data_root = new_root
            # Keep sub-dirs synced if they were previously inside old_root and not explicitly provided
            if not updates.get("modelsDir") and self.models_dir == old_root / "models":
                self.models_dir = new_root / "models"
            if not updates.get("cacheDir") and self.cache_dir == old_root / "cache":
                self.cache_dir = new_root / "cache"
            if not updates.get("outputDir") and self.output_dir == old_root / "output":
                self.output_dir = new_root / "output"
            if not updates.get("mlExtDir") and self.ml_ext_dir == old_root / "ml-ext":
                self.ml_ext_dir = new_root / "ml-ext"
        if updates.get("modelsDir"):
            self.models_dir = Path(str(updates["modelsDir"])).expanduser().resolve()
        if updates.get("cacheDir"):
            self.cache_dir = Path(str(updates["cacheDir"])).expanduser().resolve()
        if updates.get("outputDir"):
            self.output_dir = Path(str(updates["outputDir"])).expanduser().resolve()
        if updates.get("mlExtDir"):
            self.ml_ext_dir = Path(str(updates["mlExtDir"])).expanduser().resolve()
        if "texBinDir" in updates:
            self.tex_bin_dir = clean_win_path(updates["texBinDir"])
        if "pandocBin" in updates:
            self.pandoc_bin = clean_win_path(updates["pandocBin"])
        if "texturesDir" in updates:
            self.textures_dir = clean_win_path(updates["texturesDir"])
        self.ensure_directories()
        self.save()

    def disk_usage_bytes(self) -> int:
        total = 0
        seen: set[Path] = set()
        for root in (self.data_root, self.models_dir, self.cache_dir, self.output_dir):
            r = root.resolve()
            if any(r == s or s in r.parents for s in seen):
                continue
            seen.add(r)
            if not r.exists():
                continue
            for dirpath, _dirnames, filenames in os.walk(r):
                for fn in filenames:
                    try:
                        total += os.path.getsize(os.path.join(dirpath, fn))
                    except OSError:
                        pass
        return total

    def to_paths_dict(self) -> dict[str, Any]:
        try:
            du = shutil.disk_usage(self.data_root)
            free_bytes = du.free
        except OSError:
            free_bytes = 0
        used_bytes = self.disk_usage_bytes()
        return {
            "dataRoot": str(self.data_root),
            "modelsDir": str(self.models_dir),
            "cacheDir": str(self.cache_dir),
            "outputDir": str(self.output_dir),
            "mlExtDir": str(self.ml_ext_dir),
            "texBinDir": self.tex_bin_dir,
            "pandocBin": self.pandoc_bin,
            "texturesDir": self.textures_dir,
            "freeBytes": free_bytes,
            "diskUsageBytes": used_bytes,
            "freeSpaceGb": round(free_bytes / (1024**3), 2),
            "usedByAppGb": round(used_bytes / (1024**3), 3),
        }

    def serialize_for_worker(self) -> dict[str, Any]:
        raw = asdict(self)
        return {k: str(v) if isinstance(v, Path) else v for k, v in raw.items()}
