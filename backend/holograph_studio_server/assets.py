"""Asset pack & optional ML/GPU extension manager (preset data-v1, models-v1, PyTorch CUDA, SDT, TinyTeX)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import html as html_lib
import io
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from .catalog import PRESET_HAND_CATALOG
from .config import StudioConfig
from .errors import ApiError
from .jobs import JobManager, JobRecord
from .runtime_shim import (
    configure_isolated_tex_env,
    discover_texbin,
    invalidate_probe_caches,
    no_window_kwargs,
    probe_gpu,
    probe_tex,
)

UPSTREAM_REPO = "Feynman724/holograph"
DATA_TAG = "data-v1"
DATA_FILE = "holograph-data-v1.tar.gz"
DATA_SIZE_BYTES = 211_434_659
DATA_SHA256 = "b63a42d38b47e676635211ed063228839708fc8b8c8b85ef3c1d7dbfba052aac"

MODELS_FILE = "holograph-models-v1.tar.gz"
MODELS_SIZE_BYTES = 119_840_153
MODELS_SHA256 = "2053ba3159e9dde08a6c410fe523bd17b1dcee948843c8aba4703385552c2cc8"

# dailenson/SDT default branch is 'master' (MIT license)
SDT_REPO_ZIP = "https://github.com/dailenson/SDT/archive/refs/heads/master.zip"

# Official dailenson/SDT Google Drive asset IDs (from dailenson/SDT README)
SDT_GDRIVE_ZH_CKPT_ID = "1OAjW463bVgreCuDKT_aT8a94Cx-53ZKu"  # checkpoint-iter199999.pth (273.6 MB)
SDT_GDRIVE_EN_CKPT_ID = "106lMF3PvvciUWjJmxR2qvD9gG2BSFRUG"  # checkpoint-iter91999.pth  (273.6 MB)
SDT_GDRIVE_ZH_DATA_ID = "1-1XO8Mluy0Z9DVCpviWUPKfqZsHJ4f7z"  # CASIA_CHINESE.zip (6.08 GB; Chinese_content.pkl = 1.19 MB via Range)
SDT_GDRIVE_EN_DATA_ID = "1SPpANZ0VxuVRRfwfNw7FUOXRZpPXaT-Y"  # CASIA_ENGLISH.zip (58.5 MB; English_content.pkl = 22.5 KB via Range)

GITHUB_PROXY_PREFIXES = (
    "https://gh-proxy.com/",
    "https://ghfast.top/",
)

PYPI_MIRRORS_CN = (
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://mirrors.aliyun.com/pypi/simple/",
    "https://pypi.org/simple",
)
PYPI_MIRRORS_OFFICIAL = (
    "https://pypi.org/simple",
    "https://pypi.tuna.tsinghua.edu.cn/simple",
)

# Verified compatible (cuda_tag, torch_version, torchvision_version) pairs for Python 3.12 + CUDA 12.x/13.x
TORCH_COMPAT_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("cu128", "2.9.1", "0.24.1"),
    ("cu128", "2.8.0", "0.23.0"),
    ("cu124", "2.6.0", "0.21.0"),
    ("cu124", "2.5.1", "0.20.1"),
)

# Lightweight non-core dependencies required by torch + holograph[gpu,photo] + dailenson/SDT
# (Intentionally excludes numpy & pillow so bundled Python's core scientific stack is never shadowed)
LIGHTWEIGHT_ML_PKGS: tuple[str, ...] = (
    "filelock",
    "fsspec",
    "jinja2",
    "markupsafe",
    "mpmath",
    "networkx",
    "sympy",
    "easydict",
    "einops",
    "pyyaml",
    "lmdb",
    "pillow-heif",
    "six",
)

# Directories inside ml-ext/site-packages that must be purged before installing CUDA torch
_STALE_ML_PREFIXES = (
    "torch",
    "torchvision",
    "functorch",
    "torchgen",
    "numpy",
    "pil",
    "pillow",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _github_candidate_urls(direct_url: str, mirror: str = "auto") -> list[str]:
    m = (mirror or "auto").strip().lower()
    if not direct_url.startswith("https://github.com/"):
        return [direct_url]
    proxied = [f"{p}{direct_url}" for p in GITHUB_PROXY_PREFIXES]
    if m == "cn":
        return [*proxied, direct_url]
    if m == "official":
        return [direct_url]
    return [direct_url, *proxied]


def inspect_assets(config: StudioConfig, *, force_refresh_gpu: bool = False) -> dict[str, Any]:
    """Check preset data pack, render symbols, textures, and granular ML/GPU extension pack status."""
    import holograph.env as h_env

    presets_ready = 0
    for item in PRESET_HAND_CATALOG:
        if h_env.profile_ready(str(config.data_root / "data" / "p3" / f"preset_{item['slug']}")):
            presets_ready += 1

    missing_render: list[str] = []
    for p, _what in h_env.RENDER_DATA:
        alts = p if isinstance(p, tuple) else (p,)
        if not any((config.data_root / a).exists() for a in alts):
            missing_render.append(alts[0])

    tex_dir = Path(config.textures_dir) if config.textures_dir else (config.data_root / "data" / "p9" / "textures")
    textures_ok = tex_dir.is_dir() and any(tex_dir.glob("*.jpg"))

    # ML pack components
    recog_pt = config.data_root / "runs" / "b2" / "recog.pt"
    recog_eval_pt = config.data_root / "runs" / "b2" / "recog_eval.pt"
    freq_json = config.data_root / "data" / "p3" / "casia_char_freq.json"
    recognisers_ready = recog_pt.is_file() and recog_eval_pt.is_file() and freq_json.is_file()

    sdt_dir = config.sdt_dir
    sdt_code_ready = (sdt_dir / "models" / "model.py").is_file() and (sdt_dir / "parse_config.py").is_file()
    sdt_zh_ckpt = sdt_dir / "model_zoo" / "Chinese" / "checkpoint-iter199999.pth"
    sdt_en_ckpt = config.data_root / "data" / "sdt_en" / "checkpoint-iter91999.pth"
    zh_content = config.sdt_data_dir / "CASIA_CHINESE" / "Chinese_content.pkl"
    en_content = config.sdt_data_dir / "CASIA_ENGLISH" / "English_content.pkl"

    sdt_ckpts_ready = sdt_zh_ckpt.is_file() and sdt_en_ckpt.is_file()
    sdt_content_ready = zh_content.is_file() and en_content.is_file()
    sdt_weights_ready = sdt_code_ready and sdt_ckpts_ready and sdt_content_ready

    missing_checkpoints: list[str] = []
    if not recog_pt.is_file():
        missing_checkpoints.append("runs/b2/recog.pt")
    if not recog_eval_pt.is_file():
        missing_checkpoints.append("runs/b2/recog_eval.pt")
    if not freq_json.is_file():
        missing_checkpoints.append("data/p3/casia_char_freq.json")
    if not sdt_code_ready:
        missing_checkpoints.append("sdt/models")
    if not sdt_zh_ckpt.is_file():
        missing_checkpoints.append("sdt/model_zoo/Chinese/checkpoint-iter199999.pth")
    if not sdt_en_ckpt.is_file():
        missing_checkpoints.append("data/sdt_en/checkpoint-iter91999.pth")
    if not zh_content.is_file():
        missing_checkpoints.append("data/sdt/CASIA_CHINESE/Chinese_content.pkl")
    if not en_content.is_file():
        missing_checkpoints.append("data/sdt/CASIA_ENGLISH/English_content.pkl")

    gpu = probe_gpu(config, force_refresh=force_refresh_gpu)
    missing_packages = list(gpu.get("missingPackages") or [])
    if not gpu["cudaAvailable"] and "torch-cuda" not in missing_packages:
        missing_packages.insert(0, "torch-cuda")

    models_installed = bool(recognisers_ready and sdt_weights_ready)
    ml_ready = bool(gpu["cudaAvailable"] and not missing_packages and models_installed)

    if ml_ready:
        reason = "个人字迹训练扩展包已就绪（PyTorch CUDA + 识别器 + SDT 权重完整）。"
    elif not gpu["available"]:
        reason = "未检测到 NVIDIA GPU；本机仅支持预设字迹及导入 .holograph-hand 的 CPU 渲染。"
    elif gpu["torchInstalled"] and not gpu["cudaAvailable"]:
        tv = gpu.get("torchVersion") or "CPU"
        reason = f"检测到当前安装的是 CPU 版 PyTorch（{tv}），请点击一键安装替换为 CUDA 版并补全模型权重。"
    elif not gpu["cudaAvailable"]:
        reason = "尚未安装 CUDA 版 PyTorch 及训练依赖库，点击下方按钮即可一键自动安装。"
    elif missing_packages:
        reason = f"缺少 Python 训练依赖：{', '.join(missing_packages)}。"
    elif not recognisers_ready:
        reason = "PyTorch CUDA 已就绪，还需下载汉字识别器模型包（holograph-models-v1，约 114 MB）。"
    else:
        reason = "PyTorch CUDA 与识别器已就绪，还需下载 SDT 源码与预训练权重。"

    return {
        "presetPackInstalled": presets_ready > 0 and len(missing_render) == 0,
        "presetsReadyCount": presets_ready,
        "presetsTotalCount": len(PRESET_HAND_CATALOG),
        "renderDataReady": len(missing_render) == 0,
        "missingRenderFiles": missing_render,
        "texturesAvailable": textures_ok,
        "gpuAvailable": bool(gpu["available"]),
        "gpuName": gpu["deviceName"],
        "vramMb": gpu["vramMb"],
        "torchInstalled": bool(gpu["torchInstalled"]),
        "torchVersion": gpu.get("torchVersion") or "",
        "cudaAvailable": bool(gpu["cudaAvailable"]),
        "torchCudaReady": bool(gpu["cudaAvailable"]),
        "recognisersReady": recognisers_ready,
        "modelsInstalled": models_installed,
        "sdtCodeReady": sdt_code_ready,
        "sdtWeightsReady": sdt_weights_ready,
        "sdtContentReady": sdt_content_ready,
        "mlPackReady": ml_ready,
        "ready": ml_ready,
        "missingPackages": missing_packages,
        "missingCheckpoints": missing_checkpoints,
        "missingMlFiles": missing_checkpoints,
        "reason": reason,
    }


def _try_parallel_range_download(
    url: str,
    part: Path,
    jobs: JobManager,
    job: JobRecord,
    *,
    label: str,
    prog_start: float,
    prog_end: float,
    step: int | None,
    timeout_sec: int,
    workers: int = 8,
    segment_bytes: int = 8 * 1024 * 1024,
) -> bool:
    """Attempt fast multi-stream HTTP Range download for >= 32 MB files; returns False if server lacks 206."""
    total = 0
    for _ in range(2):
        if job.cancel_event.is_set():
            raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "HolographStudio/0.1.2 (Mozilla/5.0)", "Range": "bytes=0-0"},
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                if getattr(resp, "status", 200) != 206:
                    return False
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "text/html" in ctype:
                    return False
                cr = resp.headers.get("Content-Range") or ""
                m_tot = re.search(r"/(\d+)$", cr)
                if not m_tot:
                    return False
                total = int(m_tot.group(1))
                break
        except ApiError:
            raise
        except Exception:
            return False

    if total < 32 * 1024 * 1024:
        return False

    jobs.append_log(job, f"[{label}] Multi-stream Range download ({workers}x) started for {total / 1e6:.1f} MB")
    with open(part, "wb") as f:
        f.truncate(total)

    segments: list[tuple[int, int]] = []
    off = 0
    while off < total:
        end = min(total - 1, off + segment_bytes - 1)
        segments.append((off, end))
        off = end + 1

    write_lock = threading.Lock()
    prog_lock = threading.Lock()
    got_total = 0
    t0 = time.monotonic()
    last_emit = 0.0
    abort_evt = threading.Event()

    def _emit_progress(delta: int) -> None:
        nonlocal got_total, last_emit
        with prog_lock:
            got_total += delta
            now = time.monotonic()
            if now - last_emit >= 0.25 or got_total >= total:
                dt = max(now - t0, 1e-3)
                mbps = got_total / 1e6 / dt
                frac = max(0.0, min(1.0, got_total / total))
                pct_prog = prog_start + frac * (prog_end - prog_start)
                jobs.update_progress(
                    job,
                    stage="downloading",
                    stage_label=f"{label}: {got_total / 1e6:.1f} / {total / 1e6:.1f} MB ({mbps:.1f} MB/s)",
                    progress=pct_prog,
                    step=step,
                    metrics={"bytesDone": got_total, "bytesTotal": total, "mbPerSec": round(mbps, 2)},
                )
                last_emit = now

    fh = open(part, "r+b")
    try:
        def _download_segment(seg: tuple[int, int]) -> None:
            start, end = seg
            seg_len = end - start + 1
            seg_got = 0
            last_err: Exception | None = None
            for attempt in range(1, 6):
                if job.cancel_event.is_set() or abort_evt.is_set():
                    return
                cur_start = start + seg_got
                if cur_start > end:
                    return
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "HolographStudio/0.1.2 (Mozilla/5.0)",
                        "Range": f"bytes={cur_start}-{end}",
                    },
                )
                try:
                    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                        if getattr(resp, "status", 200) != 206:
                            raise RuntimeError(f"Expected 206, got {getattr(resp, 'status', 200)}")
                        while True:
                            if job.cancel_event.is_set() or abort_evt.is_set():
                                return
                            chunk = resp.read(256 * 1024)
                            if not chunk:
                                break
                            # Trim if server over-delivered
                            remain = seg_len - seg_got
                            if len(chunk) > remain:
                                chunk = chunk[:remain]
                            if not chunk:
                                break
                            with write_lock:
                                fh.seek(start + seg_got)
                                fh.write(chunk)
                            seg_got += len(chunk)
                            _emit_progress(len(chunk))
                    if seg_got == seg_len:
                        return
                    raise IOError(f"Short segment read {seg_got}/{seg_len}")
                except Exception as exc:
                    last_err = exc
                    if attempt < 5:
                        time.sleep(min(3.0, 0.5 * attempt))
            abort_evt.set()
            raise RuntimeError(f"Segment {start}-{end} failed after 5 attempts: {last_err}")

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_download_segment, seg) for seg in segments]
            for fut in as_completed(futs):
                if job.cancel_event.is_set():
                    abort_evt.set()
                    for f in futs:
                        f.cancel()
                    raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
                fut.result()
    finally:
        fh.close()

    if job.cancel_event.is_set():
        raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
    return part.stat().st_size == total


def _stream_download(
    urls: str | list[str],
    dst: Path,
    jobs: JobManager,
    job: JobRecord,
    *,
    label: str,
    prog_start: float = 0.05,
    prog_end: float = 0.80,
    step: int | None = None,
    retries_per_url: int = 4,
    timeout_sec: int = 45,
) -> str:
    """Download file with live MB/s SSE progress, multi-stream Range acceleration, resume on TLS drop, retries, and mirror fallback."""
    url_list = [urls] if isinstance(urls, str) else [u for u in urls if u]
    if not url_list:
        raise ApiError("INVALID_REQUEST", f"{label}：没有可用的下载地址。")

    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(dst.name + ".part")
    last_err: Exception | None = None

    for url in url_list:
        # Reset partial file when switching to a different mirror URL
        if part.exists():
            part.unlink(missing_ok=True)
        jobs.append_log(job, f"[{label}] Connecting: {url}")

        # Fast path: parallel HTTP Range download for large files (>= 32 MB)
        try:
            if _try_parallel_range_download(
                url,
                part,
                jobs,
                job,
                label=label,
                prog_start=prog_start,
                prog_end=prog_end,
                step=step,
                timeout_sec=timeout_sec,
            ):
                os.replace(part, dst)
                jobs.append_log(job, f"[{label}] Completed ({dst.stat().st_size / 1e6:.2f} MB) -> {dst.name}")
                return url
        except ApiError:
            part.unlink(missing_ok=True)
            raise
        except Exception as exc:
            last_err = exc
            jobs.append_log(job, f"[{label}] Multi-stream failed ({exc}); falling back to single-stream resume...", level="warn")
            part.unlink(missing_ok=True)

        for attempt in range(1, retries_per_url + 1):
            if job.cancel_event.is_set():
                part.unlink(missing_ok=True)
                raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)

            resume_from = part.stat().st_size if part.is_file() else 0
            headers = {"User-Agent": "HolographStudio/0.1.2 (Mozilla/5.0)"}
            if resume_from > 0:
                headers["Range"] = f"bytes={resume_from}-"
                jobs.append_log(job, f"[{label}] Resuming from {resume_from / 1e6:.1f} MB (attempt {attempt}/{retries_per_url})")

            req = urllib.request.Request(url, headers=headers)
            t0 = time.monotonic()
            last_emit = 0.0
            try:
                with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                    status = getattr(resp, "status", 200)
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                    # Detect unexpected Google Drive HTML error / quota pages
                    if "text/html" in ctype and not dst.suffix.lower().endswith(".html"):
                        snippet = resp.read(2048).decode("utf-8", "replace")
                        raise RuntimeError(f"Server returned HTML instead of binary payload: {snippet[:180]}")

                    if resume_from > 0 and status == 206:
                        mode = "ab"
                        got = resume_from
                        cr = resp.headers.get("Content-Range") or ""
                        m_tot = re.search(r"/(\d+)$", cr)
                        total = int(m_tot.group(1)) if m_tot else (resume_from + int(resp.headers.get("Content-Length") or 0))
                    else:
                        mode = "wb"
                        got = 0
                        total = int(resp.headers.get("Content-Length") or 0)

                    got_session = 0
                    with open(part, mode) as out:
                        while True:
                            if job.cancel_event.is_set():
                                raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
                            chunk = resp.read(256 * 1024)
                            if not chunk:
                                break
                            out.write(chunk)
                            got += len(chunk)
                            got_session += len(chunk)
                            now = time.monotonic()
                            if now - last_emit >= 0.25 or (total and got >= total):
                                dt = max(now - t0, 1e-3)
                                mbps = got_session / 1e6 / dt
                                frac = (got / total) if total > 0 else 0.45
                                pct_prog = prog_start + max(0.0, min(1.0, frac)) * (prog_end - prog_start)
                                jobs.update_progress(
                                    job,
                                    stage="downloading",
                                    stage_label=(
                                        f"{label}: {got / 1e6:.1f} / {total / 1e6:.1f} MB ({mbps:.1f} MB/s)"
                                        if total
                                        else f"{label}: {got / 1e6:.1f} MB ({mbps:.1f} MB/s)"
                                    ),
                                    progress=pct_prog,
                                    step=step,
                                    metrics={"bytesDone": got, "bytesTotal": total, "mbPerSec": round(mbps, 2)},
                                )
                                last_emit = now

                    if total > 0 and got < total:
                        raise IOError(f"Incomplete download: got {got} / {total} bytes")

                os.replace(part, dst)
                jobs.append_log(job, f"[{label}] Completed ({dst.stat().st_size / 1e6:.2f} MB) -> {dst.name}")
                return url
            except ApiError:
                part.unlink(missing_ok=True)
                raise
            except Exception as exc:
                last_err = exc
                jobs.append_log(job, f"[{label}] Attempt {attempt}/{retries_per_url} failed: {exc}", level="warn")
                if attempt < retries_per_url:
                    # Short interruptible backoff
                    for _ in range(min(4, attempt) * 4):
                        if job.cancel_event.is_set():
                            part.unlink(missing_ok=True)
                            raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
                        time.sleep(0.25)

    part.unlink(missing_ok=True)
    raise ApiError(
        "DOWNLOAD_FAILED",
        f"{label} 下载失败：{last_err}",
        hint="请检查网络连接、切换国内镜像源 / 官方源，或使用离线导入方式。",
    )


class _RemoteZipReader(io.RawIOBase):
    """HTTP Range-backed seekable reader allowing zipfile.ZipFile to extract one small file from a multi-GB ZIP."""

    def __init__(self, url: str, total_size: int, job: JobRecord, *, timeout_sec: int = 30) -> None:
        self.url = url
        self.total_size = total_size
        self.job = job
        self.timeout_sec = timeout_sec
        self.pos = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            self.pos = offset
        elif whence == io.SEEK_CUR:
            self.pos += offset
        elif whence == io.SEEK_END:
            self.pos = self.total_size + offset
        self.pos = max(0, min(self.total_size, self.pos))
        return self.pos

    def tell(self) -> int:
        return self.pos

    def read(self, size: int = -1) -> bytes:
        if self.job.cancel_event.is_set():
            raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
        if self.pos >= self.total_size:
            return b""
        end = (self.total_size - 1) if (size is None or size < 0) else min(self.total_size - 1, self.pos + size - 1)
        last_err: Exception | None = None
        for attempt in range(4):
            if self.job.cancel_event.is_set():
                raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
            try:
                req = urllib.request.Request(
                    self.url,
                    headers={"User-Agent": "HolographStudio/0.1.2 (Mozilla/5.0)", "Range": f"bytes={self.pos}-{end}"},
                )
                with urllib.request.urlopen(req, timeout=self.timeout_sec) as r:
                    if getattr(r, "status", 200) not in (200, 206):
                        raise RuntimeError(f"HTTP {r.status}")
                    chunk = r.read()
                self.pos += len(chunk)
                return chunk
            except ApiError:
                raise
            except Exception as exc:
                last_err = exc
                time.sleep(0.8 * (attempt + 1))
        raise RuntimeError(f"Range read failed at {self.pos}-{end}: {last_err}")

    def readinto(self, b: bytearray | memoryview) -> int:
        data = self.read(len(b))
        n = len(data)
        b[:n] = data
        return n


def _extract_single_member_from_remote_zip(
    url: str,
    member_suffix: str,
    dst: Path,
    jobs: JobManager,
    job: JobRecord,
    *,
    label: str,
) -> None:
    """Use HTTP Range requests to pull a single small member out of a huge remote ZIP (e.g., 1.19 MB from 6 GB)."""
    # Probe total file size via a 1-byte Range request (with retries)
    total_size = 0
    last_err: Exception | None = None
    for attempt in range(4):
        if job.cancel_event.is_set():
            raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "HolographStudio/0.1.2 (Mozilla/5.0)", "Range": "bytes=0-0"},
            )
            with urllib.request.urlopen(req, timeout=25) as r:
                cr = r.headers.get("Content-Range") or ""
                m = re.search(r"/(\d+)$", cr)
                if m:
                    total_size = int(m.group(1))
                    break
                cl = int(r.headers.get("Content-Length") or 0)
                if cl > 0:
                    total_size = cl
                    break
        except Exception as exc:
            last_err = exc
            time.sleep(1.0 * (attempt + 1))

    if total_size <= 0:
        raise RuntimeError(f"无法获取远程 ZIP 体积（{label}）：{last_err}")

    jobs.append_log(job, f"[{label}] Reading remote ZIP index ({total_size / 1e6:.1f} MB archive, Range mode)...")
    reader = io.BufferedReader(_RemoteZipReader(url, total_size, job), buffer_size=262144)
    with zipfile.ZipFile(reader, "r") as zf:
        target = next((zi for zi in zf.infolist() if zi.filename.replace("\\", "/").endswith(member_suffix)), None)
        if target is None:
            raise RuntimeError(f"归档中未找到 {member_suffix}")
        jobs.append_log(
            job,
            f"[{label}] Fetching {target.filename} ({target.compress_size / 1e6:.2f} MB compressed -> {target.file_size / 1e6:.2f} MB)...",
        )
        data = zf.read(target)

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    tmp.write_bytes(data)
    # Validate pickle loads cleanly before committing
    with open(tmp, "rb") as fp:
        obj = pickle.load(fp)
    if not isinstance(obj, dict) or len(obj) < 10:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{dst.name} 校验失败（内容结构无效）")
    os.replace(tmp, dst)
    jobs.append_log(job, f"[{label}] Verified {dst.name} ({len(obj)} glyphs) -> {dst}")


def safe_extract_tar(tar_path: Path, dest_root: Path, allowed_roots: set[str]) -> list[str]:
    """Validate tar members against path traversal & disallowed top-level dirs before extracting."""
    extracted: list[str] = []
    with tarfile.open(tar_path, "r:*") as tf:
        members = tf.getmembers()
        for m in members:
            name = m.name.replace("\\", "/")
            if name.startswith("/") or name.startswith("~") or ".." in name.split("/"):
                raise ApiError("INVALID_ARCHIVE", f"归档包含非法路径：{m.name}", status_code=400)
            if m.issym() or m.islnk() or m.isdev():
                raise ApiError("INVALID_ARCHIVE", f"归档包含不支持的符号链接或设备节点：{m.name}", status_code=400)
            top = name.lstrip("./").split("/")[0]
            if top and top not in allowed_roots:
                raise ApiError(
                    "INVALID_ARCHIVE",
                    f"归档包含未授权目录：{top}（仅允许 {', '.join(sorted(allowed_roots))}）",
                    status_code=400,
                )
            extracted.append(name)
        if sys.version_info >= (3, 12):
            tf.extractall(dest_root, filter="data")
        else:
            tf.extractall(dest_root)
    return extracted


def _run_pip_streaming(
    cmd: list[str],
    jobs: JobManager,
    job: JobRecord,
    *,
    label: str,
) -> int:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env["PIP_PROGRESS_BAR"] = "off"
    jobs.append_log(job, f"[{label}] Running: {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        **({"start_new_session": True} if os.name != "nt" else {}),
        **no_window_kwargs(),
    )
    jobs.register_process(job, proc)
    assert proc.stdout is not None
    for line in proc.stdout:
        jobs.append_log(job, line)
    rc = proc.wait()
    jobs.register_process(job, None)
    if job.cancel_event.is_set():
        raise ApiError("JOB_CANCELLED", "安装已取消", status_code=499)
    return rc


def _purge_stale_ml_packages(target_sp: Path, jobs: JobManager, job: JobRecord) -> None:
    """Remove stale CPU torch / duplicate numpy / pillow entries in ml-ext/site-packages before CUDA install."""
    if not target_sp.is_dir():
        return
    removed: list[str] = []
    for child in list(target_sp.iterdir()):
        low = child.name.lower()
        if any(
            low == pref
            or low.startswith(f"{pref}-")
            or low.startswith(f"{pref}.")
            or low.startswith(f"{pref}_")
            for pref in _STALE_ML_PREFIXES
        ):
            if low.startswith("pillow_heif") or low.startswith("pillow-heif"):
                continue
            try:
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
                removed.append(child.name)
            except OSError:
                pass
    if removed:
        jobs.append_log(job, f"Cleaned {len(removed)} stale/duplicate entries in ml-ext/site-packages.")


def _wheel_platform_tag() -> tuple[str, str]:
    py_tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    if os.name == "nt":
        plat_tag = "win_amd64"
    elif sys.platform.startswith("linux"):
        plat_tag = "manylinux"
    else:
        plat_tag = "macosx"
    return py_tag, plat_tag


def _fetch_text_with_retry(url: str, timeout: int = 15, retries: int = 2) -> str:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pip/26.0 HolographStudio/0.1.2"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(0.8)
    raise RuntimeError(f"{url}: {last_err}")


def _resolve_cuda_wheel_urls(
    gpu: dict[str, Any],
    *,
    mirror: str = "auto",
    custom_cuda_index: str | None = None,
    jobs: JobManager,
    job: JobRecord,
) -> tuple[str, str, str]:
    """Find exact matched (torch_whl_url, torchvision_whl_url, tag_desc) without PyPI CPU hijack."""
    py_tag, plat_tag = _wheel_platform_tag()

    # Check driver max CUDA version to choose compatible cu128 vs cu124 ordering
    drv_cu = gpu.get("driverCudaVersion") or ""
    can_cu128 = True
    try:
        if drv_cu:
            major, minor = (int(x) for x in drv_cu.split(".")[:2])
            can_cu128 = (major, minor) >= (12, 8)
    except Exception:
        pass

    pairs = list(TORCH_COMPAT_PAIRS)
    if not can_cu128:
        pairs = [p for p in pairs if p[0] != "cu128"] + [p for p in pairs if p[0] == "cu128"]

    # Build candidate index bases per cuda tag
    m = (mirror or "auto").strip().lower()

    def _index_bases(cu: str) -> list[tuple[str, bool]]:
        # (base_url, is_flat_find_links)
        bases: list[tuple[str, bool]] = []
        if custom_cuda_index:
            clean = custom_cuda_index.rstrip("/") + "/"
            bases.append((clean, "aliyun.com/pytorch-wheels" in clean))
        if m in ("cn", "auto"):
            bases.append((f"https://mirrors.aliyun.com/pytorch-wheels/{cu}/", True))
            bases.append((f"https://download.pytorch.org/whl/{cu}/", False))
        else:
            bases.append((f"https://download.pytorch.org/whl/{cu}/", False))
            bases.append((f"https://mirrors.aliyun.com/pytorch-wheels/{cu}/", True))
        return bases

    def _find_href(html_txt: str, base_url: str, pkg: str, ver: str, cu: str) -> str | None:
        # Match href="...pkg-ver+cu-cp312-cp312-win_amd64.whl..." (handling + / %2B / &#43;)
        unesc = html_lib.unescape(html_txt)
        pat = (
            r'href=["\']([^"\']*'
            + re.escape(pkg)
            + r"-"
            + re.escape(ver)
            + r"(?:\+|%2B)"
            + re.escape(cu)
            + r"-"
            + re.escape(py_tag)
            + r"-"
            + re.escape(py_tag)
            + r"-[^\"'#]*"
            + re.escape(plat_tag)
            + r"[^\"'#]*\.whl)(?:#[^\"']*)?[\"']"
        )
        m_hit = re.search(pat, unesc, flags=re.IGNORECASE)
        if not m_hit:
            return None
        href = m_hit.group(1)
        return urllib.parse.urljoin(base_url, href)

    tried_errors: list[str] = []
    seen_cu_bases: set[tuple[str, str]] = set()
    page_cache: dict[str, str] = {}

    for cu, t_ver, tv_ver in pairs:
        for base_url, is_flat in _index_bases(cu):
            if job.cancel_event.is_set():
                raise ApiError("JOB_CANCELLED", "安装已取消", status_code=499)
            key = (cu, base_url)
            if key in seen_cu_bases and base_url not in page_cache:
                continue
            seen_cu_bases.add(key)
            try:
                if is_flat:
                    if base_url not in page_cache:
                        jobs.append_log(job, f"Probing PyTorch CUDA index: {base_url}")
                        page_cache[base_url] = _fetch_text_with_retry(base_url, timeout=15)
                    idx_html = page_cache[base_url]
                    t_url = _find_href(idx_html, base_url, "torch", t_ver, cu)
                    tv_url = _find_href(idx_html, base_url, "torchvision", tv_ver, cu)
                else:
                    t_idx = urllib.parse.urljoin(base_url, "torch/")
                    tv_idx = urllib.parse.urljoin(base_url, "torchvision/")
                    if t_idx not in page_cache:
                        jobs.append_log(job, f"Probing PyTorch CUDA index: {t_idx}")
                        page_cache[t_idx] = _fetch_text_with_retry(t_idx, timeout=15)
                    t_url = _find_href(page_cache[t_idx], t_idx, "torch", t_ver, cu)
                    if not t_url:
                        continue
                    if tv_idx not in page_cache:
                        page_cache[tv_idx] = _fetch_text_with_retry(tv_idx, timeout=15)
                    tv_url = _find_href(page_cache[tv_idx], tv_idx, "torchvision", tv_ver, cu)

                if t_url and tv_url:
                    tag = f"torch {t_ver}+{cu} + torchvision {tv_ver}+{cu}"
                    jobs.append_log(job, f"Selected matched CUDA wheels: {tag}")
                    return t_url, tv_url, tag
            except Exception as exc:
                tried_errors.append(f"{base_url}: {exc}")

    raise ApiError(
        "ML_INSTALL_FAILED",
        "无法从 PyTorch CUDA 镜像源解析适配的 torch / torchvision wheel。",
        hint="请检查网络连接或切换镜像源（国内加速 / 官方源 / 自定义 CUDA Index URL）。",
        details={"errors": tried_errors[-6:]},
    )


def _install_torch_cuda_step(
    config: StudioConfig,
    jobs: JobManager,
    job: JobRecord,
    *,
    mirror: str = "auto",
    cuda_index_url: str | None = None,
    pip_mirror: str | None = None,
    force: bool = False,
    prog_start: float = 0.05,
    prog_end: float = 0.58,
    step: int = 1,
) -> None:
    gpu = probe_gpu(config, force_refresh=True)
    if not gpu["nvidiaSmiDetected"] and not gpu["cudaAvailable"]:
        raise ApiError(
            "CUDA_UNAVAILABLE",
            "未检测到 NVIDIA GPU，无法安装 CUDA 版 PyTorch 扩展包。",
            hint="macOS 或无 NVIDIA 显卡的设备可直接导入在 Windows GPU 上生成的 .holograph-hand 档案进行 CPU 渲染。",
        )

    target_sp = config.ml_site_packages
    target_sp.mkdir(parents=True, exist_ok=True)
    missing_pkgs = list(gpu.get("missingPackages") or [])
    need_torch = force or (not gpu["cudaAvailable"]) or ("torch-cuda" in missing_pkgs) or ("torchvision" in missing_pkgs)
    need_helpers = force or any(p not in ("torch-cuda", "torchvision") for p in missing_pkgs)

    if not need_torch and not need_helpers:
        jobs.append_log(job, f"PyTorch CUDA ({gpu.get('torchVersion')}) & ML packages already ready; skipping.")
        jobs.update_progress(job, stage="torch_cuda", stage_label="PyTorch CUDA 运行库已就绪（跳过）", progress=prog_end, step=step)
        return

    tmp_dir = Path(tempfile.mkdtemp(prefix="holograph_whl_", dir=str(config.data_root / "tmp")))
    try:
        if need_torch:
            jobs.update_progress(
                job,
                stage="torch_cuda",
                stage_label="正在匹配兼容的 PyTorch CUDA 安装包...",
                progress=prog_start,
                step=step,
            )
            t_url, tv_url, tag = _resolve_cuda_wheel_urls(
                gpu,
                mirror=mirror,
                custom_cuda_index=cuda_index_url,
                jobs=jobs,
                job=job,
            )
            t_name = urllib.parse.unquote(Path(urllib.parse.urlparse(t_url).path).name)
            tv_name = urllib.parse.unquote(Path(urllib.parse.urlparse(tv_url).path).name)
            t_whl = tmp_dir / t_name
            tv_whl = tmp_dir / tv_name

            p_mid1 = prog_start + (prog_end - prog_start) * 0.65
            p_mid2 = prog_start + (prog_end - prog_start) * 0.72
            p_mid3 = prog_start + (prog_end - prog_start) * 0.88

            _stream_download(
                t_url,
                t_whl,
                jobs,
                job,
                label=f"下载 {tag.split(' + ')[0]}",
                prog_start=prog_start + 0.01,
                prog_end=p_mid1,
                step=step,
            )
            _stream_download(
                tv_url,
                tv_whl,
                jobs,
                job,
                label=f"下载 {tag.split(' + ')[1]}",
                prog_start=p_mid1,
                prog_end=p_mid2,
                step=step,
            )

            jobs.update_progress(
                job,
                stage="torch_cuda",
                stage_label="正在清理旧版并解压安装 PyTorch CUDA 到独立扩展目录...",
                progress=p_mid2,
                step=step,
            )
            _purge_stale_ml_packages(target_sp, jobs, job)
            rc = _run_pip_streaming(
                [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "--no-deps",
                    "--no-index",
                    "--upgrade",
                    "--target",
                    str(target_sp),
                    str(t_whl),
                    str(tv_whl),
                ],
                jobs,
                job,
                label="安装 PyTorch CUDA",
            )
            if rc != 0:
                raise ApiError("ML_INSTALL_FAILED", f"PyTorch CUDA 解压安装失败（退出码 {rc}）。")
            jobs.update_progress(job, stage="torch_cuda", stage_label="正在安装辅助训练依赖库...", progress=p_mid3, step=step)

        if need_helpers or need_torch:
            m = (mirror or "auto").strip().lower()
            pypi_candidates: list[str] = []
            if pip_mirror:
                pypi_candidates.append(pip_mirror)
            pypi_candidates.extend(PYPI_MIRRORS_CN if m in ("cn", "auto") else PYPI_MIRRORS_OFFICIAL)

            rc = 1
            for idx_url in pypi_candidates:
                rc = _run_pip_streaming(
                    [
                        sys.executable,
                        "-m",
                        "pip",
                        "install",
                        "--no-deps",
                        "--upgrade",
                        "--retries",
                        "3",
                        "--timeout",
                        "30",
                        "--target",
                        str(target_sp),
                        "-i",
                        idx_url,
                        *LIGHTWEIGHT_ML_PKGS,
                    ],
                    jobs,
                    job,
                    label="安装训练依赖",
                )
                if rc == 0:
                    break
            if rc != 0:
                raise ApiError("ML_INSTALL_FAILED", f"辅助 ML 依赖安装失败（退出码 {rc}）。", hint="请检查网络或配置 PyPI 镜像源。")

        # Defensive cleanup: ensure bundled numpy/PIL are never shadowed inside ml-ext/site-packages
        for dup in list(target_sp.iterdir()):
            low = dup.name.lower()
            if low in ("numpy", "numpy.libs", "pil") or low.startswith(("numpy-", "pillow-")):
                if dup.is_dir():
                    shutil.rmtree(dup, ignore_errors=True)
                else:
                    dup.unlink(missing_ok=True)

        if str(target_sp) not in sys.path:
            sys.path.append(str(target_sp))

        invalidate_probe_caches()
        verify_gpu = probe_gpu(config, force_refresh=True)
        if not verify_gpu["cudaAvailable"]:
            raise ApiError(
                "ML_INSTALL_FAILED",
                f"PyTorch 已安装（{verify_gpu.get('torchVersion') or 'unknown'}），但 torch.cuda.is_available() 仍为 False。",
                hint="请确认 NVIDIA 显卡驱动正常（nvidia-smi 可用）后重试。",
                details={"gpu": verify_gpu},
            )
        jobs.append_log(
            job,
            f"Verified PyTorch CUDA ready: torch={verify_gpu['torchVersion']}, device={verify_gpu['deviceName']} ({verify_gpu['vramMb']} MB)",
        )
        jobs.update_progress(job, stage="torch_cuda", stage_label="PyTorch CUDA 与依赖验证通过", progress=prog_end, step=step)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _download_recognisers_step(
    config: StudioConfig,
    jobs: JobManager,
    job: JobRecord,
    *,
    mirror: str = "auto",
    models_url: str | None = None,
    models_file_path: str | None = None,
    skip_sha256: bool = False,
    force: bool = False,
    prog_start: float = 0.58,
    prog_end: float = 0.74,
    step: int = 2,
) -> int:
    recog_ok = (
        (config.data_root / "runs" / "b2" / "recog.pt").is_file()
        and (config.data_root / "runs" / "b2" / "recog_eval.pt").is_file()
        and (config.data_root / "data" / "p3" / "casia_char_freq.json").is_file()
    )
    if recog_ok and not force and not models_file_path:
        jobs.append_log(job, "Recogniser models (runs/b2/recog*.pt) already installed; skipping.")
        jobs.update_progress(job, stage="recognisers", stage_label="汉字识别器模型已就绪（跳过）", progress=prog_end, step=step)
        return 0

    tmp_dir = Path(tempfile.mkdtemp(prefix="holograph_ml_", dir=str(config.data_root / "tmp")))
    try:
        if models_file_path:
            tar_path = Path(models_file_path).resolve()
            if not tar_path.is_file():
                raise ApiError("INVALID_REQUEST", f"找不到模型归档：{models_file_path}")
        else:
            direct = (
                models_url
                if models_url and models_url.endswith(".tar.gz")
                else f"{(models_url or f'https://github.com/{UPSTREAM_REPO}/releases/download/{DATA_TAG}').rstrip('/')}/{MODELS_FILE}"
            )
            urls = [direct] if models_url else _github_candidate_urls(direct, mirror)
            tar_path = tmp_dir / MODELS_FILE
            _stream_download(
                urls,
                tar_path,
                jobs,
                job,
                label="下载识别器模型 (114 MB)",
                prog_start=prog_start,
                prog_end=prog_start + (prog_end - prog_start) * 0.78,
                step=step,
            )
        if not skip_sha256:
            jobs.update_progress(
                job,
                stage="verifying",
                stage_label="正在校验识别器模型 SHA-256...",
                progress=prog_start + (prog_end - prog_start) * 0.85,
                step=step,
            )
            actual = sha256_file(tar_path)
            if actual.lower() != MODELS_SHA256.lower():
                raise ApiError("SHA256_MISMATCH", f"识别器模型包校验失败：{actual[:16]}...")
        jobs.update_progress(
            job,
            stage="extracting",
            stage_label="正在解压识别器模型到数据目录...",
            progress=prog_start + (prog_end - prog_start) * 0.92,
            step=step,
        )
        members = safe_extract_tar(tar_path, config.data_root, {"data", "runs"})
        jobs.append_log(job, f"Extracted {len(members)} recogniser files into {config.data_root}")
        jobs.update_progress(job, stage="recognisers", stage_label="汉字识别器模型安装完成", progress=prog_end, step=step)
        return len(members)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _fetch_sdt_code_step(
    config: StudioConfig,
    jobs: JobManager,
    job: JobRecord,
    *,
    mirror: str = "auto",
    sdt_zip_url: str | None = None,
    force: bool = False,
    prog_start: float = 0.74,
    prog_end: float = 0.80,
    step: int = 3,
) -> Path:
    target = config.sdt_dir
    if not force and (target / "models" / "model.py").is_file() and (target / "parse_config.py").is_file():
        os.environ["FN_SDT"] = str(target)
        jobs.append_log(job, f"SDT source code already installed at {target}; skipping.")
        jobs.update_progress(job, stage="sdt_code", stage_label="SDT 源码已就绪（跳过）", progress=prog_end, step=step)
        return target

    tmp_dir = Path(tempfile.mkdtemp(prefix="holograph_sdt_", dir=str(config.data_root / "tmp")))
    try:
        zpath = tmp_dir / "sdt-master.zip"
        urls = [sdt_zip_url] if sdt_zip_url else _github_candidate_urls(SDT_REPO_ZIP, mirror)
        _stream_download(
            urls,
            zpath,
            jobs,
            job,
            label="下载 SDT 源码",
            prog_start=prog_start,
            prog_end=prog_start + (prog_end - prog_start) * 0.75,
            step=step,
        )
        jobs.update_progress(job, stage="extracting", stage_label="正在解压 SDT 源码...", progress=prog_start + (prog_end - prog_start) * 0.85, step=step)
        ext = tmp_dir / "ext"
        with zipfile.ZipFile(zpath, "r") as zf:
            zf.extractall(ext)
        inner = next((p for p in ext.iterdir() if p.is_dir()), None)
        if inner is None:
            raise ApiError("INVALID_ARCHIVE", "SDT 源码压缩包结构异常")
        target.mkdir(parents=True, exist_ok=True)
        for item in inner.iterdir():
            dst = target / item.name
            if item.is_dir():
                shutil.copytree(item, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dst)
        os.environ["FN_SDT"] = str(target)
        jobs.append_log(job, f"Installed dailenson/SDT code -> {target}")
        jobs.update_progress(job, stage="sdt_code", stage_label="SDT 源码安装完成", progress=prog_end, step=step)
        return target
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _download_sdt_weights_step(
    config: StudioConfig,
    jobs: JobManager,
    job: JobRecord,
    *,
    sdt_zh_url: str | None = None,
    sdt_en_url: str | None = None,
    force: bool = False,
    prog_start: float = 0.80,
    prog_end: float = 0.99,
    step: int = 4,
) -> None:
    sdt_dir = config.sdt_dir
    sdt_data_dir = config.sdt_data_dir
    zh_ckpt = sdt_dir / "model_zoo" / "Chinese" / "checkpoint-iter199999.pth"
    en_ckpt = config.data_root / "data" / "sdt_en" / "checkpoint-iter91999.pth"
    zh_content = sdt_data_dir / "CASIA_CHINESE" / "Chinese_content.pkl"
    en_content = sdt_data_dir / "CASIA_ENGLISH" / "English_content.pkl"

    def _gdrive_dl(fid: str) -> str:
        return f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"

    span = prog_end - prog_start
    p1 = prog_start + span * 0.42
    p2 = prog_start + span * 0.84
    p3 = prog_start + span * 0.94

    try:
        if force or not (zh_ckpt.is_file() and zh_ckpt.stat().st_size > 200_000_000):
            _stream_download(
                sdt_zh_url or _gdrive_dl(SDT_GDRIVE_ZH_CKPT_ID),
                zh_ckpt,
                jobs,
                job,
                label="下载 SDT 中文权重 (261 MB)",
                prog_start=prog_start,
                prog_end=p1,
                step=step,
            )
        else:
            jobs.append_log(job, f"SDT Chinese checkpoint already present: {zh_ckpt}")

        if force or not (en_ckpt.is_file() and en_ckpt.stat().st_size > 200_000_000):
            _stream_download(
                sdt_en_url or _gdrive_dl(SDT_GDRIVE_EN_CKPT_ID),
                en_ckpt,
                jobs,
                job,
                label="下载 SDT 英文权重 (261 MB)",
                prog_start=p1,
                prog_end=p2,
                step=step,
            )
        else:
            jobs.append_log(job, f"SDT English checkpoint already present: {en_ckpt}")

        if force or not (zh_content.is_file() and zh_content.stat().st_size > 10_000_000):
            jobs.update_progress(job, stage="sdt_weights", stage_label="正在按需提取汉字内容模板 (Chinese_content.pkl)...", progress=p2, step=step)
            _extract_single_member_from_remote_zip(
                _gdrive_dl(SDT_GDRIVE_ZH_DATA_ID),
                "/Chinese_content.pkl",
                zh_content,
                jobs,
                job,
                label="提取 Chinese_content.pkl",
            )
        else:
            jobs.append_log(job, f"Chinese_content.pkl already present: {zh_content}")

        if force or not (en_content.is_file() and en_content.stat().st_size > 100_000):
            jobs.update_progress(job, stage="sdt_weights", stage_label="正在按需提取英文内容模板 (English_content.pkl)...", progress=p3, step=step)
            _extract_single_member_from_remote_zip(
                _gdrive_dl(SDT_GDRIVE_EN_DATA_ID),
                "/English_content.pkl",
                en_content,
                jobs,
                job,
                label="提取 English_content.pkl",
            )
        else:
            jobs.append_log(job, f"English_content.pkl already present: {en_content}")
    except ApiError as exc:
        if exc.code == "JOB_CANCELLED":
            raise
        raise ApiError(
            "SDT_DOWNLOAD_BLOCKED",
            f"SDT 预训练权重下载失败：{exc.message}",
            hint=(
                "PyTorch CUDA 与识别器已保留完成。若网络无法直连 Google Drive，可从百度网盘 "
                "https://pan.baidu.com/s/1RNQSRhBAEFPe2kFXsHZfLA（提取码 xu9u）手动下载后，"
                "使用「配置本地 SDT 权重」导入。"
            ),
        )
    except Exception as exc:
        raise ApiError(
            "SDT_DOWNLOAD_BLOCKED",
            f"SDT 预训练权重或内容模板获取失败：{exc}",
            hint=(
                "若网络无法直连 Google Drive，请从百度网盘 https://pan.baidu.com/s/1RNQSRhBAEFPe2kFXsHZfLA"
                "（提取码 xu9u）下载并导入。"
            ),
        )

    jobs.update_progress(job, stage="sdt_weights", stage_label="SDT 权重与内容模板验证通过", progress=prog_end, step=step)


def start_preset_pack_job(
    config: StudioConfig,
    jobs: JobManager,
    *,
    action: str = "download",
    url: str | None = None,
    file_path: str | None = None,
    mirror: str = "auto",
    skip_sha256: bool = False,
) -> JobRecord:
    """Download or offline-import holograph-data-v1.tar.gz into <dataRoot>/data/."""
    if action not in ("download", "import_file"):
        raise ApiError("INVALID_REQUEST", f"不支持的操作：{action}")
    if action == "import_file":
        if not file_path or not Path(file_path).is_file():
            raise ApiError("INVALID_REQUEST", f"找不到离线数据包文件：{file_path}")

    job = jobs.create("preset_download", total_steps=3, stage_label="准备安装预设字迹包...")

    def _work(rec: JobRecord) -> None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="holograph_dl_", dir=str(config.data_root / "tmp")))
        try:
            expected_sha = DATA_SHA256
            if action == "import_file":
                assert file_path is not None
                tar_path = Path(file_path).resolve()
                jobs.update_progress(rec, stage="verifying", stage_label="正在校验本地数据包 SHA-256...", progress=0.4, step=1)
            else:
                base = (url or f"https://github.com/{UPSTREAM_REPO}/releases/download/{DATA_TAG}").rstrip("/")
                direct_tar_url = base if base.endswith(".tar.gz") else f"{base}/{DATA_FILE}"
                urls = [direct_tar_url] if url else _github_candidate_urls(direct_tar_url, mirror)
                tar_path = tmp_dir / DATA_FILE
                jobs.update_progress(rec, stage="downloading", stage_label="正在下载预设字迹包（约 202 MB）...", progress=0.05, step=1)
                _stream_download(urls, tar_path, jobs, rec, label="下载预设字迹包", prog_start=0.05, prog_end=0.80, step=1)

            if rec.cancel_event.is_set():
                raise ApiError("JOB_CANCELLED", "任务已取消")

            if not skip_sha256:
                jobs.update_progress(rec, stage="verifying", stage_label="正在验证 SHA-256 完整性...", progress=0.85, step=2)
                actual_sha = sha256_file(tar_path)
                if actual_sha.lower() != expected_sha.lower():
                    raise ApiError(
                        "SHA256_MISMATCH",
                        f"数据包校验失败：期望 {expected_sha[:16]}...，实际 {actual_sha[:16]}...",
                        hint="文件可能未下载完整，请重新下载或更换镜像源。",
                    )
                jobs.append_log(rec, f"SHA-256 verified: {actual_sha}")

            jobs.update_progress(rec, stage="extracting", stage_label="正在解压 15 套预设字迹与符号字形...", progress=0.90, step=3)
            members = safe_extract_tar(tar_path, config.data_root, {"data"})
            invalidate_probe_caches()
            status = inspect_assets(config)
            jobs.append_log(rec, f"Extracted {len(members)} entries; presets ready: {status['presetsReadyCount']}/15")
            jobs.mark_succeeded(
                rec,
                {
                    "presetsReadyCount": status["presetsReadyCount"],
                    "presetsTotalCount": status["presetsTotalCount"],
                    "renderDataReady": status["renderDataReady"],
                    "sha256Verified": not skip_sha256,
                    "extractedCount": len(members),
                    "dataRoot": str(config.data_root),
                },
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    jobs.start_thread(job, _work)
    return job


def start_ml_pack_job(
    config: StudioConfig,
    jobs: JobManager,
    *,
    action: str = "install_all",
    mirror: str = "auto",
    models_url: str | None = None,
    models_file_path: str | None = None,
    sdt_dir: str | None = None,
    sdt_data_dir: str | None = None,
    sdt_zh_ckpt: str | None = None,
    sdt_en_ckpt: str | None = None,
    sdt_zh_url: str | None = None,
    sdt_en_url: str | None = None,
    sdt_zip_url: str | None = None,
    cuda_index_url: str | None = None,
    pip_mirror: str | None = None,
    skip_sha256: bool = False,
    force: bool = False,
) -> JobRecord:
    """Install or configure the optional GPU ML extension pack cleanly with real-time progress & retries."""
    valid_actions = (
        "install_all",
        "download_models",
        "install_torch_cuda",
        "fetch_sdt_code",
        "download_sdt_weights",
        "configure_sdt",
    )
    if action not in valid_actions:
        raise ApiError("INVALID_REQUEST", f"不支持的 ML 扩展包操作：{action}，可选：{', '.join(valid_actions)}")

    total_steps = 4 if action == "install_all" else 3
    job = jobs.create("ml_install", total_steps=total_steps, stage_label=f"准备执行个人字迹训练扩展包安装（{action}）...")

    def _work(rec: JobRecord) -> None:
        if action == "install_all":
            _install_torch_cuda_step(
                config,
                jobs,
                rec,
                mirror=mirror,
                cuda_index_url=cuda_index_url,
                pip_mirror=pip_mirror,
                force=force,
                prog_start=0.04,
                prog_end=0.56,
                step=1,
            )
            _download_recognisers_step(
                config,
                jobs,
                rec,
                mirror=mirror,
                models_url=models_url,
                models_file_path=models_file_path,
                skip_sha256=skip_sha256,
                force=force,
                prog_start=0.56,
                prog_end=0.72,
                step=2,
            )
            _fetch_sdt_code_step(
                config,
                jobs,
                rec,
                mirror=mirror,
                sdt_zip_url=sdt_zip_url,
                force=force,
                prog_start=0.72,
                prog_end=0.78,
                step=3,
            )
            _download_sdt_weights_step(
                config,
                jobs,
                rec,
                sdt_zh_url=sdt_zh_url,
                sdt_en_url=sdt_en_url,
                force=force,
                prog_start=0.78,
                prog_end=0.99,
                step=4,
            )
            invalidate_probe_caches()
            status = inspect_assets(config, force_refresh_gpu=True)
            jobs.mark_succeeded(rec, {"action": action, "sitePackages": str(config.ml_site_packages), "assets": status})
            return

        if action == "download_models":
            n = _download_recognisers_step(
                config,
                jobs,
                rec,
                mirror=mirror,
                models_url=models_url,
                models_file_path=models_file_path,
                skip_sha256=skip_sha256,
                force=True,
                prog_start=0.05,
                prog_end=0.98,
                step=1,
            )
            invalidate_probe_caches()
            jobs.mark_succeeded(rec, {"action": action, "extractedCount": n, "assets": inspect_assets(config, force_refresh_gpu=True)})
            return

        if action == "fetch_sdt_code":
            target = _fetch_sdt_code_step(
                config,
                jobs,
                rec,
                mirror=mirror,
                sdt_zip_url=sdt_zip_url,
                force=True,
                prog_start=0.05,
                prog_end=0.98,
                step=1,
            )
            invalidate_probe_caches()
            jobs.mark_succeeded(rec, {"action": action, "sdtDir": str(target), "assets": inspect_assets(config, force_refresh_gpu=True)})
            return

        if action == "download_sdt_weights":
            _download_sdt_weights_step(
                config,
                jobs,
                rec,
                sdt_zh_url=sdt_zh_url,
                sdt_en_url=sdt_en_url,
                force=force,
                prog_start=0.05,
                prog_end=0.98,
                step=1,
            )
            invalidate_probe_caches()
            jobs.mark_succeeded(rec, {"action": action, "assets": inspect_assets(config, force_refresh_gpu=True)})
            return

        if action == "configure_sdt":
            jobs.update_progress(rec, stage="configuring", stage_label="正在配置本地 SDT 权重与内容文件...", progress=0.3, step=1)
            target_sdt = Path(sdt_dir).resolve() if sdt_dir else config.sdt_dir
            target_sdt.mkdir(parents=True, exist_ok=True)
            os.environ["FN_SDT"] = str(target_sdt)
            if sdt_data_dir:
                td = Path(sdt_data_dir).resolve()
                if not td.is_dir():
                    raise ApiError("INVALID_REQUEST", f"找不到 SDT 数据目录：{sdt_data_dir}")
                os.environ["HOLOGRAPH_SDT_DATA"] = str(td)
            if sdt_zh_ckpt:
                src = Path(sdt_zh_ckpt).resolve()
                if not src.is_file():
                    raise ApiError("INVALID_REQUEST", f"找不到中文 SDT 权重：{sdt_zh_ckpt}")
                dst = target_sdt / "model_zoo" / "Chinese" / "checkpoint-iter199999.pth"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                jobs.append_log(rec, f"Installed Chinese SDT checkpoint -> {dst}")
            if sdt_en_ckpt:
                src = Path(sdt_en_ckpt).resolve()
                if not src.is_file():
                    raise ApiError("INVALID_REQUEST", f"找不到英文 SDT 权重：{sdt_en_ckpt}")
                dst = config.data_root / "data" / "sdt_en" / "checkpoint-iter91999.pth"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                jobs.append_log(rec, f"Installed English SDT checkpoint -> {dst}")
            invalidate_probe_caches()
            jobs.mark_succeeded(rec, {"action": action, "assets": inspect_assets(config, force_refresh_gpu=True)})
            return

        if action == "install_torch_cuda":
            _install_torch_cuda_step(
                config,
                jobs,
                rec,
                mirror=mirror,
                cuda_index_url=cuda_index_url,
                pip_mirror=pip_mirror,
                force=force,
                prog_start=0.05,
                prog_end=0.98,
                step=1,
            )
            invalidate_probe_caches()
            jobs.mark_succeeded(
                rec,
                {"action": action, "sitePackages": str(config.ml_site_packages), "assets": inspect_assets(config, force_refresh_gpu=True)},
            )

    jobs.start_thread(job, _work)
    return job


def start_tinytex_install_job(
    config: StudioConfig,
    jobs: JobManager,
    *,
    mirror: str = "auto",
    url: str | None = None,
) -> JobRecord:
    """Backend fallback endpoint for installing minimal TinyTeX into <dataRoot>/runtime/tinytex."""
    job = jobs.create("tinytex_install", total_steps=3, stage_label="准备下载安装内置 TinyTeX (XeLaTeX)...")

    def _work(rec: JobRecord) -> None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="holograph_tex_", dir=str(config.data_root / "tmp")))
        try:
            if os.name == "nt":
                fname = "TinyTeX-1.zip"
                bin_sub = "windows"
            elif sys.platform == "darwin":
                fname = "TinyTeX-1.tgz"
                bin_sub = "universal-darwin"
            else:
                fname = "TinyTeX-1.tar.gz"
                bin_sub = "x86_64-linux"
            direct = url or f"https://github.com/rstudio/tinytex-releases/releases/download/daily/{fname}"
            urls = [url] if url else _github_candidate_urls(direct, mirror)
            arc = tmp_dir / fname
            _stream_download(urls, arc, jobs, rec, label="下载 TinyTeX", prog_start=0.05, prog_end=0.55, step=1)

            jobs.update_progress(rec, stage="extracting", stage_label="正在解压 TinyTeX...", progress=0.60, step=2)
            ext_dir = tmp_dir / "ext"
            ext_dir.mkdir(parents=True, exist_ok=True)
            if arc.suffix.lower() == ".zip":
                with zipfile.ZipFile(arc, "r") as zf:
                    zf.extractall(ext_dir)
            else:
                with tarfile.open(arc, "r:*") as tf:
                    if sys.version_info >= (3, 12):
                        tf.extractall(ext_dir, filter="data")
                    else:
                        tf.extractall(ext_dir)

            inner = next((p for p in ext_dir.iterdir() if p.is_dir()), ext_dir)
            dest = config.data_root / "runtime" / "tinytex"
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(inner), str(dest))

            tex_bin = dest / "bin" / bin_sub
            if not tex_bin.is_dir():
                bdir = dest / "bin"
                tex_bin = next((c for c in bdir.iterdir() if c.is_dir()), tex_bin) if bdir.is_dir() else tex_bin

            tlmgr = tex_bin / ("tlmgr.bat" if os.name == "nt" else "tlmgr")
            if tlmgr.is_file():
                jobs.update_progress(rec, stage="packages", stage_label="正在安装 XeLaTeX 公式、TikZ 与中文字体宏包...", progress=0.72, step=3)
                pkgs = [
                    "xetex",
                    "amsmath",
                    "mathtools",
                    "xcolor",
                    "mhchem",
                    "siunitx",
                    "physics",
                    "unicode-math",
                    "xecjk",
                    "ctex",
                    "standalone",
                    "pgf",
                    "pgfplots",
                    "circuitikz",
                    "chemfig",
                    "tikz-cd",
                    "stix2-otf",
                    "fandol",
                ]
                repo_args = (
                    ["--repository", "https://mirrors.tuna.tsinghua.edu.cn/CTAN/systems/texlive/tlnet"]
                    if mirror in ("cn", "auto")
                    else []
                )
                cmd = ([str(tlmgr), "install", *repo_args, *pkgs])
                _run_pip_streaming(cmd, jobs, rec, label="tlmgr")

            config.tex_bin_dir = str(tex_bin.resolve())
            config.save()
            configure_isolated_tex_env(config.tex_bin_dir, config)
            invalidate_probe_caches()
            tex_info = probe_tex(discover_texbin(config), force_refresh=True)
            jobs.mark_succeeded(rec, {"texBinDir": config.tex_bin_dir, "tex": tex_info})
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    jobs.start_thread(job, _work)
    return job
