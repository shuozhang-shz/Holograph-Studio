"""Personal handwriting profiles, collection sheet generation, GPU profiling, and .holograph-hand bundles."""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .assets import inspect_assets
from .config import StudioConfig
from .errors import ApiError
from .jobs import JobManager, JobRecord, utc_now_iso
from .runtime_shim import discover_pandoc, discover_texbin, no_window_kwargs, probe_gpu

SHEET_PDF_MAP: dict[str, str] = {
    "short_zh": "holograph_收集单_短表.pdf",
    "long_zh": "holograph_收集单_长表.pdf",
    "short_en": "holograph_sheet_short.pdf",
    "long_en": "holograph_sheet_long.pdf",
    "supp_zh": "holograph_字迹补充表.pdf",
    "supp_en": "holograph_supplement.pdf",
}

SHEET_DESC_ZH: dict[str, str] = {
    "short_zh": "中文短表，约 5 分钟",
    "long_zh": "中文长表，约 15 分钟",
    "short_en": "英文短表，约 5 分钟",
    "long_en": "英文长表，约 15 分钟",
    "supp_zh": "中文补充表（配合手写作业 PDF 使用，约 8 分钟）",
    "supp_en": "英文补充表（配合手写作业 PDF 使用，约 8 分钟）",
}

ALL_SHEETS = list(SHEET_PDF_MAP.keys())

ALLOWED_BUNDLE_FILES = {
    "manifest.json",
    "kit.pkl",
    "gen.pkl",
    "calib.json",
    "targets.json",
    "sheet_profile.json",
    "preview.png",
    "sdt_ft.pt",
}

PRIVATE_RAW_FILES = {"pages.pkl", "chars_p06.pkl", "chars.pkl", "style.pkl", "source.txt"}
NOT_PROFILES = {"export", "en_only"}
MAX_BUNDLE_UNCOMPRESSED_BYTES = 1_500_000_000  # 1.5 GB safety cap against zip bombs


def validate_profile_name(name: str) -> str:
    clean = (name or "").strip()
    if (
        not clean
        or len(clean) > 64
        or "/" in clean
        or "\\" in clean
        or ".." in clean
        or clean.startswith(".")
        or clean.startswith("preset_")
        or clean in NOT_PROFILES
        or re.search(r'[<>:"|?*\x00-\x1f]', clean)
    ):
        raise ApiError(
            "INVALID_REQUEST",
            f"档案名 “{name}” 不合法。",
            hint="不能包含路径符号 / \\ : * ? \" < > |，不能以 . 或 preset_ 开头。",
        )
    return clean


def _dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.is_dir():
        return 0
    for dp, _dn, fns in os.walk(path):
        for fn in fns:
            try:
                total += os.path.getsize(os.path.join(dp, fn))
            except OSError:
                pass
    return total


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_profile(config: StudioConfig, name: str) -> dict[str, Any]:
    """Read metadata and glyph counts for one personal hand profile."""
    d = config.data_root / "data" / "p3" / name
    kit_path = d / "kit.pkl"
    gen_path = d / "gen.pkl"
    if not (kit_path.is_file() and gen_path.is_file()):
        raise ApiError("HAND_NOT_FOUND", f"找不到完整的个人字迹档案 “{name}”。", status_code=404)

    own_cjk = 0
    gen_cjk = 0
    alnum = 0
    symbols = 0
    sample_chars = ""
    try:
        with open(gen_path, "rb") as f:
            gen = pickle.load(f)
        own_cjk_dict = gen.get("own_cjk") or {}
        gen_cjk_dict = gen.get("cjk") or {}
        own_warp = gen.get("own_warp") or {}
        en_dict = gen.get("en") or {}
        ops_warp = gen.get("ops_warp") or {}
        own_cjk = len(own_cjk_dict)
        gen_cjk = len(gen_cjk_dict)
        alnum = len(set(own_warp.keys()) | set(en_dict.keys()))
        symbols = len(ops_warp)
        pool_chars = list(own_cjk_dict.keys())[:10] or list(gen_cjk_dict.keys())[:10]
        sample_chars = "".join(pool_chars) or "力学微积分概率矩阵解"
    except Exception:
        sample_chars = "力学微积分概率矩阵解"

    source = "pdf"
    mode = "fast"
    sheet_meta = d / "sheet_profile.json"
    import_meta = d / "import_meta.json"
    if import_meta.is_file():
        source = "imported"
        try:
            im = json.loads(import_meta.read_text(encoding="utf-8"))
            mode = im.get("buildMode", "fast")
        except Exception:
            pass
    elif sheet_meta.is_file():
        try:
            sm = json.loads(sheet_meta.read_text(encoding="utf-8"))
            how = sm.get("how", "")
            source = "sheet_paper" if how == "photo" else "sheet_digital"
            mode = sm.get("mode", "fast")
        except Exception:
            source = "sheet_digital"
    elif (d / "source.txt").is_file():
        source = "pdf"

    has_ft = (d / "sdt_ft.pt").is_file()
    if has_ft:
        mode = "quality"

    disk_bytes = _dir_size_bytes(d)
    mtime = max(kit_path.stat().st_mtime, gen_path.stat().st_mtime)
    updated_iso = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    glyph_total = len(set()) or (own_cjk + gen_cjk + alnum + symbols)

    return {
        "id": name,
        "name": name,
        "handKey": name,
        "source": source,
        "calibrated": (d / "calib.json").is_file(),
        "mode": mode,
        "hasFinetunedModel": has_ft,
        "ownCjkCount": own_cjk,
        "generatedCjkCount": gen_cjk,
        "alnumCount": alnum,
        "symbolCount": symbols,
        "glyphCount": glyph_total,
        "diskBytes": disk_bytes,
        "sizeMb": round(disk_bytes / (1024 * 1024), 2),
        "createdAt": updated_iso,
        "updatedAt": updated_iso,
        "sampleChars": sample_chars,
    }


def list_profiles(config: StudioConfig) -> list[dict[str, Any]]:
    p3_dir = config.data_root / "data" / "p3"
    if not p3_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for child in sorted(p3_dir.iterdir()):
        if not child.is_dir():
            continue
        name = child.name
        if name.startswith("preset_") or name in NOT_PROFILES:
            continue
        if (child / "kit.pkl").is_file() and (child / "gen.pkl").is_file():
            out.append(inspect_profile(config, name))
    return out


def rename_profile(config: StudioConfig, name: str, new_name: str) -> dict[str, Any]:
    old_clean = validate_profile_name(name)
    new_clean = validate_profile_name(new_name)
    src = config.data_root / "data" / "p3" / old_clean
    dst = config.data_root / "data" / "p3" / new_clean
    if not src.is_dir():
        raise ApiError("HAND_NOT_FOUND", f"找不到字迹档案 “{old_clean}”。", status_code=404)
    if dst.exists():
        raise ApiError("PROFILE_EXISTS", f"已存在同名档案 “{new_clean}”。", status_code=409)
    shutil.move(str(src), str(dst))
    exp_src = config.data_root / "data" / "p11" / "export" / old_clean
    exp_dst = config.data_root / "data" / "p11" / "export" / new_clean
    if exp_src.is_dir() and not exp_dst.exists():
        shutil.move(str(exp_src), str(exp_dst))
    return inspect_profile(config, new_clean)


def delete_profile(config: StudioConfig, name: str) -> dict[str, Any]:
    clean = validate_profile_name(name)
    target = config.data_root / "data" / "p3" / clean
    if not target.is_dir():
        raise ApiError("HAND_NOT_FOUND", f"找不到字迹档案 “{clean}”。", status_code=404)
    shutil.rmtree(target)
    exp_dir = config.data_root / "data" / "p11" / "export" / clean
    if exp_dir.is_dir():
        shutil.rmtree(exp_dir, ignore_errors=True)
    runs_dir = config.data_root / "runs" / "p5" / clean
    if runs_dir.is_dir():
        shutil.rmtree(runs_dir, ignore_errors=True)
    return {"deleted": True, "name": clean}


def generate_sheets(
    config: StudioConfig,
    *,
    sheets: list[str] | None = None,
    fmt: str = "both",
    out_dir: str | None = None,
) -> dict[str, Any]:
    """Copy requested blank collection sheets (all 6 variants supported) + web HTML to out_dir."""
    if fmt not in ("pdf", "html", "both"):
        raise ApiError("INVALID_REQUEST", f"不支持的收集单格式：{fmt}，可选 pdf | html | both")

    chosen = ALL_SHEETS if (not sheets or "all" in sheets) else list(sheets)
    invalid = [s for s in chosen if s not in SHEET_PDF_MAP]
    if invalid:
        raise ApiError("INVALID_REQUEST", f"未知收集单类型：{', '.join(invalid)}，可选：{', '.join(ALL_SHEETS)}")

    dest = Path(out_dir).expanduser().resolve() if out_dir else config.sheets_dir
    dest.mkdir(parents=True, exist_ok=True)

    gs_dir = config.vendor_dir / "glyphsheet"
    written: list[dict[str, Any]] = []

    if fmt in ("pdf", "both"):
        for s in chosen:
            pdf_name = SHEET_PDF_MAP[s]
            src = gs_dir / "p11" / pdf_name
            if not src.is_file():
                raise ApiError("INTERNAL_ERROR", f"找不到内置空白收集单：{src}")
            dst = dest / pdf_name
            shutil.copy2(src, dst)
            written.append({"name": pdf_name, "path": str(dst), "kind": "pdf", "sheet": s, "descZh": SHEET_DESC_ZH[s]})

    if fmt in ("html", "both"):
        src_html = gs_dir / "index.html"
        if not src_html.is_file():
            raise ApiError("INTERNAL_ERROR", f"找不到内置网页版收集单：{src_html}")
        dst_html = dest / "holograph_收集单_网页版.html"
        shutil.copy2(src_html, dst_html)
        written.append(
            {
                "name": dst_html.name,
                "path": str(dst_html),
                "kind": "html",
                "sheet": chosen[0] if len(chosen) == 1 else "all",
                "descZh": "网页版，所有表均在其中（地址后加 ?sheet=short_zh 等选表）",
            }
        )

    readme = dest / "说明.txt"
    readme.write_text(
        "Holograph Studio 字迹收集单\n\n"
        "三种填法（任选一种）：\n"
        "1. iPad 上写 PDF（效果最好）：在 GoodNotes / Notability 打开 PDF 书写并导出 PDF。\n"
        "2. 纸质打印：打印 PDF，用黑色或深蓝色笔写完，平放拍照或扫描（四角黑块与顶部页码块需拍全）。\n"
        "3. 平板网页版：打开 holograph_收集单_网页版.html（可用 ?sheet=short_zh / long_zh / short_en / long_en / supp_zh / supp_en），写完下载 JSON。\n\n"
        "可用收集单：\n" + "".join(f"  {k}: {SHEET_DESC_ZH[k]}\n" for k in ALL_SHEETS),
        encoding="utf-8",
    )

    primary_path = written[0]["path"] if written else str(dest)
    return {"outDir": str(dest), "path": primary_path, "files": written}


def export_holograph_hand(
    config: StudioConfig,
    name: str,
    *,
    target_path: str | None = None,
    include_finetuned_model: bool = False,
) -> dict[str, Any]:
    """Package a personal hand profile into a privacy-scrubbed, cross-platform .holograph-hand ZIP bundle."""
    clean = validate_profile_name(name)
    prof_dir = config.data_root / "data" / "p3" / clean
    kit_path = prof_dir / "kit.pkl"
    gen_path = prof_dir / "gen.pkl"
    if not (kit_path.is_file() and gen_path.is_file()):
        raise ApiError("HAND_NOT_FOUND", f"找不到字迹档案 “{clean}”。", status_code=404)

    info = inspect_profile(config, clean)
    if target_path:
        out_path = Path(target_path).expanduser().resolve()
        if out_path.is_dir():
            out_path = out_path / f"{clean}.holograph-hand"
        elif out_path.suffix.lower() != ".holograph-hand":
            out_path = out_path.with_suffix(".holograph-hand")
    else:
        out_path = config.output_dir / f"{clean}.holograph-hand"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Load and privacy-scrub kit.pkl (strip absolute local export paths and local homework filenames)
    with open(kit_path, "rb") as f:
        kit_obj = pickle.load(f)
    if isinstance(kit_obj, dict):
        kit_obj = dict(kit_obj)
        if isinstance(kit_obj.get("sheet"), dict):
            sh = dict(kit_obj["sheet"])
            sh.pop("export", None)
            kit_obj["sheet"] = sh
        if "files" in kit_obj:
            kit_obj["files"] = []
    kit_bytes = pickle.dumps(kit_obj, protocol=4)

    # Re-serialize gen.pkl with deterministic protocol 4 for cross-platform Win <-> Mac compatibility
    with open(gen_path, "rb") as f:
        gen_obj = pickle.load(f)
    gen_bytes = pickle.dumps(gen_obj, protocol=4)

    entries_bytes: dict[str, bytes] = {
        "kit.pkl": kit_bytes,
        "gen.pkl": gen_bytes,
    }
    optional_disk_files: list[str] = ["calib.json", "targets.json", "sheet_profile.json", "preview.png"]
    if include_finetuned_model:
        optional_disk_files.append("sdt_ft.pt")

    files_manifest: dict[str, dict[str, Any]] = {}
    for fname, data in entries_bytes.items():
        files_manifest[fname] = {"size": len(data), "sha256": _sha256_bytes(data)}

    disk_files_to_pack: list[tuple[str, Path]] = []
    for fname in optional_disk_files:
        p = prof_dir / fname
        if p.is_file():
            files_manifest[fname] = {"size": p.stat().st_size, "sha256": _sha256_file(p)}
            disk_files_to_pack.append((fname, p))

    np_major = int(str(np.__version__).split(".")[0])
    manifest = {
        "format": "holograph-hand",
        "schemaVersion": 1,
        "name": clean,
        "displayName": clean,
        "createdAt": utc_now_iso(),
        "source": info["source"],
        "buildMode": info["mode"],
        "hasCalibration": info["calibrated"],
        "includesFinetunedModel": any(fn == "sdt_ft.pt" for fn, _ in disk_files_to_pack),
        "stats": {
            "ownCjkCount": info["ownCjkCount"],
            "generatedCjkCount": info["generatedCjkCount"],
            "alnumCount": info["alnumCount"],
            "symbolCount": info["symbolCount"],
        },
        "runtime": {
            "holographVersion": "0.1.0",
            "pythonVersion": f"{sys.version_info.major}.{sys.version_info.minor}",
            "numpyMajor": np_major,
            "pickleProtocol": 4,
            "sourcePlatform": sys.platform,
        },
        "files": files_manifest,
    }
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")

    tmp_zip = out_path.with_suffix(".holograph-hand.tmp")
    try:
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.writestr("manifest.json", manifest_bytes)
            for fname, data in entries_bytes.items():
                zf.writestr(fname, data)
            for fname, path in disk_files_to_pack:
                zf.write(path, arcname=fname)
        os.replace(tmp_zip, out_path)
    finally:
        if tmp_zip.exists():
            tmp_zip.unlink(missing_ok=True)

    return {
        "bundlePath": str(out_path),
        "sizeBytes": out_path.stat().st_size,
        "manifest": manifest,
    }


def import_holograph_hand(
    config: StudioConfig,
    bundle_path: str | Path,
    *,
    target_name: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Validate and import a .holograph-hand ZIP bundle into <dataRoot>/data/p3/<name>/."""
    bpath = Path(bundle_path).expanduser().resolve()
    if not bpath.is_file():
        raise ApiError("INVALID_REQUEST", f"找不到字迹档案包：{bpath}", status_code=400)

    try:
        zf = zipfile.ZipFile(bpath, "r")
    except zipfile.BadZipFile as exc:
        raise ApiError("PROFILE_INVALID_BUNDLE", f"文件不是有效的 .holograph-hand 归档：{exc}")

    with zf:
        infos = zf.infolist()
        total_uncompressed = 0
        names: list[str] = []
        for zi in infos:
            fn = zi.filename
            if (
                "/" in fn
                or "\\" in fn
                or ".." in fn
                or fn.startswith(".")
                or fn not in ALLOWED_BUNDLE_FILES
            ):
                raise ApiError(
                    "PROFILE_INVALID_BUNDLE",
                    f"归档包含非法或未授权的文件项：{fn}",
                    hint="仅允许合法的 .holograph-hand 档案包。",
                )
            total_uncompressed += zi.file_size
            if total_uncompressed > MAX_BUNDLE_UNCOMPRESSED_BYTES:
                raise ApiError("PROFILE_INVALID_BUNDLE", "归档解压后体积超过安全上限。")
            names.append(fn)

        if "manifest.json" not in names or "kit.pkl" not in names or "gen.pkl" not in names:
            raise ApiError("PROFILE_INVALID_BUNDLE", "档案包缺少必要文件（manifest.json / kit.pkl / gen.pkl）。")

        try:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        except Exception as exc:
            raise ApiError("PROFILE_INVALID_BUNDLE", f"manifest.json 解析失败：{exc}")

        if manifest.get("format") != "holograph-hand" or manifest.get("schemaVersion") != 1:
            raise ApiError("PROFILE_INVALID_BUNDLE", "不支持的档案包格式或版本号。")

        desired_name = validate_profile_name(target_name or manifest.get("name") or bpath.stem)
        dest_dir = config.data_root / "data" / "p3" / desired_name
        if dest_dir.exists() and not overwrite:
            raise ApiError(
                "PROFILE_EXISTS",
                f"本机已存在名为 “{desired_name}” 的字迹档案。",
                status_code=409,
                hint="请更换导入名称，或启用覆盖导入。",
            )

        manifest_files: dict[str, Any] = manifest.get("files") or {}
        stage_dir = Path(tempfile.mkdtemp(prefix="holograph_imp_", dir=str(config.data_root / "tmp")))
        try:
            for fn in names:
                if fn == "manifest.json":
                    continue
                if fn not in manifest_files:
                    raise ApiError("PROFILE_INVALID_BUNDLE", f"文件 {fn} 未在 manifest.json 校验清单中声明。")
                data = zf.read(fn)
                expected_sha = str(manifest_files[fn].get("sha256", "")).lower()
                actual_sha = _sha256_bytes(data).lower()
                if not expected_sha or actual_sha != expected_sha:
                    raise ApiError(
                        "PROFILE_INVALID_BUNDLE",
                        f"文件 {fn} 校验和不匹配（可能已损坏或被篡改）。",
                    )
                (stage_dir / fn).write_bytes(data)

            # Verify pickles deserialize cleanly on this runtime (catches NumPy major mismatch early)
            try:
                with open(stage_dir / "kit.pkl", "rb") as f:
                    pickle.load(f)
                with open(stage_dir / "gen.pkl", "rb") as f:
                    pickle.load(f)
            except Exception as exc:
                raise ApiError(
                    "PROFILE_INVALID_BUNDLE",
                    f"字迹数据反序列化失败：{exc}",
                    hint="请确保导出端与导入端均使用 Holograph Studio 兼容版本（NumPy 2.x）。",
                )

            (stage_dir / "import_meta.json").write_text(
                json.dumps(
                    {
                        "importedAt": utc_now_iso(),
                        "originalName": manifest.get("name"),
                        "sourcePlatform": (manifest.get("runtime") or {}).get("sourcePlatform"),
                        "buildMode": manifest.get("buildMode", "fast"),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            shutil.move(str(stage_dir), str(dest_dir))
        finally:
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)

    prof_info = inspect_profile(config, desired_name)
    return {
        "imported": True,
        "name": prof_info["name"],
        "calibrated": prof_info["calibrated"],
        "includesFinetunedModel": bool(manifest.get("includesFinetunedModel", False)),
        "glyphCount": prof_info["glyphCount"],
        "sizeMb": prof_info["sizeMb"],
        "profile": prof_info,
        "manifest": manifest,
    }


def _preflight_gpu_profiling(config: StudioConfig) -> None:
    assets = inspect_assets(config, force_refresh_gpu=True)
    if not assets["cudaAvailable"]:
        msg = (
            f"当前安装了 CPU 版 PyTorch（{assets['torchVersion']}），需要替换为 CUDA 版才能本地建档。"
            if assets["torchInstalled"] and assets["gpuAvailable"]
            else "本地建档需要 NVIDIA GPU 及 CUDA 版 PyTorch，当前设备未就绪。"
        )
        raise ApiError(
            "CUDA_UNAVAILABLE",
            msg,
            status_code=400,
            hint=(
                "若本机有 NVIDIA 显卡，请在「设置与环境 -> 个人字迹训练扩展包」点击一键安装；"
                "macOS 或无独立显卡设备可直接导入 Windows GPU 导出的 .holograph-hand 档案。"
            ),
            details={
                "gpuAvailable": assets["gpuAvailable"],
                "gpuName": assets["gpuName"],
                "torchInstalled": assets["torchInstalled"],
                "torchVersion": assets["torchVersion"],
                "missingPackages": assets["missingPackages"],
            },
        )
    if not assets["ready"]:
        raise ApiError(
            "ML_PACK_MISSING",
            assets["reason"] or "建档所需的 Python 依赖、识别器或 SDT 模型权重尚未配置完整。",
            status_code=400,
            hint="请在「设置与环境 -> 个人字迹训练扩展包」点击一键安装补全缺失组件。",
            details={
                "missingPackages": assets["missingPackages"],
                "missingCheckpoints": assets["missingCheckpoints"],
                "missingMlFiles": assets["missingMlFiles"],
            },
        )


def _update_progress_from_training_log(
    jobs: JobManager,
    job: JobRecord,
    line: str,
    *,
    stage: str,
    base_progress: float,
    end_progress: float,
    total_finetune_steps: int = 1500,
) -> None:
    """Parse real upstream training stdout lines into smooth SSE progress updates."""
    t = line.strip()
    if not t:
        return
    span = max(0.01, end_progress - base_progress)

    # p3.auto stage markers
    stage_fracs = {
        "[extract]": (0.04, "正在从作业 PDF 提取中心线笔画..."),
        "[harvest]": (0.18, "正在使用双识别器切分并筛选清晰汉字..."),
        "[style]": (0.34, "正在提取行距、字号与倾斜风格特征..."),
        "[kit]": (0.44, "正在挑选 15 个风格参考汉字与基础字形..."),
        "[finetune]": (0.50, "正在 GPU 上微调 SDT 中文解码器..."),
        "[pools]": (0.78, "正在生成英文/数字/符号字形池并做识别器过滤..."),
        "[measure]": (0.90, "正在统计行不规整度与公式布局目标..."),
    }
    for prefix, (frac, lbl) in stage_fracs.items():
        if t.startswith(prefix):
            jobs.update_progress(job, stage=stage, stage_label=lbl, progress=base_progress + span * frac)
            return

    # SDT finetune step progress: "step 250 train 1.234 test 1.456"
    m_step = re.match(r"^step\s+(\d+)\s+train\s+([0-9.\-eE]+)\s+test\s+([0-9.\-eE]+)", t)
    if m_step:
        st_no = int(m_step.group(1))
        tr_l, te_l = m_step.group(2), m_step.group(3)
        frac = min(1.0, st_no / max(1, total_finetune_steps))
        p_val = base_progress + span * (0.50 + 0.28 * frac) if stage == "prepare" else base_progress + span * (0.35 + 0.60 * frac)
        jobs.update_progress(
            job,
            stage="finetune",
            stage_label=f"SDT 微调训练中：第 {st_no}/{total_finetune_steps} 步（train={tr_l}, test={te_l}）",
            progress=p_val,
        )
        return

    # p3.calibrate round progress: "round 2: median rel err ..."
    m_round = re.match(r"^round\s+(\d+):", t)
    if m_round:
        rno = int(m_round.group(1))
        frac = min(1.0, (rno + 1) / 7.0)
        jobs.update_progress(
            job,
            stage="calibrate",
            stage_label=f"正在校准书写不规整度参数（第 {rno}/6 轮）...",
            progress=base_progress + span * frac,
        )
        return

    # __pregen__ progress: "pregen progress: 500/3500 (cached 500)"
    m_pre = re.match(r"^pregen progress:\s*(\d+)\s*/\s*(\d+)", t)
    if m_pre:
        done_c, tot_c = int(m_pre.group(1)), max(1, int(m_pre.group(2)))
        frac = min(1.0, done_c / tot_c)
        jobs.update_progress(
            job,
            stage="pregen",
            stage_label=f"正在预生成常用汉字库：{done_c}/{tot_c}（可用于 Mac 离线渲染）",
            progress=base_progress + span * frac,
        )


def _run_step_subprocess(
    config: StudioConfig,
    jobs: JobManager,
    job: JobRecord,
    module_args: list[str],
    *,
    step: int,
    total_steps: int,
    stage: str,
    stage_label: str,
    base_progress: float,
    end_progress: float | None = None,
    total_finetune_steps: int = 1500,
) -> None:
    jobs.update_progress(job, stage=stage, stage_label=stage_label, progress=base_progress, step=step, total_steps=total_steps)
    env = dict(os.environ)
    env["HOLOGRAPH_DATA_ROOT"] = str(config.data_root)
    env["HOLOGRAPH_VENDOR_DIR"] = str(config.vendor_dir)
    env["FN_SDT"] = str(config.sdt_dir)
    env["HOLOGRAPH_SDT_DATA"] = str(config.sdt_data_dir)
    texbin = discover_texbin(config)
    if texbin:
        env["FN_TEXBIN"] = texbin
    pandoc = discover_pandoc(config)
    if pandoc:
        env["FN_PANDOC"] = pandoc
    # Propagate vendor + ml-ext/site-packages via PYTHONPATH so any child process inherits cleanly
    extra_py = [str(config.vendor_dir)]
    if config.ml_site_packages.is_dir():
        extra_py.append(str(config.ml_site_packages))
    if env.get("PYTHONPATH"):
        extra_py.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(extra_py)
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    # Bootstrap worker applies runtime_shim cleanly before executing upstream module
    cmd = [sys.executable, "-m", "holograph_studio_server.worker_profile", "--config-json", json.dumps(config.serialize_for_worker()), "--", *module_args]
    jobs.append_log(job, f"[{step}/{total_steps}] {stage_label}: {' '.join(module_args)}")
    proc = subprocess.Popen(
        cmd,
        cwd=str(config.data_root),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        **({"start_new_session": True} if os.name != "nt" else {}),
        **no_window_kwargs(),
    )
    jobs.register_process(job, proc)
    end_p = end_progress if end_progress is not None else min(0.98, base_progress + 0.35)
    assert proc.stdout is not None
    for line in proc.stdout:
        jobs.append_log(job, line)
        _update_progress_from_training_log(
            jobs,
            job,
            line,
            stage=stage,
            base_progress=base_progress,
            end_progress=end_p,
            total_finetune_steps=total_finetune_steps,
        )
    rc = proc.wait()
    jobs.register_process(rec := job, None)
    if rec.cancel_event.is_set():
        raise ApiError("JOB_CANCELLED", "建档任务已取消")
    if rc != 0:
        raise ApiError(
            "PROFILE_BUILD_FAILED",
            f"建档步骤“{stage_label}”失败（退出码 {rc}）。",
            hint="请检查显存占用、PDF 笔迹内容或收集单拍照清晰度，并查看上方实时日志定位具体错误。",
        )


def start_profile_build_job(
    config: StudioConfig,
    jobs: JobManager,
    *,
    name: str,
    source_type: str,
    input_paths: list[str],
    mode: str = "fast",
    sheet_kind: str | None = None,
    base_profile: str | None = None,
    min_own: int = 3,
    steps: int | None = None,
    force: bool = False,
) -> JobRecord:
    """Validate inputs + CUDA/ML preflight and launch async personal hand profile build job."""
    clean_name = validate_profile_name(name)
    if mode not in ("fast", "quality"):
        raise ApiError("INVALID_REQUEST", f"不支持的建档模式：{mode}，可选 fast | quality")

    # Normalize frontend aliases ('sheet_paper' -> 'sheet_photos', 'sheet_digital' -> auto detect pdf/json)
    src_norm = source_type
    if src_norm == "sheet_paper":
        src_norm = "sheet_photos"
    elif src_norm == "sheet_digital":
        if input_paths and all(p.lower().endswith(".json") for p in input_paths):
            src_norm = "sheet_json"
        else:
            src_norm = "sheet_pdf"

    valid_sources = ("pdfs", "sheet_pdf", "sheet_photos", "sheet_json", "merge_sheet")
    if src_norm not in valid_sources:
        raise ApiError("INVALID_REQUEST", f"不支持的输入来源：{source_type}")

    if not input_paths:
        raise ApiError("INVALID_REQUEST", "请至少提供一个输入文件（PDF / 照片 / JSON）。")

    resolved_inputs = [Path(p).expanduser().resolve() for p in input_paths]
    missing = [str(p) for p in resolved_inputs if not p.exists()]
    if missing:
        raise ApiError("INVALID_REQUEST", f"找不到输入文件：{missing[0]}")

    prof_dir = config.data_root / "data" / "p3" / clean_name
    if prof_dir.exists() and any(prof_dir.iterdir()) and not force:
        raise ApiError("PROFILE_EXISTS", f"已存在同名档案 “{clean_name}”，如需重建请勾选覆盖。", status_code=409)

    if src_norm == "merge_sheet":
        if not base_profile:
            raise ApiError("INVALID_REQUEST", "补充表合并模式需要指定 baseProfile。")
        validate_profile_name(base_profile)
        if not (config.data_root / "data" / "p3" / base_profile / "kit.pkl").is_file():
            raise ApiError("HAND_NOT_FOUND", f"找不到基础档案 “{base_profile}”。", status_code=404)

    _preflight_gpu_profiling(config)

    total_steps = 2 if src_norm in ("pdfs", "merge_sheet") else 3
    job = jobs.create("profile_build", total_steps=total_steps, stage_label="准备建档任务...")

    def _work(rec: JobRecord) -> None:
        if force and prof_dir.exists():
            shutil.rmtree(prof_dir)

        if src_norm == "pdfs":
            if len(resolved_inputs) == 1 and resolved_inputs[0].is_dir():
                pdf_dir = resolved_inputs[0]
            else:
                pdf_dir = config.data_root / "tmp" / "profile_pdfs" / clean_name
                shutil.rmtree(pdf_dir, ignore_errors=True)
                pdf_dir.mkdir(parents=True, exist_ok=True)
                for p in resolved_inputs:
                    if p.is_dir():
                        for sub in p.glob("*.pdf"):
                            shutil.copy2(sub, pdf_dir / sub.name)
                    else:
                        shutil.copy2(p, pdf_dir / p.name)
            procs = "1" if os.name == "nt" else str(min(8, os.cpu_count() or 4))
            ft_steps = int(steps) if (steps is not None and int(steps) > 0) else 2000
            prep_args = ["p3.auto", "prepare", "--pdfs", str(pdf_dir), "--name", clean_name, "--mode", mode, "--procs", procs]
            if steps is not None and int(steps) > 0:
                prep_args += ["--steps", str(ft_steps)]
            _run_step_subprocess(
                config,
                jobs,
                rec,
                prep_args,
                step=1,
                total_steps=2,
                stage="prepare",
                stage_label="从作业 PDF 提取笔迹、筛选字形与训练",
                base_progress=0.08,
                end_progress=0.80,
                total_finetune_steps=ft_steps,
            )
            _run_step_subprocess(
                config,
                jobs,
                rec,
                ["p3.calibrate", "--name", clean_name],
                step=2,
                total_steps=2,
                stage="calibrate",
                stage_label="校准行距、倾斜与不规整度参数",
                base_progress=0.80,
                end_progress=0.98,
            )
        else:
            if src_norm == "sheet_json":
                read_args = ["p11.read", "web", "--json", str(resolved_inputs[0]), "--name", clean_name]
            elif src_norm == "sheet_pdf" or (src_norm == "merge_sheet" and resolved_inputs[0].suffix.lower() == ".pdf"):
                read_args = ["p11.read", "pdf", "--pdf", str(resolved_inputs[0]), "--name", clean_name]
                if sheet_kind:
                    read_args += ["--sheet", sheet_kind]
            elif src_norm == "merge_sheet" and resolved_inputs[0].suffix.lower() == ".json":
                read_args = ["p11.read", "web", "--json", str(resolved_inputs[0]), "--name", clean_name]
            else:
                read_args = ["p11.read", "photo", "--images", *[str(p) for p in resolved_inputs], "--name", clean_name]

            _run_step_subprocess(
                config,
                jobs,
                rec,
                read_args,
                step=1,
                total_steps=total_steps,
                stage="read_sheet",
                stage_label="读取收集单笔迹与框线定位",
                base_progress=0.08,
                end_progress=0.25,
            )

            export_dir = str(config.data_root / "data" / "p11" / "export" / clean_name)
            ft_steps = int(steps) if (steps is not None and int(steps) > 0) else 1500
            build_args = ["p11.build", "--export", export_dir, "--name", clean_name, "--mode", mode, "--no-calib"]
            if steps is not None and int(steps) > 0:
                build_args += ["--steps", str(ft_steps)]
            if src_norm == "merge_sheet" and base_profile:
                build_args += ["--base", base_profile, "--min-own", str(min_own)]
            _run_step_subprocess(
                config,
                jobs,
                rec,
                build_args,
                step=2,
                total_steps=total_steps,
                stage="build_profile",
                stage_label="生成字迹库并训练个人风格参数" if mode == "quality" else "生成个人字迹基础库（快速模式）",
                base_progress=0.25,
                end_progress=0.78 if total_steps == 3 else 0.98,
                total_finetune_steps=ft_steps,
            )

            # Run p3.calibrate as a dedicated shimmed worker step when natural lines were captured
            if src_norm != "merge_sheet":
                targets_p = prof_dir / "targets.json"
                has_rows = False
                if targets_p.is_file():
                    try:
                        t_obj = json.loads(targets_p.read_text(encoding="utf-8"))
                        has_rows = int((t_obj.get("rows") or {}).get("n_rows", 0)) > 0
                    except Exception:
                        has_rows = False
                if has_rows:
                    _run_step_subprocess(
                        config,
                        jobs,
                        rec,
                        ["p3.calibrate", "--name", clean_name],
                        step=3,
                        total_steps=3,
                        stage="calibrate",
                        stage_label="校准行距、倾斜与不规整度参数",
                        base_progress=0.78,
                        end_progress=0.98,
                    )
                else:
                    jobs.append_log(rec, "[3/3] 收集单未检测到自然书写行，跳过行距校准。")

        prof_info = inspect_profile(config, clean_name)
        jobs.mark_succeeded(rec, {"profile": prof_info})

    jobs.start_thread(job, _work)
    return job


def start_profile_pregen_job(
    config: StudioConfig,
    jobs: JobManager,
    *,
    name: str,
    count: int = 3500,
    variants: int = 8,
) -> JobRecord:
    """Pre-generate common Chinese characters on GPU so the profile works 100% offline on CPU/macOS."""
    clean_name = validate_profile_name(name)
    if not (config.data_root / "data" / "p3" / clean_name / "kit.pkl").is_file():
        raise ApiError("HAND_NOT_FOUND", f"找不到字迹档案 “{clean_name}”。", status_code=404)
    _preflight_gpu_profiling(config)

    count = max(10, min(int(count), 6000))
    variants = max(2, min(int(variants), 16))
    job = jobs.create("profile_pregen", total_steps=max(1, (count + 499) // 500), stage_label="准备预生成常用汉字库...")

    def _work(rec: JobRecord) -> None:
        _run_step_subprocess(
            config,
            jobs,
            rec,
            ["__pregen__", "--name", clean_name, "--count", str(count), "--variants", str(variants)],
            step=1,
            total_steps=1,
            stage="pregen",
            stage_label=f"正在 GPU 上预生成 {count} 个常用汉字（用于跨平台离线渲染）...",
            base_progress=0.05,
            end_progress=0.98,
        )
        jobs.mark_succeeded(rec, {"profile": inspect_profile(config, clean_name), "requestedCount": count})

    jobs.start_thread(job, _work)
    return job
