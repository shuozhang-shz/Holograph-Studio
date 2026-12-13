"""Isolated subprocess runner for GPU personal hand profiling and CJK pre-generation."""

from __future__ import annotations

import argparse
import importlib
import json
import runpy
import sys
from pathlib import Path

from .config import StudioConfig
from .runtime_shim import apply_ml_worker_shims, apply_upstream_shims


def _run_pregen(name: str, count: int, variants: int) -> None:
    from p10.library import common
    from p3.write import Profile

    chars = common(count)
    prof = Profile(name, use_calib=False)
    step_sz = min(200, max(20, len(chars)))
    for i in range(0, len(chars), step_sz):
        batch = chars[i : i + step_sz]
        prof.ensure(set(batch), variants=variants)
        have = sum(1 for c in chars if prof.gen["cjk"].get(c) or prof.gen["own_cjk"].get(c))
        print(f"pregen progress: {min(i + step_sz, len(chars))}/{len(chars)} (cached {have})", flush=True)


def main() -> None:
    argv = sys.argv[1:]
    if "--" not in argv:
        raise SystemExit("worker_profile requires -- <module> [args...]")
    sep = argv.index("--")
    own_args, mod_argv = argv[:sep], argv[sep + 1 :]

    ap = argparse.ArgumentParser()
    ap.add_argument("--config-json", required=True)
    parsed = ap.parse_args(own_args)

    cfg_raw = json.loads(parsed.config_json)
    config = StudioConfig(
        data_root=Path(cfg_raw["data_root"]),
        vendor_dir=Path(cfg_raw["vendor_dir"]),
        models_dir=Path(cfg_raw["models_dir"]),
        cache_dir=Path(cfg_raw["cache_dir"]),
        output_dir=Path(cfg_raw["output_dir"]),
        config_file=Path(cfg_raw["config_file"]),
        ml_ext_dir=Path(cfg_raw["ml_ext_dir"]) if cfg_raw.get("ml_ext_dir") else None,
        tex_bin_dir=cfg_raw.get("tex_bin_dir"),
        pandoc_bin=cfg_raw.get("pandoc_bin"),
        textures_dir=cfg_raw.get("textures_dir"),
    )
    apply_upstream_shims(config)
    apply_ml_worker_shims(config)

    if not mod_argv:
        raise SystemExit("No target module given")

    target = mod_argv[0]
    rest = mod_argv[1:]

    if target == "__pregen__":
        pap = argparse.ArgumentParser()
        pap.add_argument("--name", required=True)
        pap.add_argument("--count", type=int, default=3500)
        pap.add_argument("--variants", type=int, default=8)
        pa = pap.parse_args(rest)
        _run_pregen(pa.name, pa.count, pa.variants)
        return

    sys.argv = [target, *rest]
    mod = importlib.import_module(target)
    if hasattr(mod, "main") and callable(mod.main):
        mod.main()
    else:
        runpy.run_module(target, run_name="__main__")


if __name__ == "__main__":
    main()
