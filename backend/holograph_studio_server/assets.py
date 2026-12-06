"""Asset pack & optional ML/GPU extension manager (preset data-v1, models-v1, PyTorch CUDA, SDT)."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from .catalog import PRESET_HAND_CATALOG
from .config import StudioConfig
from .errors import ApiError
from .jobs import JobManager, JobRecord
from .runtime_shim import no_window_kwargs, probe_gpu

UPSTREAM_REPO = "Feynman724/holograph"
DATA_TAG = "data-v1"
DATA_FILE = "holograph-data-v1.tar.gz"
DATA_SIZE_BYTES = 211_434_659
DATA_SHA256 = "b63a42d38b47e676635211ed063228839708fc8b8c8b85ef3c1d7dbfba052aac"

MODELS_FILE = "holograph-models-v1.tar.gz"
MODELS_SIZE_BYTES = 119_840_153
MODELS_SHA256 = "2053ba3159e9dde08a6c410fe523bd17b1dcee948843c8aba4703385552c2cc8"

SDT_REPO_ZIP = "https://github.com/dailenson/SDT/archive/refs/heads/main.zip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_assets(config: StudioConfig) -> dict[str, Any]:
    """Check preset data pack, render symbols, textures, and optional ML/CUDA pack status."""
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
    sdt_code_ready = (sdt_dir / "models").is_dir()
    sdt_zh_ckpt = sdt_dir / "model_zoo" / "Chinese" / "checkpoint-iter199999.pth"
    sdt_en_ckpt = config.data_root / "data" / "sdt_en" / "checkpoint-iter91999.pth"
    zh_content = config.sdt_data_dir / "CASIA_CHINESE" / "Chinese_content.pkl"
    en_content = config.sdt_data_dir / "CASIA_ENGLISH" / "English_content.pkl"
    sdt_weights_ready = sdt_code_ready and sdt_zh_ckpt.is_file() and sdt_en_ckpt.is_file() and zh_content.is_file() and en_content.is_file()

    missing_ml: list[str] = []
    if not recog_pt.is_file():
        missing_ml.append("runs/b2/recog.pt")
    if not recog_eval_pt.is_file():
        missing_ml.append("runs/b2/recog_eval.pt")
    if not freq_json.is_file():
        missing_ml.append("data/p3/casia_char_freq.json")
    if not sdt_code_ready:
        missing_ml.append(f"{sdt_dir}/models")
    if not sdt_zh_ckpt.is_file():
        missing_ml.append(f"{sdt_dir}/model_zoo/Chinese/checkpoint-iter199999.pth")
    if not sdt_en_ckpt.is_file():
        missing_ml.append("data/sdt_en/checkpoint-iter91999.pth")
    if not zh_content.is_file():
        missing_ml.append("data/sdt/CASIA_CHINESE/Chinese_content.pkl")
    if not en_content.is_file():
        missing_ml.append("data/sdt/CASIA_ENGLISH/English_content.pkl")

    gpu = probe_gpu()
    ml_ready = bool(gpu["cudaAvailable"] and recognisers_ready and sdt_weights_ready)

    return {
        "presetPackInstalled": presets_ready > 0 and len(missing_render) == 0,
        "presetsReadyCount": presets_ready,
        "presetsTotalCount": len(PRESET_HAND_CATALOG),
        "renderDataReady": len(missing_render) == 0,
        "missingRenderFiles": missing_render,
        "texturesAvailable": textures_ok,
        "recognisersReady": recognisers_ready,
        "sdtCodeReady": sdt_code_ready,
        "sdtWeightsReady": sdt_weights_ready,
        "torchCudaReady": bool(gpu["cudaAvailable"]),
        "mlPackReady": ml_ready,
        "missingMlFiles": missing_ml,
    }


def _stream_download(url: str, dst: Path, jobs: JobManager, job: JobRecord, *, label: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "HolographStudio/0.1.1"})
    jobs.append_log(job, f"Downloading {url} -> {dst.name}")
    t0 = time.monotonic()
    last_emit = 0.0
    with urllib.request.urlopen(req, timeout=60) as resp, open(dst, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        got = 0
        while True:
            if job.cancel_event.is_set():
                raise ApiError("JOB_CANCELLED", "下载已取消", status_code=499)
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            got += len(chunk)
            now = time.monotonic()
            if now - last_emit >= 0.25 or (total and got >= total):
                dt = max(now - t0, 1e-3)
                mbps = got / 1e6 / dt
                frac = (got / total) * 0.78 if total > 0 else 0.35
                jobs.update_progress(
                    job,
                    stage="downloading",
                    stage_label=f"{label}: {got / 1e6:.1f} / {total / 1e6:.1f} MB ({mbps:.1f} MB/s)"
                    if total
                    else f"{label}: {got / 1e6:.1f} MB ({mbps:.1f} MB/s)",
                    progress=0.05 + frac,
                    metrics={"bytesDone": got, "bytesTotal": total, "mbPerSec": round(mbps, 2)},
                )
                last_emit = now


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


def start_preset_pack_job(
    config: StudioConfig,
    jobs: JobManager,
    *,
    action: str = "download",
    url: str | None = None,
    file_path: str | None = None,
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
                tar_url = base if base.endswith(".tar.gz") else f"{base}/{DATA_FILE}"
                tar_path = tmp_dir / DATA_FILE
                jobs.update_progress(rec, stage="downloading", stage_label="正在下载预设字迹包（约 211 MB）...", progress=0.05, step=1)
                _stream_download(tar_url, tar_path, jobs, rec, label="下载预设包")

                # If custom mirror provides SHA256SUMS, read it; otherwise fallback to pinned official hash
                if not base.endswith(".tar.gz"):
                    try:
                        sums_path = tmp_dir / "SHA256SUMS"
                        _stream_download(f"{base}/SHA256SUMS", sums_path, jobs, rec, label="下载校验文件")
                        for ln in sums_path.read_text(encoding="utf-8", errors="replace").splitlines():
                            parts = ln.strip().split()
                            if len(parts) >= 2 and parts[-1].endswith(DATA_FILE):
                                expected_sha = parts[0].lower()
                                break
                    except Exception:
                        jobs.append_log(rec, "使用内置官方 SHA-256 校验值进行验证。", level="info")

            if rec.cancel_event.is_set():
                raise ApiError("JOB_CANCELLED", "任务已取消")

            if not skip_sha256:
                jobs.update_progress(rec, stage="verifying", stage_label="正在验证 SHA-256 完整性...", progress=0.84, step=2)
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
    action: str,
    models_url: str | None = None,
    models_file_path: str | None = None,
    sdt_dir: str | None = None,
    sdt_data_dir: str | None = None,
    sdt_zh_ckpt: str | None = None,
    sdt_en_ckpt: str | None = None,
    cuda_index_url: str | None = None,
    pip_mirror: str | None = None,
    skip_sha256: bool = False,
) -> JobRecord:
    """Install or configure components of the optional GPU ML pack inside <dataRoot>/ml-ext/."""
    valid_actions = ("download_models", "install_torch_cuda", "fetch_sdt_code", "configure_sdt")
    if action not in valid_actions:
        raise ApiError("INVALID_REQUEST", f"不支持的 ML 扩展包操作：{action}，可选：{', '.join(valid_actions)}")

    job = jobs.create("ml_install", total_steps=3, stage_label=f"准备执行 ML 扩展操作：{action}")

    def _work(rec: JobRecord) -> None:
        if action == "download_models":
            tmp_dir = Path(tempfile.mkdtemp(prefix="holograph_ml_", dir=str(config.data_root / "tmp")))
            try:
                if models_file_path:
                    tar_path = Path(models_file_path).resolve()
                    if not tar_path.is_file():
                        raise ApiError("INVALID_REQUEST", f"找不到模型归档：{models_file_path}")
                else:
                    base = (models_url or f"https://github.com/{UPSTREAM_REPO}/releases/download/{DATA_TAG}").rstrip("/")
                    tar_url = base if base.endswith(".tar.gz") else f"{base}/{MODELS_FILE}"
                    tar_path = tmp_dir / MODELS_FILE
                    _stream_download(tar_url, tar_path, jobs, rec, label="下载识别器模型")
                if not skip_sha256:
                    jobs.update_progress(rec, stage="verifying", stage_label="正在校验模型 SHA-256...", progress=0.85, step=2)
                    actual = sha256_file(tar_path)
                    if actual.lower() != MODELS_SHA256.lower():
                        raise ApiError("SHA256_MISMATCH", f"识别器模型包校验失败：{actual[:16]}...")
                jobs.update_progress(rec, stage="extracting", stage_label="正在解压识别器模型...", progress=0.92, step=3)
                members = safe_extract_tar(tar_path, config.data_root, {"data", "runs"})
                jobs.mark_succeeded(rec, {"action": action, "extractedCount": len(members), "assets": inspect_assets(config)})
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            return

        if action == "fetch_sdt_code":
            tmp_dir = Path(tempfile.mkdtemp(prefix="holograph_sdt_", dir=str(config.data_root / "tmp")))
            try:
                zpath = tmp_dir / "sdt-main.zip"
                _stream_download(SDT_REPO_ZIP, zpath, jobs, rec, label="下载 SDT 源码")
                jobs.update_progress(rec, stage="extracting", stage_label="正在解压 SDT 源码...", progress=0.88, step=2)
                ext = tmp_dir / "ext"
                with zipfile.ZipFile(zpath, "r") as zf:
                    zf.extractall(ext)
                inner = next((p for p in ext.iterdir() if p.is_dir()), None)
                if inner is None:
                    raise ApiError("INVALID_ARCHIVE", "SDT 源码压缩包结构异常")
                target = config.ml_ext_dir / "sdt"
                target.mkdir(parents=True, exist_ok=True)
                # Copy code without wiping any existing model_zoo checkpoints
                for item in inner.iterdir():
                    dst = target / item.name
                    if item.is_dir():
                        shutil.copytree(item, dst, dirs_exist_ok=True)
                    else:
                        shutil.copy2(item, dst)
                os.environ["FN_SDT"] = str(target)
                jobs.mark_succeeded(rec, {"action": action, "sdtDir": str(target), "assets": inspect_assets(config)})
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            return

        if action == "configure_sdt":
            jobs.update_progress(rec, stage="configuring", stage_label="正在配置 SDT 权重与内容文件...", progress=0.3, step=1)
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
            jobs.mark_succeeded(rec, {"action": action, "assets": inspect_assets(config)})
            return

        if action == "install_torch_cuda":
            gpu = probe_gpu()
            if not gpu["nvidiaSmiDetected"] and not gpu["cudaAvailable"]:
                raise ApiError(
                    "CUDA_UNAVAILABLE",
                    "未检测到 NVIDIA GPU，无法安装 CUDA 版 PyTorch 扩展包。",
                    hint="macOS 或无 NVIDIA 显卡的设备可直接导入在 Windows GPU 上生成的 .holograph-hand 档案进行 CPU 渲染。",
                )
            target_sp = config.ml_site_packages
            target_sp.mkdir(parents=True, exist_ok=True)
            idx = cuda_index_url or "https://download.pytorch.org/whl/cu124"
            cmd = [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--upgrade",
                "--target",
                str(target_sp),
                "--extra-index-url",
                idx,
                "torch>=2.1",
                "torchvision>=0.16",
                "easydict",
                "einops",
                "pyyaml",
                "lmdb",
                "pillow-heif",
            ]
            if pip_mirror:
                cmd += ["-i", pip_mirror]
            jobs.update_progress(rec, stage="installing", stage_label="正在独立目录安装 PyTorch CUDA 扩展包...", progress=0.15, step=1)
            jobs.append_log(rec, "Running: " + " ".join(cmd))
            proc = subprocess.Popen(
                cmd,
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
            assert proc.stdout is not None
            for line in proc.stdout:
                jobs.append_log(rec, line)
            rc = proc.wait()
            jobs.register_process(rec, None)
            if rec.cancel_event.is_set():
                raise ApiError("JOB_CANCELLED", "安装已取消")
            if rc != 0:
                raise ApiError("ML_INSTALL_FAILED", f"PyTorch CUDA 扩展安装失败（退出码 {rc}）", hint="请检查网络或配置镜像源。")
            if str(target_sp) not in sys.path:
                sys.path.append(str(target_sp))
            jobs.mark_succeeded(rec, {"action": action, "sitePackages": str(target_sp), "assets": inspect_assets(config)})

    jobs.start_thread(job, _work)
    return job
