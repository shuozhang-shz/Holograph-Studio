"""FastAPI HTTP/JSON + SSE sidecar application for Holograph Studio (/api/v1)."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import hmac
import json
import os
import shutil
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse

from . import API_VERSION, __version__
from .assets import inspect_assets, start_ml_pack_job, start_preset_pack_job, start_tinytex_install_job
from .catalog import (
    INKS_CATALOG,
    LOOKS_CATALOG,
    PENS_CATALOG,
    SCENE_OPTIONS,
    get_licenses_info,
    list_papers,
    list_preset_hands,
    list_templates,
)
from .config import StudioConfig
from .errors import ApiError
from .jobs import JobManager
from .profiles import (
    delete_profile,
    export_holograph_hand,
    generate_sheets,
    import_holograph_hand,
    list_profiles,
    rename_profile,
    start_profile_build_job,
    start_profile_pregen_job,
)
from .render_service import export_render_outputs, resolve_render_artifact, start_render_job
from .runtime_shim import (
    apply_upstream_shims,
    arch_name,
    discover_pandoc,
    discover_texbin,
    invalidate_probe_caches,
    platform_name,
    probe_gpu,
    probe_pandoc,
    probe_tex,
)

ALLOWED_CORS_ORIGINS = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


def _extract_token(request: Request) -> str | None:
    auth = request.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        return auth[7:].strip()
    hdr = request.headers.get("x-holograph-token")
    if hdr:
        return hdr.strip()
    qtok = request.query_params.get("token")
    if qtok:
        return qtok.strip()
    return None


def _strip_internal(obj: Any) -> Any:
    """Remove private _internal fields before serializing job results to HTTP clients."""
    if isinstance(obj, dict):
        return {k: _strip_internal(v) for k, v in obj.items() if k != "_internal"}
    if isinstance(obj, list):
        return [_strip_internal(x) for x in obj]
    return obj


def create_app(
    config: StudioConfig,
    *,
    token: str | None = None,
    on_startup: Callable[[], None] | None = None,
    on_shutdown_request: Callable[[], None] | None = None,
) -> FastAPI:
    """Build the configured FastAPI sidecar app."""
    apply_upstream_shims(config)
    jobs = JobManager()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if on_startup is not None:
            on_startup()
        try:
            yield
        finally:
            jobs.cancel_all()

    app = FastAPI(title="Holograph Studio Sidecar", version=__version__, lifespan=lifespan)
    app.state.config = config
    app.state.jobs = jobs
    app.state.token = token

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Holograph-Token"],
    )

    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        if request.method == "OPTIONS":
            return await call_next(request)
        if token and request.url.path.startswith("/api/"):
            supplied = _extract_token(request)
            if not supplied or not hmac.compare_digest(supplied, token):
                return JSONResponse(
                    status_code=401,
                    content=ApiError(
                        "UNAUTHORIZED",
                        "缺少或无效的本地 Sidecar 访问令牌。",
                        status_code=401,
                        hint="请在请求头携带 Authorization: Bearer <token> 或 X-Holograph-Token。",
                    ).to_payload(),
                )
        return await call_next(request)

    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content=ApiError("INTERNAL_ERROR", f"{type(exc).__name__}: {exc}", status_code=500).to_payload(),
        )

    # ------------------------------------------------------------------ Health
    @app.get("/api/v1/health")
    def get_health(fresh: bool = False):
        if fresh:
            invalidate_probe_caches()
        tex_bin = discover_texbin(config)
        pandoc_bin = discover_pandoc(config)
        # Parallelize external subprocess probes (TeX + Pandoc + GPU/PyTorch) for snappy cold boot!
        with ThreadPoolExecutor(max_workers=3) as pool:
            f_tex = pool.submit(probe_tex, tex_bin, force_refresh=fresh)
            f_pan = pool.submit(probe_pandoc, pandoc_bin, force_refresh=fresh)
            f_gpu = pool.submit(probe_gpu, config, force_refresh=fresh)
            tex_info = f_tex.result()
            pandoc_info = f_pan.result()
            gpu_info = f_gpu.result()

        assets_info = inspect_assets(config, force_refresh_gpu=False)
        paths_info = config.to_paths_dict()

        can_build = bool(assets_info["ready"])
        gpu_out = {**gpu_info, "canBuildProfiles": can_build}

        return {
            "status": "ok",
            "connection": "live",
            "apiVersion": API_VERSION,
            "sidecarVersion": __version__,
            "holographVersion": "0.1.0",
            "platform": platform_name(),
            "arch": arch_name(),
            "python": {
                "version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
                "executable": sys.executable,
            },
            "tex": tex_info,
            "pandoc": pandoc_info,
            "gpu": gpu_out,
            "assets": assets_info,
            "paths": paths_info,
            # Frontend RuntimeHealth structured cards (docs/design-spec.md & frontend/src/types/holograph.ts)
            "sidecar": {
                "installed": True,
                "healthy": True,
                "version": f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} · Sidecar {__version__}",
                "path": sys.executable,
                "detailZh": "本地 Holograph Python 引擎服务运行正常。",
                "detailEn": "Local Holograph Python sidecar is healthy and ready.",
            },
            "xelatex": {
                "installed": tex_info["available"],
                "healthy": tex_info["available"] and len(tex_info["missingFonts"]) == 0,
                "version": tex_info["version"] or "Not Found",
                "pandocVersion": pandoc_info["version"] or "Not Found",
                "path": tex_info["binDir"],
                "packagesVerified": tex_info["packagesVerified"],
                "fontsVerified": tex_info["fontsVerified"],
                "missingFonts": tex_info["missingFonts"],
                "detailZh": (
                    "XeLaTeX 与 kpsewhich 就绪。"
                    if tex_info["available"] and not tex_info["missingFonts"]
                    else "未检测到完整 XeLaTeX/TinyTeX（需同时包含 xelatex、kpsewhich 及 STIX2/Fandol 字体）。"
                ),
                "detailEn": (
                    "XeLaTeX & kpsewhich verified."
                    if tex_info["available"] and not tex_info["missingFonts"]
                    else "Bundled TinyTeX / XeLaTeX not ready yet."
                ),
            },
            "presetPack": {
                "installed": assets_info["presetPackInstalled"],
                "healthy": assets_info["presetPackInstalled"],
                "version": "data-v1 (holograph-data-v1.tar.gz)",
                "path": str(config.data_root / "data" / "p3"),
                "sizeMb": 202,
                "presetsInstalled": assets_info["presetsReadyCount"],
                "presetsTotal": assets_info["presetsTotalCount"],
                "sha256Verified": assets_info["presetPackInstalled"],
                "detailZh": f"已安装 {assets_info['presetsReadyCount']}/{assets_info['presetsTotalCount']} 套预设字迹与数学符号包（CC BY-NC-SA 4.0）。",
                "detailEn": f"{assets_info['presetsReadyCount']}/{assets_info['presetsTotalCount']} preset hands & MathWriting symbols installed (CC BY-NC-SA 4.0).",
            },
            "mlPack": {
                "installed": assets_info["ready"],
                "healthy": assets_info["ready"],
                "ready": assets_info["ready"],
                "version": "PyTorch CUDA + SDT + holograph-models-v1",
                "path": str(config.ml_ext_dir),
                "sizeMb": 3200,
                "gpuAvailable": assets_info["gpuAvailable"],
                "gpuName": assets_info["gpuName"],
                "vramMb": assets_info["vramMb"],
                "torchInstalled": assets_info["torchInstalled"],
                "torchVersion": assets_info["torchVersion"],
                "cudaAvailable": assets_info["cudaAvailable"],
                "torchCudaReady": assets_info["torchCudaReady"],
                "sdtCodeReady": assets_info["sdtCodeReady"],
                "sdtWeightsReady": assets_info["sdtWeightsReady"],
                "sdtContentReady": assets_info["sdtContentReady"],
                "recognisersReady": assets_info["recognisersReady"],
                "modelsInstalled": assets_info["modelsInstalled"],
                "missingPackages": assets_info["missingPackages"],
                "missingCheckpoints": assets_info["missingCheckpoints"],
                "missingMlFiles": assets_info["missingMlFiles"],
                "reason": assets_info["reason"],
                "detailZh": assets_info["reason"],
                "detailEn": (
                    "GPU personal-handwriting pack is ready."
                    if assets_info["ready"]
                    else "Only needed to train personal hands locally; preset & imported hands run on CPU."
                ),
            },
        }

    # ------------------------------------------------------------------ Catalogs
    @app.get("/api/v1/hands")
    def get_hands():
        return {
            "presets": list_preset_hands(config),
            "profiles": list_profiles(config),
        }

    @app.get("/api/v1/papers")
    def get_papers():
        import holograph.env as h_env

        return {
            "papers": list_papers(),
            "aliases": dict(h_env.PAPER_ALIAS),
        }

    @app.get("/api/v1/pens")
    def get_pens():
        return {
            "pens": PENS_CATALOG,
            "inks": INKS_CATALOG,
            "looks": LOOKS_CATALOG,
            "scene": SCENE_OPTIONS,
        }

    @app.get("/api/v1/templates")
    def get_templates():
        return {"templates": list_templates(config)}

    @app.get("/api/v1/licenses")
    def get_licenses():
        return get_licenses_info(config)

    # ------------------------------------------------------------------ Rendering & Jobs
    @app.post("/api/v1/render")
    async def post_render(request: Request):
        body = await request.json()
        sync_mode = bool(body.get("sync", False))
        job = start_render_job(config, jobs, body, token=token)
        if sync_mode:
            timeout = float(body.get("timeoutSec", 180.0))
            finished = await asyncio.to_thread(job.done_event.wait, timeout)
            if not finished:
                return JSONResponse(
                    status_code=202,
                    content={
                        "jobId": job.job_id,
                        "status": job.status,
                        "eventsUrl": f"/api/v1/jobs/{job.job_id}/events",
                        "pollUrl": f"/api/v1/jobs/{job.job_id}",
                    },
                )
            if job.status == "failed" and job.error:
                raise ApiError(
                    job.error.get("code", "RENDER_FAILED"),
                    job.error.get("message", "渲染失败"),
                    status_code=400,
                    hint=job.error.get("hint"),
                    details=job.error.get("details"),
                )
            if job.status == "cancelled":
                raise ApiError("JOB_CANCELLED", "渲染已取消", status_code=499)
            return JSONResponse(status_code=200, content=_strip_internal(job.result or {}))

        return JSONResponse(
            status_code=202,
            content={
                "jobId": job.job_id,
                "status": job.status,
                "eventsUrl": f"/api/v1/jobs/{job.job_id}/events",
                "pollUrl": f"/api/v1/jobs/{job.job_id}",
            },
        )

    @app.get("/api/v1/render/{job_id}/pdf")
    def get_render_pdf(job_id: str):
        path, mime = resolve_render_artifact(config, jobs, job_id, "pdf_file")
        return FileResponse(path, media_type=mime, filename=path.name)

    @app.get("/api/v1/render/{job_id}/pages/{page}/{look}")
    def get_render_page(job_id: str, page: int, look: str, thumb: bool = False):
        path, mime = resolve_render_artifact(config, jobs, job_id, look, page=page, thumb=thumb)
        return FileResponse(path, media_type=mime, filename=path.name)

    @app.post("/api/v1/render/{job_id}/export")
    async def post_render_export(job_id: str, request: Request):
        body = await request.json() if (await request.body()) else {}
        looks = body.get("looks")
        if looks is None and body.get("look"):
            looks = [body["look"]]
        return export_render_outputs(
            config,
            jobs,
            job_id,
            target_path=body.get("targetPath"),
            target_dir=body.get("targetDir") or body.get("destDir"),
            file_name=body.get("fileName"),
            stem=body.get("stem"),
            looks=looks,
            fmt=body.get("format"),
        )

    @app.get("/api/v1/jobs")
    def get_jobs(kind: str | None = None):
        return {"jobs": [_strip_internal(j) for j in jobs.list_jobs(kind=kind)]}

    @app.get("/api/v1/jobs/{job_id}")
    def get_job(job_id: str):
        rec = jobs.get(job_id)
        if rec is None:
            raise ApiError("JOB_NOT_FOUND", f"找不到任务 {job_id}。", status_code=404)
        return _strip_internal(rec.to_dict())

    @app.get("/api/v1/jobs/{job_id}/events")
    async def get_job_events(job_id: str):
        if jobs.get(job_id) is None:
            raise ApiError("JOB_NOT_FOUND", f"找不到任务 {job_id}。", status_code=404)
        return StreamingResponse(
            jobs.sse_stream(job_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/v1/jobs/{job_id}/cancel")
    def post_job_cancel(job_id: str):
        rec = jobs.cancel(job_id)
        if rec is None:
            raise ApiError("JOB_NOT_FOUND", f"找不到任务 {job_id}。", status_code=404)
        return _strip_internal(rec.to_dict())

    # ------------------------------------------------------------------ Sheets
    @app.post("/api/v1/sheets/generate")
    async def post_sheets_generate(request: Request):
        body = await request.json() if (await request.body()) else {}
        sheets = body.get("sheets") or body.get("which")
        fmt = body.get("format", "both")
        out_dir = body.get("outDir")
        return generate_sheets(config, sheets=sheets, fmt=fmt, out_dir=out_dir)

    @app.get("/api/v1/sheets/web")
    def get_web_sheet():
        html_path = config.vendor_dir / "glyphsheet" / "index.html"
        if not html_path.is_file():
            raise ApiError("INTERNAL_ERROR", "找不到内置网页版收集单 index.html。", status_code=404)
        return HTMLResponse(html_path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ Uploads (browser-mode helper)
    @app.post("/api/v1/uploads")
    async def post_uploads(files: list[UploadFile] = File(...)):
        batch_dir = config.uploads_cache_dir / uuid.uuid4().hex[:12]
        batch_dir.mkdir(parents=True, exist_ok=True)
        saved: list[dict[str, Any]] = []
        for uf in files:
            safe_name = Path(uf.filename or "upload.bin").name
            dst = batch_dir / safe_name
            data = await uf.read()
            dst.write_bytes(data)
            saved.append({"filename": safe_name, "path": str(dst), "sizeBytes": len(data)})
        return {"batchDir": str(batch_dir), "paths": [x["path"] for x in saved], "files": saved}

    # ------------------------------------------------------------------ Personal Hand Profiles
    @app.get("/api/v1/profiles")
    def get_profiles():
        return {"profiles": list_profiles(config)}

    @app.post("/api/v1/profiles/build")
    async def post_profiles_build(request: Request):
        body = await request.json()
        job = start_profile_build_job(
            config,
            jobs,
            name=str(body.get("name") or ""),
            source_type=str(body.get("sourceType") or "pdfs"),
            input_paths=list(body.get("inputPaths") or body.get("fileNames") or []),
            mode=str(body.get("mode") or "fast"),
            sheet_kind=body.get("sheetKind"),
            base_profile=body.get("baseProfile"),
            min_own=int(body.get("minOwn", 3)),
            steps=int(body["steps"]) if body.get("steps") is not None else None,
            force=bool(body.get("force", False)),
        )
        return JSONResponse(
            status_code=202,
            content={
                "jobId": job.job_id,
                "status": job.status,
                "eventsUrl": f"/api/v1/jobs/{job.job_id}/events",
                "pollUrl": f"/api/v1/jobs/{job.job_id}",
            },
        )

    @app.post("/api/v1/profiles/{name}/pregen")
    async def post_profile_pregen(name: str, request: Request):
        body = await request.json() if (await request.body()) else {}
        job = start_profile_pregen_job(
            config,
            jobs,
            name=name,
            count=int(body.get("count", 3500)),
            variants=int(body.get("variants", 8)),
        )
        return JSONResponse(
            status_code=202,
            content={
                "jobId": job.job_id,
                "status": job.status,
                "eventsUrl": f"/api/v1/jobs/{job.job_id}/events",
                "pollUrl": f"/api/v1/jobs/{job.job_id}",
            },
        )

    @app.patch("/api/v1/profiles/{name}")
    async def patch_profile(name: str, request: Request):
        body = await request.json()
        new_name = str(body.get("newName") or "")
        return {"profile": rename_profile(config, name, new_name)}

    @app.delete("/api/v1/profiles/{name}")
    def del_profile(name: str):
        return delete_profile(config, name)

    @app.post("/api/v1/profiles/{name}/export")
    async def post_profile_export(name: str, request: Request):
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else {}
        return export_holograph_hand(
            config,
            name,
            target_path=body.get("targetPath"),
            include_finetuned_model=bool(body.get("includeFinetunedModel", False)),
        )

    @app.post("/api/v1/profiles/import")
    async def post_profile_import(request: Request):
        ctype = (request.headers.get("content-type") or "").lower()
        if "multipart/form-data" in ctype:
            form = await request.form()
            up = form.get("file")
            if up is None or not hasattr(up, "read"):
                raise ApiError("INVALID_REQUEST", "请上传 .holograph-hand 文件。")
            tmp_bundle = config.uploads_cache_dir / f"import_{uuid.uuid4().hex[:10]}.holograph-hand"
            tmp_bundle.write_bytes(await up.read())
            try:
                return import_holograph_hand(
                    config,
                    tmp_bundle,
                    target_name=str(form.get("targetName") or "").strip() or None,
                    overwrite=str(form.get("overwrite", "")).lower() in ("true", "1", "yes"),
                )
            finally:
                tmp_bundle.unlink(missing_ok=True)
        body = await request.json()
        return import_holograph_hand(
            config,
            str(body.get("bundlePath") or ""),
            target_name=body.get("targetName"),
            overwrite=bool(body.get("overwrite", False)),
        )

    # ------------------------------------------------------------------ Assets & Settings
    @app.post("/api/v1/assets/preset-pack")
    async def post_preset_pack(request: Request):
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else {}
        job = start_preset_pack_job(
            config,
            jobs,
            action=str(body.get("action") or ("import_file" if body.get("filePath") else "download")),
            url=body.get("url"),
            file_path=body.get("filePath"),
            mirror=str(body.get("mirror") or "auto"),
            skip_sha256=bool(body.get("skipSha256", False)),
        )
        return JSONResponse(
            status_code=202,
            content={
                "jobId": job.job_id,
                "status": job.status,
                "eventsUrl": f"/api/v1/jobs/{job.job_id}/events",
                "pollUrl": f"/api/v1/jobs/{job.job_id}",
            },
        )

    @app.post("/api/v1/assets/ml-pack")
    async def post_ml_pack(request: Request):
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else {}
        action = str(body.get("action") or "status")
        if action == "status":
            return {
                "gpu": probe_gpu(config, force_refresh=True),
                "assets": inspect_assets(config, force_refresh_gpu=False),
                "mlExtDir": str(config.ml_ext_dir),
            }
        job = start_ml_pack_job(
            config,
            jobs,
            action=action,
            mirror=str(body.get("mirror") or "auto"),
            models_url=body.get("modelsUrl"),
            models_file_path=body.get("modelsFilePath"),
            sdt_dir=body.get("sdtDir"),
            sdt_data_dir=body.get("sdtDataDir"),
            sdt_zh_ckpt=body.get("sdtZhCkpt"),
            sdt_en_ckpt=body.get("sdtEnCkpt"),
            sdt_zh_url=body.get("sdtZhUrl"),
            sdt_en_url=body.get("sdtEnUrl"),
            sdt_zip_url=body.get("sdtZipUrl"),
            cuda_index_url=body.get("cudaIndexUrl"),
            pip_mirror=body.get("pipMirror"),
            skip_sha256=bool(body.get("skipSha256", False)),
            force=bool(body.get("force", False)),
        )
        return JSONResponse(
            status_code=202,
            content={
                "jobId": job.job_id,
                "status": job.status,
                "eventsUrl": f"/api/v1/jobs/{job.job_id}/events",
                "pollUrl": f"/api/v1/jobs/{job.job_id}",
            },
        )

    @app.post("/api/v1/assets/tinytex")
    async def post_tinytex_install(request: Request):
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else {}
        job = start_tinytex_install_job(
            config,
            jobs,
            mirror=str(body.get("mirror") or "auto"),
            url=body.get("url"),
        )
        return JSONResponse(
            status_code=202,
            content={
                "jobId": job.job_id,
                "status": job.status,
                "eventsUrl": f"/api/v1/jobs/{job.job_id}/events",
                "pollUrl": f"/api/v1/jobs/{job.job_id}",
            },
        )

    @app.get("/api/v1/settings/paths")
    def get_settings_paths():
        return config.to_paths_dict()

    @app.put("/api/v1/settings/paths")
    async def put_settings_paths(request: Request):
        body = await request.json()
        config.update_paths(body)
        apply_upstream_shims(config)
        invalidate_probe_caches()
        return config.to_paths_dict()

    @app.post("/api/v1/cache/clear")
    async def post_cache_clear(request: Request):
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else {}
        targets = set(body.get("targets") or ["texmath", "figures", "renders"])
        cleared: list[str] = []
        if "texmath" in targets:
            p = config.cache_dir / "texmath_cache.pkl"
            if p.exists():
                p.unlink()
                cleared.append("texmath")
        if "figures" in targets:
            p = config.cache_dir / "fig_cache.pkl"
            if p.exists():
                p.unlink()
                cleared.append("figures")
        if "renders" in targets:
            if config.renders_cache_dir.is_dir():
                shutil.rmtree(config.renders_cache_dir, ignore_errors=True)
                config.renders_cache_dir.mkdir(parents=True, exist_ok=True)
                cleared.append("renders")
        if "uploads" in targets:
            if config.uploads_cache_dir.is_dir():
                shutil.rmtree(config.uploads_cache_dir, ignore_errors=True)
                config.uploads_cache_dir.mkdir(parents=True, exist_ok=True)
                cleared.append("uploads")
        return {"cleared": cleared, "paths": config.to_paths_dict()}

    @app.post("/api/v1/shutdown")
    def post_shutdown():
        jobs.cancel_all()
        if on_shutdown_request is not None:
            on_shutdown_request()
        return {"status": "shutting_down"}

    return app
