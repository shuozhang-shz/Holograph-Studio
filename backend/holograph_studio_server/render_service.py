"""Render job orchestration, validation, artifact lookup, and file export."""

from __future__ import annotations

import json
import math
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
VALID_HEADER_ALIGNS = {"left", "center", "right", "custom"}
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

    header_align = str(opts.get("headerAlign", opts.get("header_align", "right")) or "right").strip().lower()
    if header_align not in VALID_HEADER_ALIGNS:
        raise ApiError("INVALID_REQUEST", f"不支持的表头位置：{header_align}，可选 left | center | right | custom。")

    header_pos_raw = opts.get("headerPos", opts.get("header_pos"))
    header_pos: dict[str, float] | None = None
    if header_pos_raw is not None:
        if not isinstance(header_pos_raw, dict) or "x" not in header_pos_raw or "y" not in header_pos_raw:
            raise ApiError("INVALID_REQUEST", "headerPos 必须为包含数值 x 和 y 的对象（0.0 到 1.0）。")
        try:
            hx = float(header_pos_raw["x"])
            hy = float(header_pos_raw["y"])
        except (TypeError, ValueError):
            raise ApiError("INVALID_REQUEST", "headerPos.x 与 headerPos.y 必须为有效数值。")
        if not (math.isfinite(hx) and math.isfinite(hy) and 0.0 <= hx <= 1.0 and 0.0 <= hy <= 1.0):
            raise ApiError("INVALID_REQUEST", "headerPos 坐标需在 [0.0, 1.0] 范围内。")
        header_pos = {"x": hx, "y": hy}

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
        "headerAlign": header_align,
        "headerPos": header_pos,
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
        "headerAlign": raw.get("headerAlign", "right"),
        "headerPos": raw.get("headerPos"),
        "headerBox": raw.get("headerBox"),
        "headerAnchors": raw.get("headerAnchors"),
        "headerUsedFormFields": bool(raw.get("headerUsedFormFields", False)),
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


def _write_export_file(src: Path, dst: Path, *, convert_to_jpg: bool = False) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if convert_to_jpg:
        from PIL import Image

        with Image.open(src) as im:
            im.convert("RGB").save(dst, format="JPEG", quality=92, optimize=True)
        return
    if src.resolve() != dst.resolve():
        shutil.copy2(src, dst)


def export_render_outputs(
    config: StudioConfig,
    jobs: JobManager,
    job_id: str,
    *,
    target_path: str | None = None,
    target_dir: str | None = None,
    file_name: str | None = None,
    stem: str | None = None,
    looks: list[str] | None = None,
    fmt: str | None = None,
) -> dict[str, Any]:
    """Copy/save rendered output files to an exact Save As targetPath or legacy targetDir/stem."""
    job = jobs.get(job_id)
    if job is None or job.kind != "render":
        raise ApiError("JOB_NOT_FOUND", f"找不到渲染任务 {job_id}。", status_code=404)
    if job.status != "succeeded" or not job.result:
        raise ApiError("INVALID_REQUEST", "渲染任务尚未完成。", status_code=409)

    internal = job.result.get("_internal") or {}
    out_dir = Path(internal.get("outDir") or (config.renders_cache_dir / job_id))
    raw_files = [Path(f) for f in internal.get("rawFiles", []) if Path(f).is_file()]
    page_files = internal.get("pageFiles") or {}
    if not raw_files and not page_files:
        raise ApiError("JOB_NOT_FOUND", "没有可导出的渲染产物。", status_code=404)

    norm_fmt = str(fmt).strip().lower() if fmt else None
    if norm_fmt == "jpeg":
        norm_fmt = "jpg"
    if norm_fmt not in (None, "pdf", "png", "jpg", "all"):
        raise ApiError("INVALID_REQUEST", f"不支持的导出格式：{fmt}，可选 pdf | png | jpg | all。")

    exact_target: Path | None = None
    if target_path and str(target_path).strip():
        tp = Path(str(target_path).strip()).expanduser().resolve()
        if tp.is_dir():
            dest_dir = tp
            custom_stem = _safe_stem(stem) if stem else None
        else:
            dest_dir = tp.parent
            exact_target = tp
            custom_stem = _safe_stem(stem) if stem else (tp.stem or "document")
            if norm_fmt is None:
                suf = tp.suffix.lower()
                if suf == ".pdf":
                    norm_fmt = "pdf"
                elif suf == ".png":
                    norm_fmt = "png"
                elif suf in (".jpg", ".jpeg"):
                    norm_fmt = "jpg"
                else:
                    norm_fmt = "all"
    elif file_name and str(file_name).strip():
        dest_dir = Path(target_dir).expanduser().resolve() if target_dir else config.output_dir
        safe_fn = Path(str(file_name).strip()).name
        exact_target = dest_dir / safe_fn
        custom_stem = _safe_stem(stem) if stem else (exact_target.stem or "document")
        if norm_fmt is None:
            suf = exact_target.suffix.lower()
            if suf == ".pdf":
                norm_fmt = "pdf"
            elif suf == ".png":
                norm_fmt = "png"
            elif suf in (".jpg", ".jpeg"):
                norm_fmt = "jpg"
            else:
                norm_fmt = "all"
    else:
        dest_dir = Path(target_dir).expanduser().resolve() if target_dir else config.output_dir
        custom_stem = _safe_stem(stem) if stem else None

    dest_dir.mkdir(parents=True, exist_ok=True)
    wanted_looks = {str(l).strip().lower() for l in looks if l} if looks else None

    # Parse available raw artifacts into structured items: (path, kind, page_no, look_name, convert_to_jpg)
    parsed_raw: list[tuple[Path, str, int | None, str, bool]] = []
    for src in raw_files:
        suf = src.suffix.lower()
        if suf == ".pdf":
            parsed_raw.append((src, "pdf", None, "pdf", False))
        else:
            m = re.search(r"_(\d+)_([a-z]+)\.(png|jpg|jpeg)$", src.name, flags=re.IGNORECASE)
            pno = int(m.group(1)) if m else 1
            lk = m.group(2).lower() if m else ("ipad" if suf == ".png" else "photo")
            kind = "png" if suf == ".png" else "jpg"
            parsed_raw.append((src, kind, pno, lk, False))

    def _pdf_preview_png_items() -> list[tuple[Path, str, int | None, str, bool]]:
        items: list[tuple[Path, str, int | None, str, bool]] = []
        for pkey in sorted(page_files.keys(), key=lambda k: int(k)):
            pdict = page_files[pkey] or {}
            entry = pdict.get("pdf")
            if entry and entry.get("file"):
                fp = out_dir / entry["file"]
                if fp.is_file():
                    items.append((fp, "png", int(pkey), "pdf", False))
        return items

    selected: list[tuple[Path, str, int | None, str, bool]] = []
    if norm_fmt == "pdf":
        selected = [it for it in parsed_raw if it[1] == "pdf"]
        if not selected:
            raise ApiError("FORMAT_NOT_RENDERED", "当前渲染结果不包含矢量 PDF，请先勾选或切换到矢量 PDF 样式后再导出。", status_code=400)
    elif norm_fmt == "png":
        selected = [it for it in parsed_raw if it[1] == "png" and (wanted_looks is None or it[3] in wanted_looks)]
        if not selected and (wanted_looks is None or "pdf" in wanted_looks or "ipad" in wanted_looks):
            selected = _pdf_preview_png_items()
        if not selected:
            raise ApiError("FORMAT_NOT_RENDERED", "当前渲染结果没有可导出的 PNG 页面，请先渲染高清 PNG 或 PDF 后再导出。", status_code=400)
        selected.sort(key=lambda it: (it[3], it[2] or 0))
    elif norm_fmt == "jpg":
        selected = [it for it in parsed_raw if it[1] == "jpg" and (wanted_looks is None or it[3] in wanted_looks)]
        if not selected:
            # If user requested generic JPG export (without forcing an unrendered physical look), convert PNG cleanly to JPEG
            if wanted_looks is None or wanted_looks <= {"ipad", "pdf"}:
                png_pool = [it for it in parsed_raw if it[1] == "png"] or _pdf_preview_png_items()
                selected = [(it[0], "jpg", it[2], it[3], True) for it in png_pool]
            if not selected:
                raise ApiError("FORMAT_NOT_RENDERED", "当前渲染结果未包含所选 JPG 样式（如纸质照片 / 扫描件），请切换样式重新渲染后再导出。", status_code=400)
        selected.sort(key=lambda it: (it[3], it[2] or 0))
    else:
        # "all" or None
        selected = [it for it in parsed_raw if wanted_looks is None or it[3] in wanted_looks]
        if not selected:
            selected = list(parsed_raw)

    written: list[str] = []
    if exact_target is not None:
        base_stem = exact_target.stem or "document"
        if norm_fmt in ("pdf", "png", "jpg") and len(selected) == 1:
            src, _kind, _pno, _lk, conv = selected[0]
            dst = exact_target
            if not dst.suffix:
                dst = dst.with_suffix(".pdf" if norm_fmt == "pdf" else ".png" if norm_fmt == "png" else ".jpg")
            _write_export_file(src, dst, convert_to_jpg=conv)
            written.append(str(dst))
        elif norm_fmt in ("png", "jpg") and len(selected) > 1:
            ext = exact_target.suffix.lower() if exact_target.suffix.lower() in (".png", ".jpg", ".jpeg") else (".png" if norm_fmt == "png" else ".jpg")
            distinct_looks = {it[3] for it in selected}
            for idx, (src, _kind, pno, lk, conv) in enumerate(selected, start=1):
                num = pno if pno is not None else idx
                dst_name = f"{base_stem}_{num}{ext}" if len(distinct_looks) == 1 else f"{base_stem}_{lk}_{num}{ext}"
                dst = dest_dir / dst_name
                _write_export_file(src, dst, convert_to_jpg=conv)
                written.append(str(dst))
        else:
            # Multi-format "all" Save As: <stem>.pdf + <stem>_p<n>.png + <stem>_<look>_p<n>.jpg
            img_looks_by_kind: dict[str, set[str]] = {}
            for _src, kind, _pno, lk, _conv in selected:
                if kind != "pdf":
                    img_looks_by_kind.setdefault(kind, set()).add(lk)
            for idx, (src, kind, pno, lk, conv) in enumerate(selected, start=1):
                if kind == "pdf":
                    dst_name = f"{base_stem}.pdf"
                else:
                    num = pno if pno is not None else idx
                    ext = ".jpg" if (conv or src.suffix.lower() in (".jpg", ".jpeg")) else ".png"
                    if len(img_looks_by_kind.get(kind, set())) == 1 and lk in ("ipad", "pdf"):
                        dst_name = f"{base_stem}_p{num}{ext}"
                    else:
                        dst_name = f"{base_stem}_{lk}_p{num}{ext}"
                dst = dest_dir / dst_name
                _write_export_file(src, dst, convert_to_jpg=conv)
                written.append(str(dst))
    else:
        for src, kind, _pno, _lk, conv in selected:
            if custom_stem:
                if kind == "pdf":
                    dst_name = f"{custom_stem}.pdf"
                else:
                    suffix_match = re.search(r"(_\d+_[a-z]+\.(?:png|jpg|jpeg))$", src.name, flags=re.IGNORECASE)
                    if suffix_match:
                        dst_name = f"{custom_stem}{suffix_match.group(1)}"
                        if conv:
                            dst_name = str(Path(dst_name).with_suffix(".jpg"))
                    else:
                        dst_name = str(Path(src.name).with_suffix(".jpg")) if conv else src.name
            else:
                dst_name = str(Path(src.name).with_suffix(".jpg")) if conv else src.name
            dst = dest_dir / dst_name
            _write_export_file(src, dst, convert_to_jpg=conv)
            written.append(str(dst))

    primary_path = written[0] if written else str(dest_dir)
    saved_dir = str(Path(primary_path).parent) if written else str(dest_dir)
    return {
        "files": written,
        "writtenFiles": written,
        "primaryPath": primary_path,
        "savedDir": saved_dir,
        "targetDir": saved_dir,
        "count": len(written),
    }
