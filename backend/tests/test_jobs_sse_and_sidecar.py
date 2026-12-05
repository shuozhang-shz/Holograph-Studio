"""Tests for JobManager SSE streaming, job cancellation, offline asset tar import, and live sidecar CLI handshake."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from holograph_studio_server.config import StudioConfig
from holograph_studio_server.jobs import JobManager
from conftest import TEST_TOKEN


def test_job_sse_stream_and_cancellation(client: TestClient, auth_headers: dict[str, str]):
    jobs: JobManager = client.app.state.jobs

    # 1. Completed job replays progress + completed SSE frames cleanly
    j_ok = jobs.create("render", total_steps=2)

    def _fast_work(rec):
        jobs.append_log(rec, "step 1 started")
        jobs.update_progress(rec, stage="typesetting", stage_label="排版中", progress=0.5, step=1)
        jobs.mark_succeeded(rec, {"pageCount": 1, "_internal": {"outDir": r"C:\secret\local\dir"}})

    jobs.start_thread(j_ok, _fast_work)
    assert j_ok.done_event.wait(timeout=5)

    with client.stream("GET", f"/api/v1/jobs/{j_ok.job_id}/events", headers=auth_headers) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
    assert "event: progress" in body
    assert "event: completed" in body
    assert '"pageCount": 1' in body
    assert "_internal" not in body
    assert "secret" not in body

    # 2. Running subprocess job can be cancelled cleanly via POST /api/v1/jobs/{id}/cancel
    j_cancel = jobs.create("render", total_steps=1)

    def _long_subproc(rec):
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            stdin=subprocess.DEVNULL,
            **({"start_new_session": True} if os.name != "nt" else {}),
        )
        jobs.register_process(rec, proc)
        proc.wait()
        jobs.register_process(rec, None)

    jobs.start_thread(j_cancel, _long_subproc)
    # Wait briefly until subprocess is registered
    deadline = time.monotonic() + 5.0
    while j_cancel.active_proc is None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert j_cancel.active_proc is not None

    cancel_res = client.post(f"/api/v1/jobs/{j_cancel.job_id}/cancel", headers=auth_headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"
    assert j_cancel.done_event.wait(timeout=5)


def test_offline_preset_tar_import_and_traversal_rejection(
    client: TestClient, auth_headers: dict[str, str], studio_config: StudioConfig, tmp_path: Path
):
    # Valid offline data tarball (skipSha256=True for synthetic test archive)
    good_tar = tmp_path / "mini-data.tar.gz"
    with tarfile.open(good_tar, "w:gz") as tf:
        for rel in (
            "data/p1/cjk_307_t045.pkl",
            "data/p1/mw_symbols.pkl",
            "data/p1/mw_symbols_sel.pkl",
            "data/p7/mw_symbols_clean.pkl",
            "data/p3/preset_neat/kit.pkl",
            "data/p3/preset_neat/gen.pkl",
        ):
            payload = b"test"
            ti = tarfile.TarInfo(name=rel)
            ti.size = len(payload)
            tf.addfile(ti, io.BytesIO(payload))

    r = client.post(
        "/api/v1/assets/preset-pack",
        headers=auth_headers,
        json={"action": "import_file", "filePath": str(good_tar), "skipSha256": True},
    )
    assert r.status_code == 202
    jid = r.json()["jobId"]
    job = client.app.state.jobs.get(jid)
    assert job is not None and job.done_event.wait(timeout=10)
    assert job.status == "succeeded"
    assert job.result["presetsReadyCount"] == 1
    assert job.result["renderDataReady"] is True

    # Malicious tar attempting extraction outside data/
    evil_tar = tmp_path / "evil.tar.gz"
    with tarfile.open(evil_tar, "w:gz") as tf:
        payload = b"pwned"
        ti = tarfile.TarInfo(name="outside/evil.txt")
        ti.size = len(payload)
        tf.addfile(ti, io.BytesIO(payload))

    r2 = client.post(
        "/api/v1/assets/preset-pack",
        headers=auth_headers,
        json={"action": "import_file", "filePath": str(evil_tar), "skipSha256": True},
    )
    assert r2.status_code == 202
    job2 = client.app.state.jobs.get(r2.json()["jobId"])
    assert job2 is not None and job2.done_event.wait(timeout=10)
    assert job2.status == "failed"
    assert job2.error["code"] == "INVALID_ARCHIVE"


def test_live_sidecar_handshake_auth_and_stdin_eof_watchdog(tmp_path: Path):
    """Spawn `python -m holograph_studio_server --port 0`, verify exact ready line, HTTP auth, and stdin-EOF exit."""
    data_root = tmp_path / "live_data_root"
    env = dict(os.environ)
    env["HOLOGRAPH_DATA_ROOT"] = str(data_root)
    env["HOLOGRAPH_TOKEN"] = TEST_TOKEN
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    proc = subprocess.Popen(
        [sys.executable, "-m", "holograph_studio_server", "--port", "0"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    try:
        assert proc.stdout is not None
        ready_line = ""
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            ln = proc.stdout.readline()
            if not ln:
                break
            if ln.startswith("HOLOGRAPH_SIDECAR_READY "):
                ready_line = ln.strip()
                break
        assert ready_line.startswith("HOLOGRAPH_SIDECAR_READY "), f"Missing handshake; stderr={proc.stderr.read() if proc.stderr else ''}"

        info = json.loads(ready_line[len("HOLOGRAPH_SIDECAR_READY ") :])
        assert info["apiVersion"] == "v1"
        assert info["token"] == TEST_TOKEN
        # On Windows, venv\Scripts\python.exe is a launcher stub spawning the real python child PID
        assert isinstance(info["pid"], int) and info["pid"] > 0
        assert isinstance(info["port"], int) and info["port"] > 0

        base = f"http://127.0.0.1:{info['port']}/api/v1"
        with httpx.Client(timeout=5.0) as hc:
            assert hc.get(f"{base}/health").status_code == 401
            ok = hc.get(f"{base}/health", headers={"Authorization": f"Bearer {TEST_TOKEN}"})
            assert ok.status_code == 200
            assert ok.json()["status"] == "ok"

        # Closing stdin pipe must trigger stdin-EOF watchdog and terminate cleanly
        assert proc.stdin is not None
        proc.stdin.close()
        rc = proc.wait(timeout=8)
        assert rc == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def test_live_piped_stdin_sidecar_child_worker_and_clean_shutdown(tmp_path: Path):
    """Regression test for Windows pipe-handle deadlock & _enter_buffered_busy crash on shutdown.

    Spawns sidecar with stdin=PIPE kept OPEN (matching Tauri sidecar.rs), invokes endpoints that
    spawn child subprocesses (health + real render worker), and verifies POST /api/v1/shutdown
    exits with rc=0 and zero fatal Python errors while stdin remains open.
    """
    real_data_root = Path(r"E:\Holograph\HolographData")
    use_real_presets = (real_data_root / "data" / "p3" / "preset_neat" / "gen.pkl").is_file()
    data_root = real_data_root if use_real_presets else (tmp_path / "piped_data_root")

    env = dict(os.environ)
    env["HOLOGRAPH_DATA_ROOT"] = str(data_root)
    env["HOLOGRAPH_TOKEN"] = TEST_TOKEN
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    proc = subprocess.Popen(
        [sys.executable, "-m", "holograph_studio_server", "--port", "0"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    try:
        assert proc.stdout is not None
        ready_line = ""
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            ln = proc.stdout.readline()
            if not ln:
                break
            if ln.startswith("HOLOGRAPH_SIDECAR_READY "):
                ready_line = ln.strip()
                break
        assert ready_line.startswith("HOLOGRAPH_SIDECAR_READY ")
        info = json.loads(ready_line[len("HOLOGRAPH_SIDECAR_READY ") :])
        base = f"http://127.0.0.1:{info['port']}/api/v1"
        headers = {"Authorization": f"Bearer {TEST_TOKEN}"}

        with httpx.Client(timeout=60.0) as hc:
            # 1. /health spawns xelatex, kpsewhich, pandoc, nvidia-smi — must not deadlock
            h = hc.get(f"{base}/health", headers=headers)
            assert h.status_code == 200
            h_json = h.json()
            assert h_json["status"] == "ok"

            # 2. If real presets + TinyTeX are available locally, execute a REAL worker_render job!
            if use_real_presets and h_json["tex"]["available"]:
                r_init = hc.post(
                    f"{base}/render",
                    headers=headers,
                    json={
                        "content": "# 测试\n\n已知 $F = ma$，求加速度 $a = \\frac{F}{m}$。",
                        "format": "markdown",
                        "filename": "piped_regression.md",
                        "options": {"hand": "preset:neat", "paper": "ruled_cream", "looks": ["pdf", "ipad"], "pages": 1},
                    },
                )
                assert r_init.status_code == 202
                jid = r_init.json()["jobId"]
                # Poll until completion (must not deadlock in worker_render!)
                end = time.monotonic() + 45.0
                final_state = None
                while time.monotonic() < end:
                    st = hc.get(f"{base}/jobs/{jid}", headers=headers).json()
                    if st["status"] in ("succeeded", "failed", "cancelled"):
                        final_state = st
                        break
                    time.sleep(0.25)
                assert final_state is not None, "worker_render timed out / deadlocked under piped stdin!"
                assert final_state["status"] == "succeeded", final_state
                assert final_state["result"]["pageCount"] >= 1
                assert "_internal" not in json.dumps(final_state)

            # 3. Call POST /api/v1/shutdown WHILE proc.stdin IS STILL OPEN!
            sd = hc.post(f"{base}/shutdown", headers=headers)
            assert sd.status_code == 200

        rc = proc.wait(timeout=8)
        stderr_out = proc.stderr.read() if proc.stderr else ""
        assert rc == 0, f"Unexpected rc={rc}, stderr={stderr_out}"
        assert "_enter_buffered_busy" not in stderr_out, f"BufferedReader crash on shutdown: {stderr_out}"
        assert "Fatal Python error" not in stderr_out, f"Fatal Python error on shutdown: {stderr_out}"
    finally:
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:
            pass
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def test_terminate_proc_posix_killpg_guard(monkeypatch):
    """POSIX _terminate_proc must never os.killpg our own process group, only isolated child sessions."""
    import signal

    killpg_calls: list[tuple[int, int]] = []

    class FakeProc:
        def __init__(self, pid: int, timeout_wait: bool = False) -> None:
            self.pid = pid
            self.timeout_wait = timeout_wait
            self.terminated = False
            self.killed = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=None):
            if self.timeout_wait:
                raise subprocess.TimeoutExpired("fake", timeout or 3)
            return 0

        def kill(self):
            self.killed = True

    monkeypatch.setattr(os, "name", "posix")
    monkeypatch.setattr(os, "getpgrp", lambda: 1000, raising=False)
    monkeypatch.setattr(os, "killpg", lambda pgid, sig: killpg_calls.append((pgid, sig)), raising=False)

    # Case 1: Child shares our own process group (pgid == 1000) -> MUST NOT call os.killpg
    monkeypatch.setattr(os, "getpgid", lambda pid: 1000, raising=False)
    same_pg = FakeProc(pid=1001, timeout_wait=True)
    JobManager._terminate_proc(same_pg)  # type: ignore[arg-type]
    assert killpg_calls == []
    assert same_pg.terminated is True
    assert same_pg.killed is True

    # Case 2: Child is in its own session/process group (pgid == 2002) -> calls os.killpg(2002, SIGTERM/SIGKILL)
    monkeypatch.setattr(os, "getpgid", lambda pid: 2002, raising=False)
    iso_pg = FakeProc(pid=2002, timeout_wait=True)
    JobManager._terminate_proc(iso_pg)  # type: ignore[arg-type]
    assert killpg_calls == [(2002, signal.SIGTERM), (2002, getattr(signal, "SIGKILL", 9))]
    assert iso_pg.terminated is False
    assert iso_pg.killed is False
