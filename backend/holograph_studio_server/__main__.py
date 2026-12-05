"""Entry point for `python -m holograph_studio_server`.

Emits exact single-line stdout readiness handshake once TCP socket is bound:
  HOLOGRAPH_SIDECAR_READY {"port":<int>,"token":"<str>","pid":<int>,"apiVersion":"v1"}

Supports stdin-EOF parent-death watchdog (auto-armed when stdin is a pipe) and
graceful POST /api/v1/shutdown.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import signal
import socket
import stat
import sys
import threading
import time
from typing import Any

import uvicorn

from . import API_VERSION
from .app import create_app
from .config import StudioConfig


def _stdin_is_pipe() -> bool:
    try:
        if sys.stdin is None or sys.stdin.closed:
            return False
        mode = os.fstat(sys.stdin.fileno()).st_mode
        return stat.S_ISFIFO(mode)
    except Exception:
        return False


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == STILL_ACTIVE
            return False
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _start_stdin_watchdog(trigger_exit, stop_event: threading.Event) -> None:
    """Monitor parent stdin pipe without blocking ReadFile or holding BufferedReader locks.

    - Makes fd 0 non-inheritable so child processes never inherit the parent stdin pipe.
    - On Windows: polls kernel32.PeekNamedPipe (purely non-blocking, zero pending ReadFile IRP,
      never deadlocks child Py_Initialize() and never triggers _enter_buffered_busy on shutdown).
    - On POSIX: polls select.select([fd]) + raw os.read(fd, 64).
    """
    try:
        fd = sys.stdin.fileno()
    except Exception:
        return

    try:
        os.set_inheritable(fd, False)
    except OSError:
        pass

    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        import msvcrt

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        peek_named_pipe = kernel32.PeekNamedPipe
        peek_named_pipe.argtypes = [
            wintypes.HANDLE,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
        ]
        peek_named_pipe.restype = wintypes.BOOL

        try:
            handle = wintypes.HANDLE(msvcrt.get_osfhandle(fd))
        except OSError:
            return

        def _watch_win() -> None:
            avail = wintypes.DWORD(0)
            while not stop_event.wait(0.2):
                ok = peek_named_pipe(handle, None, 0, None, ctypes.byref(avail), None)
                if not ok:
                    # ERROR_BROKEN_PIPE (109), ERROR_NO_DATA (232), ERROR_PIPE_NOT_CONNECTED (233), etc.
                    if not stop_event.is_set():
                        trigger_exit("stdin_eof")
                    return
                if avail.value > 0:
                    try:
                        chunk = os.read(fd, min(int(avail.value), 1024))
                        if not chunk:
                            if not stop_event.is_set():
                                trigger_exit("stdin_eof")
                            return
                    except OSError:
                        if not stop_event.is_set():
                            trigger_exit("stdin_eof")
                        return

        t = threading.Thread(target=_watch_win, name="holograph-stdin-watchdog", daemon=True)
        t.start()
        return

    import select

    def _watch_posix() -> None:
        while not stop_event.is_set():
            try:
                ready, _, _ = select.select([fd], [], [], 0.25)
            except (OSError, ValueError):
                if not stop_event.is_set():
                    trigger_exit("stdin_eof")
                return
            if stop_event.is_set():
                return
            if ready:
                try:
                    chunk = os.read(fd, 64)
                except OSError:
                    chunk = b""
                if not chunk:
                    if not stop_event.is_set():
                        trigger_exit("stdin_eof")
                    return

    t = threading.Thread(target=_watch_posix, name="holograph-stdin-watchdog", daemon=True)
    t.start()


def _start_parent_pid_watchdog(parent_pid: int, trigger_exit, stop_event: threading.Event) -> None:
    def _watch() -> None:
        while not stop_event.wait(1.5):
            if not _pid_alive(parent_pid):
                if not stop_event.is_set():
                    trigger_exit("parent_exit")
                return

    t = threading.Thread(target=_watch, name="holograph-parent-watchdog", daemon=True)
    t.start()


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="holograph_studio_server",
        description="Holograph Studio local HTTP/JSON + SSE sidecar backend.",
    )
    ap.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=0, help="Bind port (0 = OS-assigned ephemeral port)")
    ap.add_argument("--data-root", default=None, help="Writable HOLOGRAPH_DATA_ROOT directory")
    ap.add_argument("--vendor-dir", default=None, help="Read-only vendor/holograph directory")
    ap.add_argument("--config", default=None, help="Path to studio-config.json")
    ap.add_argument("--token", default=None, help="Auth token (prefer env HOLOGRAPH_TOKEN / HOLOGRAPH_SIDECAR_TOKEN)")
    ap.add_argument("--no-auth", action="store_true", help="Disable bearer token auth (local debugging only)")
    ap.add_argument("--parent-pid", type=int, default=None, help="Optional parent PID watchdog")
    ap.add_argument("--stdin-watchdog", action="store_true", help="Force-enable stdin EOF watchdog")
    ap.add_argument("--no-stdin-watchdog", action="store_true", help="Disable stdin EOF watchdog")
    ap.add_argument("--log-level", default="warning", choices=["critical", "error", "warning", "info", "debug"])
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)

    config = StudioConfig.load(
        data_root=args.data_root,
        vendor_dir=args.vendor_dir,
        config_file=args.config,
    )

    if args.no_auth:
        token: str | None = None
    else:
        token = (
            args.token
            or os.environ.get("HOLOGRAPH_TOKEN")
            or os.environ.get("HOLOGRAPH_SIDECAR_TOKEN")
            or secrets.token_hex(32)
        )

    # Pre-bind listening socket so ephemeral port is known & bound BEFORE emitting ready handshake
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((args.host, args.port))
    sock.listen(128)
    actual_port = int(sock.getsockname()[1])

    server_ref: dict[str, Any] = {"server": None}
    stop_watchdogs = threading.Event()

    def _trigger_exit(_reason: str = "shutdown") -> None:
        stop_watchdogs.set()
        srv = server_ref.get("server")
        if srv is not None:
            srv.should_exit = True
        # Safety fallback if uvicorn event loop doesn't unwind within 3s
        def _force():
            time.sleep(3.5)
            os._exit(0)

        threading.Thread(target=_force, daemon=True).start()

    def _emit_ready() -> None:
        payload = {
            "port": actual_port,
            "token": token or "",
            "pid": os.getpid(),
            "apiVersion": API_VERSION,
        }
        sys.stdout.write("HOLOGRAPH_SIDECAR_READY " + json.dumps(payload, separators=(",", ":")) + "\n")
        sys.stdout.flush()

    app = create_app(
        config,
        token=token,
        on_startup=_emit_ready,
        on_shutdown_request=lambda: _trigger_exit("api_shutdown"),
    )

    use_stdin_watchdog = (
        not args.no_stdin_watchdog
        and os.environ.get("HOLOGRAPH_NO_STDIN_WATCHDOG") != "1"
        and (args.stdin_watchdog or _stdin_is_pipe())
    )
    if use_stdin_watchdog:
        _start_stdin_watchdog(_trigger_exit, stop_watchdogs)
    if args.parent_pid:
        _start_parent_pid_watchdog(args.parent_pid, _trigger_exit, stop_watchdogs)

    uv_config = uvicorn.Config(
        app,
        host=args.host,
        port=actual_port,
        log_level=args.log_level,
        access_log=False,
        lifespan="on",
    )
    server = uvicorn.Server(uv_config)
    server_ref["server"] = server

    try:
        asyncio.run(server.serve(sockets=[sock]))
    finally:
        stop_watchdogs.set()
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
