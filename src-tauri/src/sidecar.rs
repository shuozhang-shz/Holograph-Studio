use crate::bootstrap::{normalize_host_path_str, BootstrapConfig, RuntimePaths};
use crate::process_guard::ProcessGuard;
use serde::{Deserialize, Serialize};
use std::collections::VecDeque;
use std::fs::OpenOptions;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter};

const READY_PREFIX: &str = "HOLOGRAPH_SIDECAR_READY";
const MAX_LOG_LINES: usize = 200;
const MAX_STDERR_LINES: usize = 80;
/// Cold start under Windows Defender scanning bundled Python + C extensions can take 15-35s.
const READY_TIMEOUT_SECS: u64 = 45;
const HEALTH_POLL_SECS: u64 = 15;
/// Cold `/api/v1/health` (importing holograph + probing XeLaTeX/Pandoc/GPU) can take 6-8s.
const HEALTH_REQUEST_TIMEOUT_SECS: u64 = 12;
const MAX_RESTARTS_IN_WINDOW: usize = 3;
const RESTART_WINDOW_SECS: u64 = 60;

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct SidecarInfo {
    pub status: String,
    pub running: bool,
    pub base_url: Option<String>,
    pub token: Option<String>,
    pub port: Option<u16>,
    pub pid: Option<u32>,
    pub api_version: String,
    pub restart_count: u32,
    pub last_error: Option<String>,
    pub last_stderr: Vec<String>,
    pub recent_logs: Vec<String>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReadyHandshake {
    pub port: u16,
    #[serde(default)]
    pub token: Option<String>,
    #[serde(default)]
    pub pid: Option<u32>,
    #[serde(default = "default_api_version")]
    pub api_version: String,
}

fn default_api_version() -> String {
    "v1".to_string()
}

struct SidecarInner {
    status: String,
    port: Option<u16>,
    token: Option<String>,
    pid: Option<u32>,
    api_version: String,
    restart_count: u32,
    restart_timestamps: VecDeque<Instant>,
    last_error: Option<String>,
    stderr_logs: VecDeque<String>,
    logs: VecDeque<String>,
    log_file: Option<PathBuf>,
    child: Option<Child>,
    /// Held open while parent is alive; closing triggers macOS/Unix stdin-EOF watchdog in Python.
    stdin_sentinel: Option<ChildStdin>,
    guard: Option<ProcessGuard>,
    last_cfg: Option<BootstrapConfig>,
    last_runtime: Option<RuntimePaths>,
}

impl SidecarInner {
    fn new() -> Self {
        Self {
            status: "stopped".to_string(),
            port: None,
            token: None,
            pid: None,
            api_version: "v1".to_string(),
            restart_count: 0,
            restart_timestamps: VecDeque::new(),
            last_error: None,
            stderr_logs: VecDeque::with_capacity(MAX_STDERR_LINES),
            logs: VecDeque::with_capacity(MAX_LOG_LINES),
            log_file: None,
            child: None,
            stdin_sentinel: None,
            guard: None,
            last_cfg: None,
            last_runtime: None,
        }
    }

    fn append_disk_log(&self, line: &str) {
        if let Some(ref path) = self.log_file {
            if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(path) {
                let _ = writeln!(f, "{line}");
            }
        }
    }

    fn push_log(&mut self, line: String) {
        self.append_disk_log(&line);
        if self.logs.len() >= MAX_LOG_LINES {
            self.logs.pop_front();
        }
        self.logs.push_back(line);
    }

    fn push_stderr(&mut self, line: String) {
        let cleaned = line.trim_end_matches('\r').to_string();
        if self.stderr_logs.len() >= MAX_STDERR_LINES {
            self.stderr_logs.pop_front();
        }
        self.stderr_logs.push_back(cleaned.clone());
        self.push_log(format!("[stderr] {cleaned}"));
    }

    fn snapshot(&self) -> SidecarInfo {
        let running = self.status == "running" && self.port.is_some();
        SidecarInfo {
            status: self.status.clone(),
            running,
            base_url: self.port.map(|p| format!("http://127.0.0.1:{p}")),
            token: self.token.clone(),
            port: self.port,
            pid: self.pid,
            api_version: self.api_version.clone(),
            restart_count: self.restart_count,
            last_error: self.last_error.clone(),
            last_stderr: self.stderr_logs.iter().cloned().collect(),
            recent_logs: self.logs.iter().cloned().collect(),
        }
    }
}

#[derive(Clone)]
pub struct SidecarManager {
    inner: Arc<Mutex<SidecarInner>>,
    shutting_down: Arc<AtomicBool>,
    generation: Arc<AtomicU64>,
}

impl SidecarManager {
    pub fn new() -> Self {
        Self {
            inner: Arc::new(Mutex::new(SidecarInner::new())),
            shutting_down: Arc::new(AtomicBool::new(false)),
            generation: Arc::new(AtomicU64::new(0)),
        }
    }

    pub fn info(&self) -> SidecarInfo {
        self.inner
            .lock()
            .map(|g| g.snapshot())
            .unwrap_or_else(|_| SidecarInfo {
                status: "error".to_string(),
                running: false,
                base_url: None,
                token: None,
                port: None,
                pid: None,
                api_version: "v1".to_string(),
                restart_count: 0,
                last_error: Some("Sidecar state lock poisoned".to_string()),
                last_stderr: Vec::new(),
                recent_logs: Vec::new(),
            })
    }

    fn emit_status(app: &AppHandle, info: &SidecarInfo) {
        let _ = app.emit("sidecar:status", info);
    }

    pub fn start(
        &self,
        app: &AppHandle,
        cfg: &BootstrapConfig,
        runtime: &RuntimePaths,
    ) -> Result<SidecarInfo, String> {
        self.shutting_down.store(false, Ordering::SeqCst);
        let gen = self.generation.fetch_add(1, Ordering::SeqCst) + 1;

        let log_file = Path::new(&normalize_host_path_str(&cfg.data_root))
            .join("logs")
            .join("sidecar-shell.log");

        let python_exe = match &runtime.python_exe {
            Some(p) => normalize_host_path_str(p),
            None => {
                let err = format!(
                    "Python runtime not found (resourceDir={}, dataRoot={}).",
                    runtime.resource_dir.as_deref().unwrap_or("<none>"),
                    normalize_host_path_str(&cfg.data_root)
                );
                let snap = {
                    let mut st = self.inner.lock().map_err(|_| "lock poisoned".to_string())?;
                    st.log_file = Some(log_file);
                    st.status = "error".to_string();
                    st.last_error = Some(err.clone());
                    st.push_log(format!("[shell][error] {err}"));
                    st.snapshot()
                };
                Self::emit_status(app, &snap);
                return Err(err);
            }
        };

        cfg.ensure_directories()?;
        let token = generate_bearer_token()?;

        {
            let mut st = self.inner.lock().map_err(|_| "lock poisoned".to_string())?;
            st.log_file = Some(log_file);
            st.status = "starting".to_string();
            st.last_error = None;
            st.port = None;
            st.pid = None;
            st.token = Some(token.clone());
            st.stderr_logs.clear();
            st.last_cfg = Some(cfg.clone());
            st.last_runtime = Some(runtime.clone());
            st.push_log(format!(
                "[shell] launching sidecar via {python_exe} (dataRoot={}, texBin={})",
                normalize_host_path_str(&cfg.data_root),
                runtime
                    .texbin_dir
                    .as_deref()
                    .map(normalize_host_path_str)
                    .unwrap_or_else(|| "<missing>".to_string()),
            ));
            Self::emit_status(app, &st.snapshot());
        }

        let guard = ProcessGuard::new()?;
        let mut cmd = build_sidecar_command(&python_exe, &token, cfg, runtime);
        ProcessGuard::configure_command(&mut cmd);

        let mut child = cmd.spawn().map_err(|e| {
            let msg = format!("Failed to spawn Python sidecar ({python_exe}): {e}");
            if let Ok(mut st) = self.inner.lock() {
                st.status = "error".to_string();
                st.last_error = Some(msg.clone());
                st.push_log(format!("[shell][error] {msg}"));
                Self::emit_status(app, &st.snapshot());
            }
            msg
        })?;

        if let Err(e) = guard.assign(&child) {
            if let Ok(mut st) = self.inner.lock() {
                st.push_log(format!("[shell][warn] process guard assign warning: {e}"));
            }
        }

        let child_pid = child.id();
        let stdin_sentinel = child.stdin.take();
        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| "Failed to capture sidecar stdout".to_string())?;
        let stderr = child
            .stderr
            .take()
            .ok_or_else(|| "Failed to capture sidecar stderr".to_string())?;

        // Store running handles before waiting on handshake so shutdown can always terminate them.
        {
            let mut st = self.inner.lock().map_err(|_| "lock poisoned".to_string())?;
            st.pid = Some(child_pid);
            st.child = Some(child);
            st.stdin_sentinel = stdin_sentinel;
            st.guard = Some(guard);
        }

        // Drain stdout and capture the single-line HOLOGRAPH_SIDECAR_READY handshake.
        let (ready_tx, ready_rx) = mpsc::channel::<ReadyHandshake>();
        let inner_out = Arc::clone(&self.inner);
        std::thread::spawn(move || {
            let reader = BufReader::new(stdout);
            let mut tx_opt = Some(ready_tx);
            for line in reader.lines().map_while(Result::ok) {
                let is_ready = if let Some(hs) = parse_ready_line(&line) {
                    if let Some(tx) = tx_opt.take() {
                        let _ = tx.send(hs);
                    }
                    true
                } else {
                    false
                };
                if let Ok(mut st) = inner_out.lock() {
                    if is_ready {
                        st.push_log("[stdout] HOLOGRAPH_SIDECAR_READY (token redacted)".to_string());
                    } else {
                        st.push_log(format!("[stdout] {line}"));
                    }
                }
            }
        });

        // Drain stderr continuously into ring buffer so the child never blocks on a full pipe.
        let inner_err = Arc::clone(&self.inner);
        std::thread::spawn(move || {
            let reader = BufReader::new(stderr);
            for line in reader.lines().map_while(Result::ok) {
                if let Ok(mut st) = inner_err.lock() {
                    st.push_stderr(line);
                }
            }
        });

        // Wait for ready handshake (or early process exit).
        let deadline = Instant::now() + Duration::from_secs(READY_TIMEOUT_SECS);
        let handshake = loop {
            match ready_rx.recv_timeout(Duration::from_millis(150)) {
                Ok(hs) => break Ok(hs),
                Err(mpsc::RecvTimeoutError::Disconnected) => {
                    // Give stderr reader thread a brief beat to flush final traceback lines
                    std::thread::sleep(Duration::from_millis(120));
                    break Err("Sidecar exited before emitting HOLOGRAPH_SIDECAR_READY.".to_string());
                }
                Err(mpsc::RecvTimeoutError::Timeout) => {
                    if self.generation.load(Ordering::SeqCst) != gen {
                        return Err("Sidecar startup superseded by restart/shutdown.".to_string());
                    }
                    if Instant::now() >= deadline {
                        break Err(format!(
                            "Timed out after {READY_TIMEOUT_SECS}s waiting for HOLOGRAPH_SIDECAR_READY."
                        ));
                    }
                    if let Ok(mut st) = self.inner.lock() {
                        if let Some(c) = st.child.as_mut() {
                            if let Ok(Some(exit)) = c.try_wait() {
                                drop(st);
                                std::thread::sleep(Duration::from_millis(120));
                                break Err(format!(
                                    "Sidecar process exited prematurely with status: {exit}"
                                ));
                            }
                        }
                    }
                }
            }
        };

        match handshake {
            Ok(hs) => {
                let snap = {
                    let mut st = self.inner.lock().map_err(|_| "lock poisoned".to_string())?;
                    st.status = "running".to_string();
                    st.port = Some(hs.port);
                    if let Some(t) = hs.token {
                        if !t.is_empty() {
                            st.token = Some(t);
                        }
                    }
                    if let Some(p) = hs.pid {
                        st.pid = Some(p);
                    }
                    st.api_version = hs.api_version;
                    st.last_error = None;
                    st.push_log(format!(
                        "[shell] sidecar ready on 127.0.0.1:{} (pid {})",
                        hs.port, child_pid
                    ));
                    st.snapshot()
                };
                Self::emit_status(app, &snap);
                self.spawn_watchdog(app.clone(), gen);
                Ok(snap)
            }
            Err(err_msg) => {
                self.terminate_current_process();
                let snap = {
                    let mut st = self.inner.lock().map_err(|_| "lock poisoned".to_string())?;
                    let stderr_tail: Vec<String> = st
                        .stderr_logs
                        .iter()
                        .rev()
                        .take(5)
                        .cloned()
                        .collect::<Vec<_>>()
                        .into_iter()
                        .rev()
                        .collect();
                    let full_err = if stderr_tail.is_empty() {
                        err_msg.clone()
                    } else {
                        format!("{err_msg} | stderr: {}", stderr_tail.join(" ; "))
                    };
                    st.status = "error".to_string();
                    st.port = None;
                    st.last_error = Some(full_err.clone());
                    st.push_log(format!("[shell][error] {full_err}"));
                    st.snapshot()
                };
                Self::emit_status(app, &snap);
                Err(snap.last_error.unwrap_or(err_msg))
            }
        }
    }

    fn spawn_watchdog(&self, app: AppHandle, gen: u64) {
        let mgr = self.clone();
        std::thread::spawn(move || {
            let mut consecutive_health_failures: u32 = 0;
            loop {
                std::thread::sleep(Duration::from_secs(HEALTH_POLL_SECS));
                if mgr.shutting_down.load(Ordering::SeqCst)
                    || mgr.generation.load(Ordering::SeqCst) != gen
                {
                    return;
                }

                let (exited, port, token) = {
                    let mut st = match mgr.inner.lock() {
                        Ok(g) => g,
                        Err(_) => return,
                    };
                    let ex = if let Some(c) = st.child.as_mut() {
                        matches!(c.try_wait(), Ok(Some(_)))
                    } else {
                        true
                    };
                    (ex, st.port, st.token.clone())
                };

                let mut needs_restart = exited;
                if !exited {
                    if let Some(p) = port {
                        if loopback_health_ok(p, token.as_deref()) {
                            consecutive_health_failures = 0;
                        } else {
                            consecutive_health_failures += 1;
                            if consecutive_health_failures >= 3 {
                                needs_restart = true;
                            }
                        }
                    }
                }

                if !needs_restart {
                    continue;
                }
                if mgr.shutting_down.load(Ordering::SeqCst)
                    || mgr.generation.load(Ordering::SeqCst) != gen
                {
                    return;
                }

                // Enforce exponential backoff & max 3 restarts in 60s window
                let (attempt_idx, cfg_opt, rt_opt) = {
                    let mut st = match mgr.inner.lock() {
                        Ok(g) => g,
                        Err(_) => return,
                    };
                    let now = Instant::now();
                    while let Some(&oldest) = st.restart_timestamps.front() {
                        if now.duration_since(oldest).as_secs() > RESTART_WINDOW_SECS {
                            st.restart_timestamps.pop_front();
                        } else {
                            break;
                        }
                    }
                    if st.restart_timestamps.len() >= MAX_RESTARTS_IN_WINDOW {
                        st.status = "error".to_string();
                        st.port = None;
                        st.last_error = Some(
                            "Sidecar crashed repeatedly (3 times in 60s); automatic recovery paused."
                                .to_string(),
                        );
                        Self::emit_status(&app, &st.snapshot());
                        return;
                    }
                    st.restart_timestamps.push_back(now);
                    st.restart_count += 1;
                    st.status = "restarting".to_string();
                    st.port = None;
                    let attempt_num = st.restart_timestamps.len();
                    st.push_log(format!(
                        "[shell] sidecar crash detected; scheduling recovery attempt #{attempt_num}"
                    ));
                    Self::emit_status(&app, &st.snapshot());
                    (
                        attempt_num,
                        st.last_cfg.clone(),
                        st.last_runtime.clone(),
                    )
                };

                mgr.terminate_current_process();
                let backoff_secs = match attempt_idx {
                    1 => 1,
                    2 => 2,
                    _ => 5,
                };
                std::thread::sleep(Duration::from_secs(backoff_secs));

                if mgr.shutting_down.load(Ordering::SeqCst)
                    || mgr.generation.load(Ordering::SeqCst) != gen
                {
                    return;
                }
                if let (Some(cfg), Some(rt)) = (cfg_opt, rt_opt) {
                    let _ = mgr.start(&app, &cfg, &rt);
                }
                return;
            }
        });
    }

    pub fn restart(
        &self,
        app: &AppHandle,
        cfg: &BootstrapConfig,
        runtime: &RuntimePaths,
    ) -> Result<SidecarInfo, String> {
        self.shutdown();
        if let Ok(mut st) = self.inner.lock() {
            st.restart_timestamps.clear();
        }
        self.start(app, cfg, runtime)
    }

    pub fn shutdown(&self) {
        self.shutting_down.store(true, Ordering::SeqCst);
        self.generation.fetch_add(1, Ordering::SeqCst);

        // 1. Politely request HTTP shutdown before touching handles
        let (port, token) = {
            match self.inner.lock() {
                Ok(st) => (st.port, st.token.clone()),
                Err(_) => (None, None),
            }
        };
        if let Some(p) = port {
            let _ = loopback_http_request(
                p,
                "POST",
                "/api/v1/shutdown",
                token.as_deref(),
                Duration::from_millis(1200),
            );
        }

        // 2. Drop stdin sentinel + wait up to 3s for clean exit + force-kill job/group
        self.terminate_current_process();

        if let Ok(mut st) = self.inner.lock() {
            st.status = "stopped".to_string();
            st.port = None;
            st.pid = None;
        }
    }

    fn terminate_current_process(&self) {
        let (mut child_opt, guard_opt) = {
            let mut st = match self.inner.lock() {
                Ok(g) => g,
                Err(_) => return,
            };
            // Drop stdin pipe immediately (signals macOS/Unix watchdog thread)
            st.stdin_sentinel.take();
            (st.child.take(), st.guard.take())
        };

        if let Some(child) = child_opt.as_mut() {
            let deadline = Instant::now() + Duration::from_secs(3);
            while Instant::now() < deadline {
                if matches!(child.try_wait(), Ok(Some(_))) {
                    return;
                }
                std::thread::sleep(Duration::from_millis(100));
            }
        }

        if let Some(guard) = guard_opt {
            guard.terminate();
        }
        if let Some(mut child) = child_opt {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

fn build_sidecar_command(
    python_exe: &str,
    token: &str,
    cfg: &BootstrapConfig,
    runtime: &RuntimePaths,
) -> Command {
    let clean_py = normalize_host_path_str(python_exe);
    let clean_data_root = normalize_host_path_str(&cfg.data_root);
    let clean_models_dir = normalize_host_path_str(&cfg.paths.models_dir);
    let clean_cache_dir = normalize_host_path_str(&cfg.paths.cache_dir);
    let clean_output_dir = normalize_host_path_str(&cfg.paths.output_dir);
    let clean_ml_ext_dir = normalize_host_path_str(&cfg.paths.ml_ext_dir);
    let clean_studio_cfg = normalize_host_path_str(&runtime.studio_config_file);

    let mut cmd = Command::new(&clean_py);
    cmd.args([
        "-m",
        "holograph_studio_server",
        "--host",
        "127.0.0.1",
        "--port",
        "0",
        "--parent-pid",
        &std::process::id().to_string(),
    ]);
    cmd.current_dir(&clean_data_root);
    cmd.stdin(Stdio::piped());
    cmd.stdout(Stdio::piped());
    cmd.stderr(Stdio::piped());

    // Strip potentially conflicting host Python & TeX variables
    for strip in [
        "PYTHONPATH",
        "PYTHONHOME",
        "PYTHONSTARTUP",
        "VIRTUAL_ENV",
        "CONDA_PREFIX",
        "CONDA_DEFAULT_ENV",
        "TEXMF",
        "TEXMFMAIN",
        "TEXMFDIST",
        "TEXMFROOT",
        "TEXMFLOCAL",
        "TEXMFHOME",
        "TEXMFVAR",
        "TEXMFCONFIG",
        "TEXMFSYSVAR",
        "TEXMFSYSCONFIG",
        "TEXMFCNF",
        "TEXINPUTS",
        "BIBINPUTS",
        "BSTINPUTS",
        "OSFONTDIR",
        "FONTCONFIG_FILE",
        "FONTCONFIG_PATH",
    ] {
        cmd.env_remove(strip);
    }

    // Isolated Python runtime flags (never write __pycache__ into read-only Program Files!)
    cmd.env("PYTHONNOUSERSITE", "1");
    cmd.env("PYTHONUTF8", "1");
    cmd.env("PYTHONIOENCODING", "utf-8");
    cmd.env("PYTHONDONTWRITEBYTECODE", "1");
    cmd.env("PYTHONUNBUFFERED", "1");

    // Holograph Studio sidecar contract env vars (all UNC-stripped)
    cmd.env("HOLOGRAPH_TOKEN", token);
    cmd.env("HOLOGRAPH_SIDECAR_TOKEN", token);
    cmd.env("HOLOGRAPH_DATA_ROOT", &clean_data_root);
    cmd.env("HOLOGRAPH_MODELS_DIR", &clean_models_dir);
    cmd.env("HOLOGRAPH_CACHE_DIR", &clean_cache_dir);
    cmd.env("HOLOGRAPH_OUTPUT_DIR", &clean_output_dir);
    cmd.env("HOLOGRAPH_ML_EXT_DIR", &clean_ml_ext_dir);
    cmd.env("HOLOGRAPH_STUDIO_CONFIG", &clean_studio_cfg);
    cmd.env("HOLOGRAPH_BUNDLED_PYTHON", &clean_py);
    if let Some(res) = &runtime.resource_dir {
        cmd.env("HOLOGRAPH_RESOURCE_DIR", normalize_host_path_str(res));
    }

    let cache_dir = Path::new(&clean_cache_dir);
    cmd.env("MPLCONFIGDIR", cache_dir.join("matplotlib"));

    let mut py_paths: Vec<String> = Vec::new();
    if let Some(backend) = &runtime.backend_dir {
        let clean = normalize_host_path_str(backend);
        cmd.env("HOLOGRAPH_BACKEND_DIR", &clean);
        py_paths.push(clean);
    }
    if let Some(vendor) = &runtime.vendor_dir {
        let clean = normalize_host_path_str(vendor);
        cmd.env("HOLOGRAPH_VENDOR_DIR", &clean);
        cmd.env("HOLOGRAPH_APP_DIR", &clean);
        py_paths.push(clean);
    }
    let ml_site = Path::new(&clean_ml_ext_dir).join("site-packages");
    if ml_site.is_dir() {
        py_paths.push(ml_site.to_string_lossy().to_string());
    }
    if !py_paths.is_empty() {
        #[cfg(windows)]
        let sep = ";";
        #[cfg(not(windows))]
        let sep = ":";
        cmd.env("PYTHONPATH", py_paths.join(sep));
    }

    if let Some(preload) = &runtime.preload_preset_tar {
        cmd.env("HOLOGRAPH_PRELOAD_PRESET_TAR", normalize_host_path_str(preload));
    }

    // Strict TinyTeX / XeLaTeX isolation (strictly UNC-free so kpathsea always resolves texmf.cnf)
    if let Some(texbin_raw) = &runtime.texbin_dir {
        let texbin = normalize_host_path_str(texbin_raw);
        cmd.env("FN_TEXBIN", &texbin);
        if let Some(tt_root_raw) = &runtime.tinytex_root {
            let tt_root = normalize_host_path_str(tt_root_raw);
            let root_p = Path::new(&tt_root);
            #[cfg(windows)]
            let cnf_sep = ";";
            #[cfg(not(windows))]
            let cnf_sep = ":";
            let texmfcnf = format!(
                "{}{}{}",
                root_p.join("texmf-config").display(),
                cnf_sep,
                root_p.join("texmf-dist").join("web2c").display()
            );
            cmd.env("TEXMFROOT", root_p);
            cmd.env("TEXMFDIST", root_p.join("texmf-dist"));
            cmd.env("TEXMFSYSVAR", root_p.join("texmf-var"));
            cmd.env("TEXMFSYSCONFIG", root_p.join("texmf-config"));
            cmd.env("TEXMFCNF", texmfcnf);
            cmd.env("TEXMFVAR", cache_dir.join("texmf-var"));
            cmd.env("TEXMFCONFIG", cache_dir.join("texmf-config"));
            cmd.env("TEXMFHOME", cache_dir.join("texmf-home"));
            cmd.env("XDG_CACHE_HOME", cache_dir.join("xdg"));
        }

        // Prepend FN_TEXBIN to PATH so xelatex always resolves bundled xdvipdfmx/helpers
        let existing_path = std::env::var("PATH").unwrap_or_default();
        #[cfg(windows)]
        let new_path = format!("{texbin};{existing_path}");
        #[cfg(not(windows))]
        let new_path = format!("{texbin}:{existing_path}");
        cmd.env("PATH", new_path);
    }

    cmd
}

pub fn generate_bearer_token() -> Result<String, String> {
    let mut bytes = [0u8; 32];
    getrandom::getrandom(&mut bytes).map_err(|e| format!("CSPRNG failure: {e}"))?;
    let mut out = String::with_capacity(64);
    for b in bytes {
        out.push_str(&format!("{b:02x}"));
    }
    Ok(out)
}

/// Parses `HOLOGRAPH_SIDECAR_READY {"port":...,"token":"...","pid":...,"apiVersion":"v1"}`
/// (primary contract) or fallback `{"event":"ready","port":...}`.
pub fn parse_ready_line(line: &str) -> Option<ReadyHandshake> {
    let trimmed = line.trim();
    if let Some(rest) = trimmed.strip_prefix(READY_PREFIX) {
        let json_str = rest.trim();
        return serde_json::from_str::<ReadyHandshake>(json_str).ok();
    }
    if trimmed.starts_with('{') && trimmed.contains("\"ready\"") && trimmed.contains("\"port\"") {
        return serde_json::from_str::<ReadyHandshake>(trimmed).ok();
    }
    None
}

fn loopback_health_ok(port: u16, token: Option<&str>) -> bool {
    match loopback_http_request(
        port,
        "GET",
        "/api/v1/health",
        token,
        Duration::from_secs(HEALTH_REQUEST_TIMEOUT_SECS),
    ) {
        Ok(status) => (200..300).contains(&status),
        Err(_) => false,
    }
}

fn loopback_http_request(
    port: u16,
    method: &str,
    path: &str,
    token: Option<&str>,
    timeout: Duration,
) -> Result<u16, String> {
    let addr: SocketAddr = format!("127.0.0.1:{port}")
        .parse()
        .map_err(|e| format!("Invalid addr: {e}"))?;
    let mut stream = TcpStream::connect_timeout(&addr, timeout)
        .map_err(|e| format!("Loopback connect failed: {e}"))?;
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));

    let mut req = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Length: 0\r\n"
    );
    if let Some(tok) = token {
        req.push_str(&format!("Authorization: Bearer {tok}\r\n"));
        req.push_str(&format!("X-Holograph-Token: {tok}\r\n"));
    }
    req.push_str("\r\n");

    stream
        .write_all(req.as_bytes())
        .map_err(|e| format!("Loopback write failed: {e}"))?;

    let mut buf = [0u8; 256];
    let n = stream
        .read(&mut buf)
        .map_err(|e| format!("Loopback read failed: {e}"))?;
    let head = String::from_utf8_lossy(&buf[..n]);
    let status_code = head
        .lines()
        .next()
        .and_then(|ln| ln.split_whitespace().nth(1))
        .and_then(|code| code.parse::<u16>().ok())
        .ok_or_else(|| "Malformed HTTP response".to_string())?;
    Ok(status_code)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_primary_ready_handshake() {
        let line = r#"HOLOGRAPH_SIDECAR_READY {"port":54321,"token":"abcdef","pid":999,"apiVersion":"v1"}"#;
        let hs = parse_ready_line(line).expect("should parse primary handshake");
        assert_eq!(hs.port, 54321);
        assert_eq!(hs.token.as_deref(), Some("abcdef"));
        assert_eq!(hs.pid, Some(999));
        assert_eq!(hs.api_version, "v1");
    }

    #[test]
    fn test_parse_fallback_ready_json() {
        let line = r#"{"event":"ready","port":51234,"pid":42}"#;
        let hs = parse_ready_line(line).expect("should parse fallback json");
        assert_eq!(hs.port, 51234);
        assert_eq!(hs.api_version, "v1");
    }

    #[test]
    fn test_generate_token_is_64_hex() {
        let a = generate_bearer_token().unwrap();
        let b = generate_bearer_token().unwrap();
        assert_eq!(a.len(), 64);
        assert_ne!(a, b);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
    }

    #[test]
    fn test_build_sidecar_command_strips_unc_prefixes_in_env() {
        let cfg = BootstrapConfig::from_data_root(Path::new(r"\\?\E:\User Data\HolographData"));
        let rt = RuntimePaths {
            is_dev: false,
            resource_dir: Some(r"\\?\C:\Program Files\Holograph Studio".to_string()),
            python_exe: Some(r"\\?\C:\Program Files\Holograph Studio\runtime\python\python.exe".to_string()),
            tinytex_root: Some(r"\\?\C:\Program Files\Holograph Studio\runtime\tinytex".to_string()),
            texbin_dir: Some(r"\\?\C:\Program Files\Holograph Studio\runtime\tinytex\bin\windows".to_string()),
            vendor_dir: Some(r"\\?\C:\Program Files\Holograph Studio\app\holograph".to_string()),
            backend_dir: Some(r"\\?\C:\Program Files\Holograph Studio\app\backend".to_string()),
            preload_preset_tar: None,
            studio_config_file: r"\\?\E:\User Data\HolographData\studio-config.json".to_string(),
        };
        let cmd = build_sidecar_command(rt.python_exe.as_deref().unwrap(), "tok", &cfg, &rt);
        assert!(!cmd.get_program().to_string_lossy().starts_with(r"\\?\"));
        for (k, v) in cmd.get_envs() {
            if let Some(val) = v {
                let s = val.to_string_lossy();
                assert!(
                    !s.contains(r"\\?\"),
                    "Env var {:?} leaked UNC prefix: {}",
                    k,
                    s
                );
            }
        }
    }
}
