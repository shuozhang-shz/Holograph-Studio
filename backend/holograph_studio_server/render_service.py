"""Render job orchestration, validation, artifact lookup, and file export."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .catalog import INKS_CATALOG, LOOKS_CATALOG, PENS_CATALOG, SCENE_OPTIONS
from .config import StudioConfig
from .errors import ApiError
from .jobs import JobManager, JobRecord
from .runtime_shim import discover_pandoc, discover_texbin, no_window_kwargs

VALID_LOOKS = {x["id"] for x in LOOKS_CATALOG}
VALID_PENS = {x["id"] for x in PENS_CATALOG}
VALID_INKS = {x["id"] for x in INKS_CATALOG}
VALID_DESKS = {x["id"] for x in SCENE_OPTIONS["desks"]}
VALID_STOCKS = {x["id"] for x in SCENE_OPTIONS["stocks"]}
VALID_DEFORMS = {x["id"] for x in SCENE_OPTIONS["deforms"]}
VALID_LIGHTS = {x["id"] for x in SCENE_OPTIONS["lights"]}
VALID_SCAN_MODES = {x["id"] for x in SCENE_OPTIONS["scanModes"]}
DESK_ALIASES = {"white": "white_desk", "desk": "white_desk", "木桌": "wood", "白桌": "white_desk", "布": "cloth", "书": "book", "纸堆": "stack"}


def _safe_stem(name: str | None) -> str:
    base = Path(name or "document").stem
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", base).strip(" ._")
    return cleaned[:64] or "document"


def normalize_render_request(config: StudioConfig, payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize render payloads from both core-api.md and frontend holographApi.ts."""
    import holograph.env as h_env
    from p1.page import PAPERS

    content = payload.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ApiError("INVALID_REQUEST", "渲染内容不能为空。")

    fmt_raw = str(payload.get("format") or "markdown").lower()
    fmt = "latex" if fmt_raw in ("tex", "latex") else "markdown"

    opts = payload.get("options") or {}
    hand = str(opts.get("hand") or "preset:neat").strip()
    paper_raw = str(opts.get("paper") or "ruled_cream").strip()

    try:
        hand_resolved = h_env.resolve_hand(hand)
    except h_env.UserError as e:
        raise ApiError("HAND_NOT_FOUND", e.msg, status_code=400, hint=e.hint)

    try:
        paper_resolved = h_env.resolve_paper(paper_raw)
    except h_env.UserError as e:
        raise ApiError("PAPER_NOT_FOUND", e.msg, status_code=400, hint=e.hint)

    # Accept either looks: [...] or look: "pdf" (plus optional exportLooks)
    looks_raw = opts.get("looks")
    if looks_raw is None:
        single_look = opts.get("look")
        looks_list = [single_look] if single_look else ["pdf", "ipad"]
    elif isinstance(looks_raw, str):
        looks_list = looks_raw.split()
    else:
        looks_list = list(looks_raw)
    looks_list = [str(l).strip().lower() for l in looks_list if l]
    if not looks_list:
        looks_list = ["pdf", "ipad"]
    bad_looks = [l for l in looks_list if l not in VALID_LOOKS]
    if bad_looks:
        raise ApiError("INVALID_REQUEST", f"不支持的输出样式：{', '.join(bad_looks)}")

    # Warn/reject pure physical render on screen_only dark papers
    screen_only = bool(PAPERS.get(paper_resolved, {}).get("screen_only"))
    if screen_only and all(l not in ("ipad", "pdf") for l in looks_list):
        raise ApiError(
            "SCREEN_ONLY_CONFLICT",
            f"纸张 “{paper_resolved}” 为深色屏幕模板，仅支持 pdf / ipad 样式，不能输出照片或扫描件。",
            status_code=400,
            hint="请切换为浅色纸张，或将样式改为 pdf / ipad。",
        )

    pen = str(opts.get("pen") or "gel").strip().lower()
    ink = opts.get("ink")
    if "-" in pen and pen.split("-", 1)[0] in VALID_PENS:
        pen, ink2 = pen.split("-", 1)
        ink = ink or ink2
    if pen not in VALID_PENS:
        raise ApiError("INVALID_REQUEST", f"不支持的笔型：{pen}")

    if ink is not None and str(ink).strip() != "":
        ink_str = str(ink).strip()
        if ink_str.startswith("#"):
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", ink_str):
                raise ApiError("INVALID_REQUEST", f"无效的十六进制墨色：{ink_str}")
        elif "," in ink_str:
            parts = ink_str.split(",")
            if len(parts) != 3 or not all(p.strip().isdigit() and 0 <= int(p.strip()) <= 255 for p in parts):
                raise ApiError("INVALID_REQUEST", f"无效的 RGB 墨色：{ink_str}")
        elif ink_str not in VALID_INKS and ink_str != "auto":
            raise ApiError("INVALID_REQUEST", f"不支持的墨色名称：{ink_str}")
        ink = ink_str
    else:
        ink = None

    pen_width = float(opts.get("penWidth", opts.get("pen_width", 1.0)))
    if not (0.3 <= pen_width <= 3.0):
        raise ApiError("INVALID_REQUEST", "笔粗细倍数需在 0.3 到 3.0 之间。")

    messy = float(opts.get("messy", 1.0))
    if not (0.0 <= messy <= 3.0):
        raise ApiError("INVALID_REQUEST", "messy 需在 0.0 到 3.0 之间。")

    use_split = opts.get("useSplitMessy")
    messy_text = opts.get("messyText", opts.get("messy_text"))
    messy_math = opts.get("messyMath", opts.get("messy_math"))
    if use_split is False:
        messy_text, messy_math = None, None
    if messy_text is not None:
        messy_text = max(0.0, min(3.0, float(messy_text)))
    if messy_math is not None:
        messy_math = max(0.0, min(3.0, float(messy_math)))

    desk_raw = opts.get("desk") or opts.get("background")
    desk = DESK_ALIASES.get(str(desk_raw), str(desk_raw)) if desk_raw else None
    stock = opts.get("stock") or None
    deform = opts.get("deform") or None
    light = opts.get("light") or None
    scan_mode = str(opts.get("scanMode", opts.get("scan_mode", "color")) or "color")
    figure_style = str(opts.get("figureStyle", opts.get("figure_style", "freehand")) or "freehand")
    engine = str(opts.get("engine") or "tex")

    for val, allowed, label in (
        (desk, VALID_DESKS, "桌面背景"),
        (stock, VALID_STOCKS, "纸张材质"),
        (deform, VALID_DEFORMS, "纸张形变"),
        (light, VALID_LIGHTS, "光照条件"),
        (scan_mode, VALID_SCAN_MODES, "扫描滤镜"),
        (figure_style, {"freehand", "ruler"}, "绘图风格"),
        (engine, {"tex", "mathtext"}, "公式引擎"),
    ):
        if val and val not in allowed:
            raise ApiError("INVALID_REQUEST", f"不支持的{label}：{val}")

    pages = opts.get("pages", opts.get("maxPages"))
    if pages is not None:
        pages = max(1, int(pages))

    strikeouts = float(opts.get("strikeouts", 0.0))
    if not (0.0 <= strikeouts <= 1.0):
        raise ApiError("INVALID_REQUEST", "涂改比例需在 0.0 到 1.0 之间。")

    # Preflight runtime dependencies
    if engine == "tex":
        if not discover_pandoc(config):
            raise ApiError("PANDOC_ERROR", "找不到 pandoc：请检查内置 pypandoc_binary 或设置 FN_PANDOC。")
        if not discover_texbin(config):
            raise ApiError(
                "TEX_NOT_FOUND",
                "找不到 XeLaTeX（xelatex / kpsewhich）：公式与图形需要 XeLaTeX 排版。",
                hint="请检查内置 TinyTeX 是否就绪，或在「设置与环境」中指定 FN_TEXBIN 目录。",
            )
    miss_data = h_env.missing_files(h_env.RENDER_DATA)
    if miss_data:
        raise ApiError(
            "DATA_PACK_MISSING",
            "缺少预设字迹与数学符号基础数据包。",
            hint="请先在「设置与环境」下载或导入 holograph-data-v1.tar.gz（约 211 MB）。",
            details={"missingFiles": [m[0] for m in miss_data]},
        )

    return {
        "content": content,
        "format": fmt,
        "stem": _safe_stem(payload.get("filename") or payload.get("title")),
        "baseDir": payload.get("baseDir"),
        "hand": hand,
        "handResolved": hand_resolved,
        "paper": paper_resolved,
        "looks": looks_list,
        "pen": pen,
        "ink": ink,
        "penWidth": pen_width,
        "desk": desk,
        "stock": stock,
        "deform": deform,
        "light": light,
        "scanMode": scan_mode,
        "messy": messy,
        "messyText": messy_text,
        "messyMath": messy_math,
        "header": opts.get("header") or "",
        "pageNumbers": bool(opts.get("pageNumbers", opts.get("page_numbers", False))),
        "strikeouts": strikeouts,
        "figureStyle": figure_style,
        "pages": pages,
        "seed": int(opts.get("seed", 1)),
        "engine": engine,
        "noCalib": bool(opts.get("noCalib", opts.get("no_calib", False))),
    }


def _build_render_result(job_id: str, raw: dict[str, Any]) -> dict[str, Any]:
    page_count = int(raw.get("pageCount", 0))
    page_files: dict[str, Any] = raw.get("pageFiles") or {}
    looks_rendered: list[str] = raw.get("looksRendered") or []
    primary_look = looks_rendered[0] if looks_rendered else "pdf"

    artifacts_pages: list[dict[str, Any]] = []
    flat_pages: list[dict[str, Any]] = []
    for pno in range(1, page_count + 1):
        pdict = page_files.get(str(pno)) or page_files.get(pno) or {}
        entry: dict[str, Any] = {"page": pno}
        for lk in ("pdf", "ipad", "photo", "scan", "scanapp"):
            if lk in pdict:
                entry[f"{lk}Url"] = f"/api/v1/render/{job_id}/pages/{pno}/{lk}"
                entry[f"{lk}ThumbUrl"] = f"/api/v1/render/{job_id}/pages/{pno}/{lk}?thumb=1"
            else:
                entry[f"{lk}Url"] = None
        artifacts_pages.append(entry)

        chosen = pdict.get(primary_look) or (next(iter(pdict.values())) if pdict else {})
        chosen_lk = primary_look if primary_look in pdict else (next(iter(pdict.keys())) if pdict else primary_look)
        flat_pages.append(
            {
                "pageNumber": pno,
                "look": chosen_lk,
                "url": f"/api/v1/render/{job_id}/pages/{pno}/{chosen_lk}" if chosen else None,
                "thumbUrl": f"/api/v1/render/{job_id}/pages/{pno}/{chosen_lk}?thumb=1" if chosen else None,
                "mimeType": chosen.get("mimeType", "image/png"),
                "widthPx": chosen.get("widthPx"),
                "heightPx": chosen.get("heightPx"),
            }
        )

    pdf_artifact = (
        {"url": f"/api/v1/render/{job_id}/pdf", "sizeBytes": raw.get("pdfSizeBytes", 0)}
        if raw.get("pdfFile")
        else None
    )

    warnings = [d["message"] for d in raw.get("diagnostics", []) if d.get("severity") in ("warning", "error")]

    return {
        "jobId": job_id,
        "mode": "live",
        "pageCount": page_count,
        "elapsedMs": raw.get("elapsedMs", 0),
        "durationSec": raw.get("durationSec", 0.0),
        "handResolved": raw.get("handResolved"),
        "paperResolved": raw.get("paperResolved"),
        "looksRendered": looks_rendered,
        "diagnostics": raw.get("diagnostics", []),
        "warnings": warnings,
        "pages": flat_pages,
        "outputFiles": [Path(f).name for f in raw.get("rawFiles", [])],
        "artifacts": {
            "pdf": pdf_artifact,
            "pages": artifacts_pages,
        },
        "_internal": {
            "outDir": raw.get("_outDir"),
            "pdfFile": raw.get("pdfFile"),
            "pageFiles": page_files,
            "rawFiles": raw.get("rawFiles", []),
        },
    }


def start_render_job(
    config: StudioConfig,
    jobs: JobManager,
    payload: dict[str, Any],
    *,
    token: str | None = None,
) -> JobRecord:
    norm = normalize_render_request(config, payload)
    job = jobs.create("render", total_steps=4, stage_label="准备渲染任务...")

    job_dir = config.renders_cache_dir / job.job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    spec_path = job_dir / "spec.json"
    result_path = job_dir / "result.json"

    worker_spec = {
        **norm,
        "config": config.serialize_for_worker(),
        "outDir": str(job_dir),
        "resultPath": str(result_path),
    }
    spec_path.write_text(json.dumps(worker_spec, ensure_ascii=False, indent=2), encoding="utf-8")

    def _work(rec: JobRecord) -> None:
        env = dict(os.environ)
        env["HOLOGRAPH_DATA_ROOT"] = str(config.data_root)
        env["HOLOGRAPH_VENDOR_DIR"] = str(config.vendor_dir)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        cmd = [sys.executable, "-m", "holograph_studio_server.worker_render", "--spec", str(spec_path)]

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
        jobs.register_process(rec, proc)
        last_worker_err: dict[str, Any] | None = None
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.rstrip("\r\n")
            if line.startswith("@@PROGRESS "):
                try:
                    p = json.loads(line[11:])
                    jobs.update_progress(
                        rec,
                        stage=p.get("stage"),
                        stage_label=p.get("stageLabel"),
                        progress=p.get("progress"),
                        step=p.get("step"),
                        total_steps=p.get("totalSteps"),
                    )
                except Exception:
                    pass
            elif line.startswith("@@LOG "):
                try:
                    lg = json.loads(line[6:])
                    jobs.append_log(rec, lg.get("line", ""), level=lg.get("level", "info"))
                except Exception:
                    jobs.append_log(rec, line)
            elif line.startswith("@@ERROR "):
                try:
                    last_worker_err = json.loads(line[8:])
                except Exception:
                    pass
            else:
                jobs.append_log(rec, line)

        rc = proc.wait()
        jobs.register_process(rec, None)
        if rec.cancel_event.is_set():
            raise ApiError("JOB_CANCELLED", "渲染已取消")
        if rc != 0 or not result_path.is_file():
            if last_worker_err:
                raise ApiError(
                    last_worker_err.get("code", "RENDER_FAILED"),
                    last_worker_err.get("message", "渲染失败"),
                    hint=last_worker_err.get("hint"),
                )
            raise ApiError("RENDER_FAILED", f"渲染子进程异常退出（退出码 {rc}）。")

        raw_res = json.loads(result_path.read_text(encoding="utf-8"))
        raw_res["_outDir"] = str(job_dir)
        jobs.mark_succeeded(rec, _build_render_result(rec.job_id, raw_res))

    jobs.start_thread(job, _work)
    return job


def resolve_render_artifact(config: StudioConfig, jobs: JobManager, job_id: str, kind: str, page: int | None = None, *, thumb: bool = False) -> tuple[Path, str]:
    """Return (file_path, media_type) for a rendered PDF or page PNG/JPG preview."""
    job = jobs.get(job_id)
    if job is None or job.kind != "render":
        raise ApiError("JOB_NOT_FOUND", f"找不到渲染任务 {job_id}。", status_code=404)
    if job.status != "succeeded" or not job.result:
        raise ApiError("INVALID_REQUEST", f"渲染任务 {job_id} 尚未完成（当前状态：{job.status}）。", status_code=409)

    internal = job.result.get("_internal") or {}
    out_dir = Path(internal.get("outDir") or (config.renders_cache_dir / job_id))

    if kind == "pdf_file":
        pdf_name = internal.get("pdfFile")
        if not pdf_name:
            raise ApiError("JOB_NOT_FOUND", "本次渲染未生成 PDF 文件。", status_code=404)
        p = out_dir / pdf_name
        if not p.is_file():
            raise ApiError("JOB_NOT_FOUND", "PDF 文件已不存在。", status_code=404)
        return p, "application/pdf"

    assert page is not None
    page_files = internal.get("pageFiles") or {}
    pdict = page_files.get(str(page)) or page_files.get(page)
    if not pdict or kind not in pdict:
        raise ApiError("JOB_NOT_FOUND", f"找不到第 {page} 页的 {kind} 样式预览。", status_code=404)
    entry = pdict[kind]
    fname = entry["thumb"] if thumb and entry.get("thumb") else entry["file"]
    p = out_dir / fname
    if not p.is_file():
        raise ApiError("JOB_NOT_FOUND", f"预览文件 {fname} 已不存在。", status_code=404)
    mime = "image/png" if thumb else entry.get("mimeType", "image/png")
    return p, mime


def export_render_outputs(
    config: StudioConfig,
    jobs: JobManager,
    job_id: str,
    *,
    target_dir: str | None = None,
    stem: str | None = None,
    looks: list[str] | None = None,
    fmt: str | None = None,
) -> dict[str, Any]:
    """Copy rendered output files to user-chosen destination directory."""
    job = jobs.get(job_id)
    if job is None or job.kind != "render":
        raise ApiError("JOB_NOT_FOUND", f"找不到渲染任务 {job_id}。", status_code=404)
    if job.status != "succeeded" or not job.result:
        raise ApiError("INVALID_REQUEST", "渲染任务尚未完成。", status_code=409)

    internal = job.result.get("_internal") or {}
    raw_files = [Path(f) for f in internal.get("rawFiles", []) if Path(f).is_file()]
    if not raw_files:
        raise ApiError("JOB_NOT_FOUND", "没有可导出的渲染产物。", status_code=404)

    dest_dir = Path(target_dir).expanduser().resolve() if target_dir else config.output_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    custom_stem = _safe_stem(stem) if stem else None

    wanted_looks = set(looks) if looks else None
    written: list[str] = []
    for src in raw_files:
        is_pdf = src.suffix.lower() == ".pdf"
        if fmt == "pdf" and not is_pdf:
            continue
        if fmt == "png" and src.suffix.lower() != ".png":
            continue
        if fmt == "jpg" and src.suffix.lower() not in (".jpg", ".jpeg"):
            continue
        if wanted_looks is not None:
            if is_pdf and "pdf" not in wanted_looks:
                continue
            if not is_pdf and not any(f"_{lk}." in src.name for lk in wanted_looks):
                continue

        if custom_stem:
            if is_pdf:
                dst_name = f"{custom_stem}.pdf"
            else:
                suffix_match = re.search(r"(_\d+_[a-z]+\.(?:png|jpg))$", src.name)
                dst_name = f"{custom_stem}{suffix_match.group(1)}" if suffix_match else src.name
        else:
            dst_name = src.name
        dst = dest_dir / dst_name
        shutil.copy2(src, dst)
        written.append(str(dst))

    if not written:
        # Fallback: copy all available raw files if format filter matched none (e.g., png export from pdf preview)
        for src in raw_files:
            dst = dest_dir / src.name
            shutil.copy2(src, dst)
            written.append(str(dst))

    return {"writtenFiles": written, "files": written, "targetDir": str(dest_dir)}
