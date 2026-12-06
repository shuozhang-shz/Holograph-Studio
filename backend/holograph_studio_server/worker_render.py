"""Isolated worker subprocesses for rendering (`worker_render`) and GPU profiling (`worker_profile`).

Running upstream modules inside short-lived subprocesses isolates module-level globals
(p1.formula.ENGINE, p6.texmath._DEFAULT, p1.page.PAPERS['blank']), guarantees clean
cancellation via process termination, and immediately releases OpenCV/NumPy/CUDA memory.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from .config import StudioConfig
from .runtime_shim import apply_upstream_shims, set_active_header_layout


def _emit(event: str, payload: dict[str, Any], out_stream: Any = None) -> None:
    target = out_stream if out_stream is not None else sys.stdout
    while isinstance(target, _LineCapturingStream):
        target = target._out_stream
    target.write(f"@@{event} " + json.dumps(payload, ensure_ascii=False) + "\n")
    target.flush()


class _LineCapturingStream(io.TextIOBase):
    """Forward upstream print() output as structured worker logs & diagnostics without recursing."""

    def __init__(self, diagnostics: list[dict[str, Any]], out_stream: Any = None) -> None:
        self._buf = ""
        self._diagnostics = diagnostics
        self._out_stream = out_stream if out_stream is not None else (sys.__stdout__ or sys.stdout)

    def write(self, s: str) -> int:
        self._buf += s
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._handle(line)
        return len(s)

    def flush(self) -> None:
        if self._buf:
            self._handle(self._buf)
            self._buf = ""

    def _handle(self, line: str) -> None:
        t = line.strip()
        if not t:
            return
        level = "info"
        if t.startswith("TeX error:") or t.startswith("TeX could not set"):
            level = "warn"
            self._diagnostics.append({"severity": "warning", "kind": "tex", "message": t})
        elif t.startswith("figure not drawn:"):
            level = "warn"
            self._diagnostics.append({"severity": "warning", "kind": "figure", "message": t})
        elif "borrowed from another preset" in t or "借用了另一套预设字迹" in t:
            level = "warn"
            self._diagnostics.append({"severity": "warning", "kind": "borrowed_cjk", "message": t})
        elif "cannot write:" in t or "left out:" in t or "先跳过：" in t:
            level = "warn"
            self._diagnostics.append({"severity": "warning", "kind": "missing_cjk", "message": t})
        elif t.startswith("warning:"):
            if "The `fitz` API is deprecated" in t:
                level = "info"
            else:
                level = "warn"
                kind = "screen_only" if "exists only on a screen" in t else "general"
                self._diagnostics.append({"severity": "warning", "kind": kind, "message": t})
        _emit("LOG", {"level": level, "line": t}, out_stream=self._out_stream)


def _make_thumbnail(src_img: Path, dst_thumb: Path, max_w: int = 420) -> tuple[int, int]:
    from PIL import Image

    with Image.open(src_img) as im:
        w, h = im.size
        scale = min(1.0, max_w / max(w, 1))
        tw, th = max(1, int(w * scale)), max(1, int(h * scale))
        im.resize((tw, th), Image.LANCZOS).save(dst_thumb, format="PNG", optimize=True)
        return w, h


def _rasterize_pdf_previews(pdf_path: Path, out_dir: Path, stem: str) -> list[dict[str, Any]]:
    """Render vector PDF pages to crisp PNGs + thumbnails via PyMuPDF for WebView2/WKWebView preview."""
    import pymupdf

    pages_info: list[dict[str, Any]] = []
    with pymupdf.open(str(pdf_path)) as doc:
        for idx, page in enumerate(doc):
            pno = idx + 1
            # 180 DPI preview (fast & crisp on HiDPI WebView without needing native PDF plugin)
            pix = page.get_pixmap(dpi=180, alpha=False)
            prev_path = out_dir / f"{stem}_{pno}_pdfpreview.png"
            pix.save(str(prev_path))
            thumb_path = out_dir / f"{stem}_{pno}_pdfpreview_thumb.png"
            _make_thumbnail(prev_path, thumb_path)
            pages_info.append(
                {
                    "page": pno,
                    "previewFile": prev_path.name,
                    "thumbFile": thumb_path.name,
                    "widthPx": pix.width,
                    "heightPx": pix.height,
                }
            )
    return pages_info


def run_render_spec(spec_path: Path) -> int:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    cfg_raw = spec["config"]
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

    diagnostics: list[dict[str, Any]] = []
    orig_stdout = sys.stdout
    capture = _LineCapturingStream(diagnostics, out_stream=orig_stdout)

    t0 = time.monotonic()
    _emit("PROGRESS", {"stage": "preparing", "stageLabel": "正在加载字迹档案与渲染配置...", "progress": 0.10, "step": 1, "totalSteps": 4}, out_stream=orig_stdout)

    import holograph.env as h_env
    import p3.write as W
    from p3.auto import is_cjk

    hand_resolved = h_env.resolve_hand(spec["hand"])
    paper_resolved = h_env.resolve_paper(spec["paper"])
    looks: list[str] = spec["looks"]
    engine: str = spec.get("engine", "tex")

    if engine == "tex":
        h_env.check_pandoc()
        h_env.check_tex()
    h_env.need_files(h_env.RENDER_DATA, "写字")

    # Borrow/skip graceful ensure wrapper (mirrors holograph.cli.run_write)
    orig_ensure = W.Profile.ensure

    def safe_ensure(self, chars, *args, **kw):
        need = sorted(c for c in chars if is_cjk(c) and c not in self.gen["own_cjk"] and not self.gen["cjk"].get(c))
        if not need:
            return []
        why = None
        if h_env.gpu_ok():
            try:
                h_env.need_sdt()
                h_env.need_files(h_env.GEN_DATA, "生成新汉字")
                return orig_ensure(self, chars, *args, **kw)
            except h_env.UserError as e:
                why = e.msg
        got = self.borrow(need)
        if got:
            print(f"提示：这套字迹的字库里没有 {''.join(sorted(got))}，借用了另一套预设字迹的写法。", flush=True)
        left = [c for c in need if c not in got]
        if left:
            print(f"提示：{why or '没有可用的 GPU'}，下面 {len(left)} 个汉字哪套字迹里都没有，先跳过：{''.join(left)}", flush=True)
        return left

    W.Profile.ensure = safe_ensure
    try:
        sys.stdout = capture
        mt = spec["messyText"] if spec.get("messyText") is not None else spec["messy"]
        mm = spec["messyMath"] if spec.get("messyMath") is not None else spec["messy"]
        prof = W.Profile(hand_resolved, use_calib=not spec.get("noCalib", False), messy=(mt, mm))

        sys.stdout = orig_stdout
        _emit("PROGRESS", {"stage": "typesetting", "stageLabel": "正在使用 XeLaTeX 排版公式与绘制笔画...", "progress": 0.35, "step": 2, "totalSteps": 4}, out_stream=orig_stdout)
        sys.stdout = capture

        out_dir = Path(spec["outDir"])
        out_dir.mkdir(parents=True, exist_ok=True)
        out_prefix = str(out_dir / spec["stem"])

        ink_val = spec.get("ink")
        if isinstance(ink_val, str) and ink_val.startswith("#") and len(ink_val) == 7:
            ink_val = tuple(int(ink_val[i : i + 2], 16) for i in (1, 3, 5))
        elif isinstance(ink_val, str) and "," in ink_val:
            ink_val = tuple(int(v.strip()) for v in ink_val.split(","))

        scene = {
            k: v
            for k, v in (
                ("stock", spec.get("stock")),
                ("deform", spec.get("deform")),
                ("background", spec.get("desk")),
                ("light", spec.get("light")),
            )
            if v
        }

        set_active_header_layout(spec.get("headerAlign", "right"), spec.get("headerPos"))
        files, doc = W.write_doc(
            prof,
            spec["content"],
            paper_resolved,
            int(spec.get("seed", 1)),
            out_prefix,
            looks=looks,
            max_pages=spec.get("pages"),
            fmt="latex" if spec.get("format") in ("tex", "latex") else "markdown",
            engine=engine,
            figure_style=spec.get("figureStyle", "freehand"),
            header=spec.get("header") or None,
            page_numbers=bool(spec.get("pageNumbers", False)),
            strike_rate=float(spec.get("strikeouts", 0.0)),
            pen=spec.get("pen", "gel"),
            pen_scale=float(spec.get("penWidth", 1.0)),
            ink=ink_val,
            scene=scene or None,
            scan_mode=spec.get("scanMode", "color"),
            base_dir=spec.get("baseDir") or str(out_dir),
        )
        capture.flush()
    finally:
        set_active_header_layout("right", None)
        sys.stdout = orig_stdout
        W.Profile.ensure = orig_ensure

    _emit("PROGRESS", {"stage": "postprocess", "stageLabel": "正在生成预览图与页面缩略图...", "progress": 0.82, "step": 3, "totalSteps": 4}, out_stream=orig_stdout)

    stem = spec["stem"]
    page_count = len(doc.pages) if doc is not None else 0
    pdf_file: str | None = None
    pdf_size = 0
    pdf_previews: dict[int, dict[str, Any]] = {}
    page_files: dict[int, dict[str, dict[str, Any]]] = {i + 1: {} for i in range(page_count)}

    for fpath_str in files:
        fp = Path(fpath_str)
        if not fp.is_file():
            continue
        if fp.suffix.lower() == ".pdf":
            pdf_file = fp.name
            pdf_size = fp.stat().st_size
            for pinfo in _rasterize_pdf_previews(fp, out_dir, stem):
                pdf_previews[pinfo["page"]] = pinfo
                page_files.setdefault(pinfo["page"], {})["pdf"] = {
                    "file": pinfo["previewFile"],
                    "thumb": pinfo["thumbFile"],
                    "mimeType": "image/png",
                    "widthPx": pinfo["widthPx"],
                    "heightPx": pinfo["heightPx"],
                }
        else:
            m = re.fullmatch(re.escape(stem) + r"_(\d+)_([a-z]+)\.(png|jpg)", fp.name)
            if m:
                pno, lk = int(m.group(1)), m.group(2)
                thumb_name = f"{stem}_{pno}_{lk}_thumb.png"
                w, h = _make_thumbnail(fp, out_dir / thumb_name)
                page_files.setdefault(pno, {})[lk] = {
                    "file": fp.name,
                    "thumb": thumb_name,
                    "mimeType": "image/png" if fp.suffix.lower() == ".png" else "image/jpeg",
                    "widthPx": w,
                    "heightPx": h,
                }

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    header_meta = getattr(doc, "_studio_header_meta", None) if doc is not None else None
    result = {
        "pageCount": page_count,
        "elapsedMs": elapsed_ms,
        "durationSec": round(elapsed_ms / 1000.0, 2),
        "handResolved": hand_resolved,
        "paperResolved": paper_resolved,
        "looksRendered": looks,
        "headerAlign": header_meta["headerAlign"] if header_meta else spec.get("headerAlign", "right"),
        "headerPos": header_meta["headerPos"] if header_meta else spec.get("headerPos"),
        "headerBox": header_meta["headerBox"] if header_meta else None,
        "headerAnchors": header_meta["headerAnchors"] if header_meta else None,
        "headerUsedFormFields": bool(header_meta.get("headerUsedFormFields", False)) if header_meta else False,
        "pdfFile": pdf_file,
        "pdfSizeBytes": pdf_size,
        "pageFiles": page_files,
        "rawFiles": [str(Path(f).resolve()) for f in files],
        "diagnostics": diagnostics,
    }
    Path(spec["resultPath"]).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    _emit("PROGRESS", {"stage": "completed", "stageLabel": "渲染完成", "progress": 1.0, "step": 4, "totalSteps": 4}, out_stream=orig_stdout)
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    args = ap.parse_args()
    try:
        rc = run_render_spec(Path(args.spec))
        sys.exit(rc)
    except Exception as exc:
        err_payload = {
            "code": "TEX_NOT_FOUND" if "xelatex" in str(exc).lower() else "RENDER_FAILED",
            "message": getattr(exc, "msg", str(exc)),
            "hint": getattr(exc, "hint", None),
            "traceback": traceback.format_exc()[-1200:],
        }
        _emit("ERROR", err_payload)
        sys.exit(1)


if __name__ == "__main__":
    main()
