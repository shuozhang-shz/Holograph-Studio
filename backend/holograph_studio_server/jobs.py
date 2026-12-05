"""Async background job manager with SSE event fan-out and clean cancellation."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def strip_internal(obj: Any) -> Any:
    """Recursively remove server-private _internal keys before exposing payloads via HTTP/SSE."""
    if isinstance(obj, dict):
        return {k: strip_internal(v) for k, v in obj.items() if k != "_internal"}
    if isinstance(obj, list):
        return [strip_internal(x) for x in obj]
    return obj


@dataclass
class JobRecord:
    job_id: str
    kind: str
    status: str = "queued"  # queued | running | succeeded | failed | cancelled
    stage: str = "queued"
    stage_label: str = "排队中..."
    progress: float = 0.0
    step: int = 0
    total_steps: int = 1
    started_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    created_mono: float = field(default_factory=time.monotonic)
    finished_mono: float | None = None
    logs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    active_proc: subprocess.Popen[Any] | None = field(default=None, repr=False)
    done_event: threading.Event = field(default_factory=threading.Event, repr=False)

    @property
    def is_terminal(self) -> bool:
        return self.status in ("succeeded", "failed", "cancelled")

    @property
    def elapsed_ms(self) -> int:
        end = self.finished_mono if self.finished_mono is not None else time.monotonic()
        return max(0, int((end - self.created_mono) * 1000))

    def to_dict(self) -> dict[str, Any]:
        return {
            "jobId": self.job_id,
            "kind": self.kind,
            "status": self.status,
            "stage": self.stage,
            "stageLabel": self.stage_label,
            "progress": round(float(self.progress), 4),
            "step": self.step,
            "totalSteps": self.total_steps,
            "startedAt": self.started_at,
            "updatedAt": self.updated_at,
            "elapsedMs": self.elapsed_ms,
            "logs": list(self.logs[-300:]),
            "warnings": list(self.warnings),
            "metrics": dict(self.metrics),
            "result": strip_internal(self.result),
            "error": self.error,
        }


class JobManager:
    """Thread-safe job registry supporting FastAPI SSE consumers and subprocess cancellation."""

    def __init__(self, max_history: int = 100) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[tuple[str, dict[str, Any]] | None]]]] = {}
        self._max_history = max_history

    def create(self, kind: str, *, total_steps: int = 1, stage_label: str = "排队中...") -> JobRecord:
        jid = f"job_{uuid.uuid4().hex[:16]}"
        rec = JobRecord(job_id=jid, kind=kind, total_steps=total_steps, stage_label=stage_label)
        with self._lock:
            self._jobs[jid] = rec
            self._subscribers[jid] = []
            # Trim oldest terminal jobs if over limit
            if len(self._jobs) > self._max_history:
                terminal = [j for j in self._jobs.values() if j.is_terminal]
                terminal.sort(key=lambda j: j.created_mono)
                for old in terminal[: max(0, len(self._jobs) - self._max_history)]:
                    self._jobs.pop(old.job_id, None)
                    self._subscribers.pop(old.job_id, None)
        return rec

    def get(self, job_id: str) -> JobRecord | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self, kind: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [j for j in self._jobs.values() if kind is None or j.kind == kind]
            items.sort(key=lambda j: j.created_mono, reverse=True)
            return [j.to_dict() for j in items[:50]]

    def start_thread(self, job: JobRecord, target: Callable[[JobRecord], None]) -> None:
        def _runner() -> None:
            try:
                self.update_progress(job, status="running", stage="starting", stage_label="正在启动任务...", progress=0.02)
                target(job)
                if not job.is_terminal:
                    if job.cancel_event.is_set():
                        self.mark_cancelled(job)
                    else:
                        self.mark_succeeded(job, job.result or {})
            except Exception as exc:
                if job.cancel_event.is_set():
                    self.mark_cancelled(job)
                else:
                    from .errors import ApiError

                    if isinstance(exc, ApiError):
                        self.mark_failed(job, exc.code, exc.message, hint=exc.hint, details=exc.details)
                    else:
                        self.mark_failed(job, "INTERNAL_ERROR", f"{type(exc).__name__}: {exc}")
            finally:
                job.done_event.set()

        t = threading.Thread(target=_runner, name=f"holograph-{job.job_id}", daemon=True)
        t.start()

    def _publish(self, job_id: str, event_name: str, payload: dict[str, Any], *, close: bool = False) -> None:
        with self._lock:
            subs = list(self._subscribers.get(job_id, []))
        for loop, q in subs:
            try:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(q.put_nowait, (event_name, payload))
                    if close:
                        loop.call_soon_threadsafe(q.put_nowait, None)
            except Exception:
                pass

    def update_progress(
        self,
        job: JobRecord,
        *,
        status: str | None = None,
        stage: str | None = None,
        stage_label: str | None = None,
        progress: float | None = None,
        step: int | None = None,
        total_steps: int | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            if job.is_terminal:
                return
            if status is not None:
                job.status = status
            if stage is not None:
                job.stage = stage
            if stage_label is not None:
                job.stage_label = stage_label
            if progress is not None:
                job.progress = max(0.0, min(1.0, float(progress)))
            if step is not None:
                job.step = step
            if total_steps is not None:
                job.total_steps = total_steps
            if metrics is not None:
                job.metrics.update(metrics)
            job.updated_at = utc_now_iso()
            payload = {
                "jobId": job.job_id,
                "status": job.status,
                "stage": job.stage,
                "stageLabel": job.stage_label,
                "progress": round(job.progress, 4),
                "step": job.step,
                "totalSteps": job.total_steps,
                "elapsedMs": job.elapsed_ms,
                "metrics": dict(job.metrics),
            }
        self._publish(job.job_id, "progress", payload)

    def append_log(self, job: JobRecord, line: str, *, level: str = "info") -> None:
        clean = line.rstrip("\r\n")
        if not clean:
            return
        with self._lock:
            job.logs.append(clean)
            if len(job.logs) > 2000:
                del job.logs[:500]
            if level == "warn":
                job.warnings.append(clean)
            job.updated_at = utc_now_iso()
        self._publish(job.job_id, "log", {"level": level, "line": clean, "ts": utc_now_iso()})

    def register_process(self, job: JobRecord, proc: subprocess.Popen[Any] | None) -> None:
        with self._lock:
            job.active_proc = proc
            already_cancelled = job.cancel_event.is_set()
        if already_cancelled and proc is not None:
            self._terminate_proc(proc)

    def mark_succeeded(self, job: JobRecord, result: dict[str, Any]) -> None:
        with self._lock:
            if job.is_terminal:
                return
            job.status = "succeeded"
            job.stage = "completed"
            job.stage_label = "完成"
            job.progress = 1.0
            job.step = job.total_steps
            job.result = result
            job.active_proc = None
            job.finished_mono = time.monotonic()
            job.updated_at = utc_now_iso()
            payload = {
                "jobId": job.job_id,
                "status": "succeeded",
                "elapsedMs": job.elapsed_ms,
                "result": strip_internal(result),
                "warnings": list(job.warnings),
            }
        job.done_event.set()
        self._publish(job.job_id, "completed", payload, close=True)

    def mark_failed(
        self,
        job: JobRecord,
        code: str,
        message: str,
        *,
        hint: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            if job.is_terminal:
                return
            job.status = "failed"
            job.stage = "failed"
            job.stage_label = "失败"
            job.error = {"code": code, "message": message, "hint": hint, "details": details or {}}
            job.active_proc = None
            job.finished_mono = time.monotonic()
            job.updated_at = utc_now_iso()
            payload = {"jobId": job.job_id, "status": "failed", "elapsedMs": job.elapsed_ms, "error": job.error}
        job.done_event.set()
        self._publish(job.job_id, "failed", payload, close=True)

    def mark_cancelled(self, job: JobRecord) -> None:
        with self._lock:
            if job.is_terminal:
                return
            job.status = "cancelled"
            job.stage = "cancelled"
            job.stage_label = "已取消"
            job.active_proc = None
            job.finished_mono = time.monotonic()
            job.updated_at = utc_now_iso()
            payload = {"jobId": job.job_id, "status": "cancelled", "elapsedMs": job.elapsed_ms}
        job.done_event.set()
        self._publish(job.job_id, "cancelled", payload, close=True)

    @staticmethod
    def _terminate_proc(proc: subprocess.Popen[Any]) -> None:
        try:
            if proc.poll() is not None:
                return
            if os.name == "nt":
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
            else:
                pgid: int | None = None
                try:
                    pgid = os.getpgid(proc.pid)
                except Exception:
                    pgid = None
                own_pgid: int | None = None
                try:
                    own_pgid = os.getpgrp()
                except Exception:
                    own_pgid = None
                use_pg = pgid is not None and own_pgid is not None and pgid != own_pgid
                if use_pg and pgid is not None:
                    try:
                        os.killpg(pgid, signal.SIGTERM)
                    except Exception:
                        proc.terminate()
                else:
                    proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    if use_pg and pgid is not None:
                        try:
                            os.killpg(pgid, getattr(signal, "SIGKILL", 9))
                        except Exception:
                            proc.kill()
                    else:
                        proc.kill()
        except Exception:
            pass

    def cancel(self, job_id: str) -> JobRecord | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.is_terminal:
                return job
            job.cancel_event.set()
            proc = job.active_proc
        if proc is not None:
            self._terminate_proc(proc)
        self.mark_cancelled(job)
        return job

    def cancel_all(self) -> None:
        with self._lock:
            ids = [jid for jid, j in self._jobs.items() if not j.is_terminal]
        for jid in ids:
            self.cancel(jid)

    async def sse_stream(self, job_id: str):
        """Async generator producing SSE frames for a job, replaying initial state safely."""
        job = self.get(job_id)
        if job is None:
            yield f"event: failed\ndata: {json.dumps({'error': {'code': 'JOB_NOT_FOUND', 'message': 'Job not found'}})}\n\n"
            return

        loop = asyncio.get_running_loop()
        q: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()

        with self._lock:
            snap = job.to_dict()
            terminal = job.is_terminal
            if not terminal:
                self._subscribers.setdefault(job_id, []).append((loop, q))

        # Send initial snapshot
        yield f"event: progress\ndata: {json.dumps(snap, ensure_ascii=False)}\n\n"
        if terminal:
            ev = "completed" if snap["status"] == "succeeded" else snap["status"]
            yield f"event: {ev}\ndata: {json.dumps(snap, ensure_ascii=False)}\n\n"
            return

        try:
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if item is None:
                    break
                ev_name, payload = item
                yield f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        finally:
            with self._lock:
                subs = self._subscribers.get(job_id)
                if subs:
                    self._subscribers[job_id] = [(lp, qq) for lp, qq in subs if qq is not q]
