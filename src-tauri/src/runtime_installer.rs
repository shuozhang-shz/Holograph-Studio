//! One-click in-app runtime installer & repair engine for portable Python 3.12 and minimal TinyTeX.
//!
//! Installs into `<data_root>/runtime/{python,tinytex}` (writable user data directory, never
//! mutating read-only Program Files / `/Applications`), emits real-time `runtime:install-progress`
//! events to the Tauri frontend, verifies the installed binaries/packages, and triggers an
//! automatic sidecar restart so the Studio immediately recovers without user intervention.

use crate::bootstrap::{
    find_texbin_in_tinytex, has_valid_texbin, normalize_host_path, normalize_host_path_str,
    resolve_runtime_paths, BootstrapConfig, USER_INSTALLED_MARKER,
};
use crate::sidecar::{SidecarInfo, SidecarManager};
use serde::Serialize;
use std::fs;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use tauri::{AppHandle, Emitter};

pub const RUNTIME_PROGRESS_EVENT: &str = "runtime:install-progress";

const PYTHON_VERSION: &str = "3.12.16";
const PYTHON_RELEASE_TAG: &str = "20261201";
const PYTHON_OFFICIAL_BASE: &str =
    "https://github.com/astral-sh/python-build-standalone/releases/download";

const TINYTEX_VERSION: &str = "v2026.12.04";
const TINYTEX_OFFICIAL_BASE: &str =
    "https://github.com/rstudio/tinytex-releases/releases/download";

const CTAN_OFFICIAL: &str = "https://mirror.ctan.org/systems/texlive/tlnet";
const CTAN_TUNA: &str = "https://mirrors.tuna.tsinghua.edu.cn/CTAN/systems/texlive/tlnet";
const CTAN_USTC: &str = "https://mirrors.ustc.edu.cn/CTAN/systems/texlive/tlnet";
const PYPI_TUNA: &str = "https://pypi.tuna.tsinghua.edu.cn/simple";

const CORE_REQUIREMENTS_TXT: &str = include_str!("../../scripts/requirements-core.txt");
const TINYTEX_PACKAGES_TXT: &str = include_str!("../../scripts/tinytex-packages.txt");

const SITECUSTOMIZE_PY: &str = r#""""Holograph Studio portable Python bootstrap shim.

Ensures read-only bundled app/backend + app/holograph (or workspace backend/ + vendor/holograph/)
are discoverable even when PYTHONPATH is empty, strips Windows verbatim \\?\ prefixes defensively,
and mounts <data_root>/ml-ext/site-packages without mutating the base Python tree.
"""
import os
import sys


def _strip_unc(path):
    if not path:
        return path
    if path.startswith("\\\\?\\UNC\\") or path.startswith("\\\\?\\unc\\"):
        return "\\\\" + path[8:]
    if path.startswith("\\\\?\\"):
        return path[4:]
    if path.startswith("//?/"):
        return path[4:]
    return path


def _add_path(path, front=True):
    clean = _strip_unc(path)
    if clean and os.path.isdir(clean):
        norm = os.path.abspath(clean)
        if norm not in sys.path:
            if front:
                sys.path.insert(0, norm)
            else:
                sys.path.append(norm)


def _bootstrap():
    # 1. Explicit env overrides from Tauri shell
    for var in ("HOLOGRAPH_VENDOR_DIR", "HOLOGRAPH_APP_DIR", "HOLOGRAPH_BACKEND_DIR"):
        _add_path(os.environ.get(var), front=True)

    # 2. Resource dir fallback (when Python lives in <data_root>/runtime/python)
    res_dir = _strip_unc(os.environ.get("HOLOGRAPH_RESOURCE_DIR", ""))
    if res_dir:
        _add_path(os.path.join(res_dir, "app", "holograph"), front=True)
        _add_path(os.path.join(res_dir, "app", "backend"), front=True)

    # 3. Relative discovery from bundled/workspace runtime/python
    py_root = os.path.abspath(_strip_unc(sys.prefix))
    base = os.path.dirname(os.path.dirname(py_root))
    for rel in (
        os.path.join("app", "holograph"),
        os.path.join("app", "backend"),
        os.path.join("vendor", "holograph"),
        "backend",
    ):
        _add_path(os.path.join(base, rel), front=True)

    # 4. Optional on-demand ML/PyTorch/CUDA overlay in user Data Root
    ml_ext = _strip_unc(os.environ.get("HOLOGRAPH_ML_EXT_DIR", ""))
    if not ml_ext and os.environ.get("HOLOGRAPH_DATA_ROOT"):
        ml_ext = os.path.join(_strip_unc(os.environ["HOLOGRAPH_DATA_ROOT"]), "ml-ext")
    if ml_ext:
        ml_site = os.path.join(ml_ext, "site-packages")
        if os.path.isdir(ml_site):
            _add_path(ml_site, front=False)
            if os.name == "nt" and hasattr(os, "add_dll_directory"):
                torch_lib = os.path.join(ml_site, "torch", "lib")
                if os.path.isdir(torch_lib):
                    try:
                        os.add_dll_directory(torch_lib)
                    except OSError:
                        pass


_bootstrap()
"#;

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RuntimeInstallProgress {
    pub component: String,
    pub stage: String,
    pub percent: u8,
    pub message: String,
    pub done: bool,
    pub error: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SidecarDiagnostics {
    pub status: String,
    pub running: bool,
    pub port: Option<u16>,
    pub pid: Option<u32>,
    pub base_url: Option<String>,
    pub token: Option<String>,
    pub error: Option<String>,
    pub last_stderr: Vec<String>,
    pub recent_logs: Vec<String>,
    pub python_path: Option<String>,
    pub tex_bin: Option<String>,
    pub tinytex_root: Option<String>,
    pub resource_dir: Option<String>,
    pub data_root: String,
    pub vendor_dir: Option<String>,
    pub backend_dir: Option<String>,
    pub python_present: bool,
    pub tinytex_present: bool,
    pub restart_count: u32,
    pub is_dev: bool,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct RuntimeInstallResult {
    pub component: String,
    pub ok: bool,
    pub install_dir: String,
    pub executable_path: String,
    pub sidecar: Option<SidecarInfo>,
    pub diagnostics: SidecarDiagnostics,
}

#[derive(Clone)]
pub struct RuntimeInstallerLocks {
    python_busy: Arc<AtomicBool>,
    tinytex_busy: Arc<AtomicBool>,
}

impl RuntimeInstallerLocks {
    pub fn new() -> Self {
        Self {
            python_busy: Arc::new(AtomicBool::new(false)),
            tinytex_busy: Arc::new(AtomicBool::new(false)),
        }
    }

    pub fn acquire_python(&self) -> Result<BusyGuard, String> {
        BusyGuard::try_acquire(&self.python_busy, "Python runtime installation is already in progress.")
    }

    pub fn acquire_tinytex(&self) -> Result<BusyGuard, String> {
        BusyGuard::try_acquire(&self.tinytex_busy, "TinyTeX installation is already in progress.")
    }
}

pub struct BusyGuard {
    flag: Arc<AtomicBool>,
}

impl BusyGuard {
    fn try_acquire(flag: &Arc<AtomicBool>, busy_msg: &str) -> Result<Self, String> {
        if flag
            .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
            .is_err()
        {
            return Err(busy_msg.to_string());
        }
        Ok(Self {
            flag: Arc::clone(flag),
        })
    }
}

impl Drop for BusyGuard {
    fn drop(&mut self) {
        self.flag.store(false, Ordering::SeqCst);
    }
}

pub fn build_diagnostics(
    sidecar: &SidecarManager,
    cfg: &BootstrapConfig,
    resource_dir: Option<&Path>,
) -> SidecarDiagnostics {
    let info = sidecar.info();
    let rt = resolve_runtime_paths(cfg, resource_dir);
    SidecarDiagnostics {
        status: info.status,
        running: info.running,
        port: info.port,
        pid: info.pid,
        base_url: info.base_url,
        token: info.token,
        error: info.last_error,
        last_stderr: info.last_stderr,
        recent_logs: info.recent_logs,
        python_present: rt.python_exe.as_deref().map(|p| Path::new(p).is_file()).unwrap_or(false),
        tinytex_present: rt.texbin_dir.as_deref().map(|p| has_valid_texbin(Path::new(p))).unwrap_or(false),
        python_path: rt.python_exe,
        tex_bin: rt.texbin_dir,
        tinytex_root: rt.tinytex_root,
        resource_dir: rt.resource_dir,
        data_root: normalize_host_path_str(&cfg.data_root),
        vendor_dir: rt.vendor_dir,
        backend_dir: rt.backend_dir,
        restart_count: info.restart_count,
        is_dev: rt.is_dev,
    }
}

fn emit_progress(
    app: &AppHandle,
    component: &str,
    stage: &str,
    percent: u8,
    message: impl Into<String>,
    done: bool,
    error: Option<String>,
) {
    let payload = RuntimeInstallProgress {
        component: component.to_string(),
        stage: stage.to_string(),
        percent: percent.min(100),
        message: message.into(),
        done,
        error,
    };
    let _ = app.emit(RUNTIME_PROGRESS_EVENT, payload);
}

fn unique_stamp() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0)
}

fn configure_hidden(cmd: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(crate::process_guard::CREATE_NO_WINDOW);
    }
    #[cfg(not(windows))]
    {
        let _ = cmd;
    }
}

fn system_curl_bin() -> PathBuf {
    #[cfg(windows)]
    {
        if let Ok(sys_root) = std::env::var("SystemRoot") {
            let p = PathBuf::from(sys_root).join("System32").join("curl.exe");
            if p.is_file() {
                return p;
            }
        }
        PathBuf::from("curl.exe")
    }
    #[cfg(not(windows))]
    {
        let usr = PathBuf::from("/usr/bin/curl");
        if usr.is_file() {
            usr
        } else {
            PathBuf::from("curl")
        }
    }
}

fn system_tar_bin() -> PathBuf {
    #[cfg(windows)]
    {
        if let Ok(sys_root) = std::env::var("SystemRoot") {
            let p = PathBuf::from(sys_root).join("System32").join("tar.exe");
            if p.is_file() {
                return p;
            }
        }
        PathBuf::from("tar.exe")
    }
    #[cfg(not(windows))]
    {
        let usr = PathBuf::from("/usr/bin/tar");
        if usr.is_file() {
            usr
        } else {
            PathBuf::from("tar")
        }
    }
}

pub fn python_asset_name_for(os: &str, arch: &str) -> Result<String, String> {
    let triple = match (os, arch) {
        ("windows", "x86_64") => "x86_64-pc-windows-msvc",
        ("macos", "aarch64") => "aarch64-apple-darwin",
        ("macos", "x86_64") => "x86_64-apple-darwin",
        ("linux", "x86_64") => "x86_64-unknown-linux-gnu",
        ("linux", "aarch64") => "aarch64-unknown-linux-gnu",
        _ => return Err(format!("Unsupported platform for portable Python: {os}/{arch}")),
    };
    Ok(format!(
        "cpython-{PYTHON_VERSION}+{PYTHON_RELEASE_TAG}-{triple}-install_only_stripped.tar.gz"
    ))
}

pub fn tinytex_asset_name_for(os: &str) -> Result<String, String> {
    match os {
        "windows" => Ok(format!("TinyTeX-0-windows-{TINYTEX_VERSION}.exe")),
        "macos" => Ok(format!("TinyTeX-0-darwin-{TINYTEX_VERSION}.tgz")),
        "linux" => Ok(format!("TinyTeX-0-linux-{TINYTEX_VERSION}.tar.gz")),
        _ => Err(format!("Unsupported platform for TinyTeX: {os}")),
    }
}

/// Resolves ordered Python download URLs (with fallback) and optional PyPI index URL.
pub fn resolve_python_sources(
    mirror: Option<&str>,
    pip_index_override: Option<&str>,
    os: &str,
    arch: &str,
) -> Result<(Vec<String>, Option<String>), String> {
    let asset = python_asset_name_for(os, arch)?;
    let official = format!("{PYTHON_OFFICIAL_BASE}/{PYTHON_RELEASE_TAG}/{asset}");
    let cn_proxies = vec![
        format!("https://gh-proxy.com/{official}"),
        format!("https://ghfast.top/{official}"),
        official.clone(),
    ];

    let trimmed = mirror.unwrap_or("").trim();
    let lower = trimmed.to_lowercase();
    let (urls, mut pip_index) = if trimmed.is_empty() || lower == "official" || lower == "github" {
        (vec![official], None)
    } else if matches!(lower.as_str(), "cn" | "china" | "tuna" | "auto") {
        (cn_proxies, Some(PYPI_TUNA.to_string()))
    } else if lower.contains("pypi") || lower.ends_with("/simple") || lower.ends_with("/simple/") {
        (cn_proxies, Some(trimmed.to_string()))
    } else if lower.ends_with(".tar.gz") || lower.ends_with(".tgz") {
        (vec![trimmed.to_string(), official], None)
    } else if lower.contains("gh-proxy") || lower.contains("ghproxy") || lower.contains("ghfast") {
        let base = trimmed.trim_end_matches('/');
        (vec![format!("{base}/{official}"), official], Some(PYPI_TUNA.to_string()))
    } else {
        let base = trimmed.trim_end_matches('/');
        (
            vec![format!("{base}/{PYTHON_RELEASE_TAG}/{asset}"), official],
            None,
        )
    };

    if let Some(ov) = pip_index_override.map(str::trim).filter(|s| !s.is_empty()) {
        pip_index = Some(ov.to_string());
    }
    Ok((urls, pip_index))
}

/// Resolves ordered TinyTeX-0 download URLs and ordered CTAN repository URLs.
pub fn resolve_tinytex_sources(
    mirror: Option<&str>,
    os: &str,
) -> Result<(Vec<String>, Vec<String>), String> {
    let asset = tinytex_asset_name_for(os)?;
    let official_base = format!("{TINYTEX_OFFICIAL_BASE}/{TINYTEX_VERSION}/{asset}");
    let cn_base_urls = vec![
        format!("https://gh-proxy.com/{official_base}"),
        format!("https://ghfast.top/{official_base}"),
        official_base.clone(),
    ];

    let trimmed = mirror.unwrap_or("").trim();
    let lower = trimmed.to_lowercase();
    if trimmed.is_empty() || lower == "official" || lower == "ctan" {
        Ok((vec![official_base], vec![CTAN_OFFICIAL.to_string()]))
    } else if matches!(lower.as_str(), "cn" | "china" | "tuna" | "auto") {
        Ok((
            cn_base_urls,
            vec![
                CTAN_TUNA.to_string(),
                CTAN_USTC.to_string(),
                CTAN_OFFICIAL.to_string(),
            ],
        ))
    } else {
        Ok((
            vec![official_base.clone(), format!("https://gh-proxy.com/{official_base}")],
            vec![trimmed.to_string(), CTAN_OFFICIAL.to_string()],
        ))
    }
}

pub fn parse_manifest_lines(raw: &str) -> Vec<String> {
    raw.lines()
        .map(str::trim)
        .filter(|l| !l.is_empty() && !l.starts_with('#'))
        .map(ToString::to_string)
        .collect()
}

fn probe_content_length(url: &str) -> Option<u64> {
    let mut cmd = Command::new(system_curl_bin());
    configure_hidden(&mut cmd);
    #[cfg(windows)]
    cmd.arg("--ssl-no-revoke");
    cmd.args(["-fsSLI", "--connect-timeout", "10", "--max-time", "15", url]);
    cmd.stdout(Stdio::piped());
    cmd.stderr(Stdio::null());
    let out = cmd.output().ok()?;
    if !out.status.success() {
        return None;
    }
    let text = String::from_utf8_lossy(&out.stdout);
    let mut last_len: Option<u64> = None;
    for line in text.lines() {
        let lower = line.to_ascii_lowercase();
        if let Some(rest) = lower.strip_prefix("content-length:") {
            if let Ok(v) = rest.trim().parse::<u64>() {
                if v > 0 {
                    last_len = Some(v);
                }
            }
        }
    }
    last_len
}

fn download_with_fallback(
    app: &AppHandle,
    component: &str,
    urls: &[String],
    dest: &Path,
    pct_start: u8,
    pct_end: u8,
    label: &str,
) -> Result<(), String> {
    let mut errors: Vec<String> = Vec::new();
    let part = dest.with_extension("part");

    for (idx, url) in urls.iter().enumerate() {
        let _ = fs::remove_file(&part);
        emit_progress(
            app,
            component,
            "downloading",
            pct_start,
            format!("Downloading {label} (source {}/{})...", idx + 1, urls.len()),
            false,
            None,
        );

        let total_bytes = probe_content_length(url);
        let mut cmd = Command::new(system_curl_bin());
        configure_hidden(&mut cmd);
        #[cfg(windows)]
        cmd.arg("--ssl-no-revoke");
        cmd.args([
            "-fSL",
            "--connect-timeout",
            "20",
            "--retry",
            "2",
            "--retry-delay",
            "2",
            "--max-time",
            "900",
            "-o",
        ]);
        cmd.arg(&part);
        cmd.arg(url);
        cmd.stdout(Stdio::null());
        cmd.stderr(Stdio::piped());

        let mut child = match cmd.spawn() {
            Ok(c) => c,
            Err(e) => {
                errors.push(format!("{url}: failed to launch curl: {e}"));
                continue;
            }
        };

        let stderr_pipe = child.stderr.take();
        let stderr_handle = std::thread::spawn(move || {
            let mut buf = String::new();
            if let Some(mut s) = stderr_pipe {
                use std::io::Read;
                let _ = s.read_to_string(&mut buf);
            }
            buf
        });

        let started = Instant::now();
        let mut last_emit = Instant::now() - Duration::from_secs(2);
        let status = loop {
            match child.try_wait() {
                Ok(Some(st)) => break Ok(st),
                Ok(None) => {
                    if last_emit.elapsed() >= Duration::from_millis(600) {
                        let got = fs::metadata(&part).map(|m| m.len()).unwrap_or(0);
                        let mb = got as f64 / (1024.0 * 1024.0);
                        let elapsed = started.elapsed().as_secs_f64().max(0.1);
                        let speed = mb / elapsed;
                        let pct = match total_bytes {
                            Some(tot) if tot > 0 => {
                                let frac = (got as f64 / tot as f64).clamp(0.0, 1.0);
                                pct_start + ((pct_end.saturating_sub(pct_start)) as f64 * frac) as u8
                            }
                            _ => pct_start.saturating_add(((mb / 4.0) as u8).min(pct_end.saturating_sub(pct_start).saturating_sub(1))),
                        };
                        let msg = match total_bytes {
                            Some(tot) if tot > 0 => format!(
                                "Downloading {label}: {mb:.1} / {:.1} MiB ({speed:.1} MiB/s)",
                                tot as f64 / (1024.0 * 1024.0)
                            ),
                            _ => format!("Downloading {label}: {mb:.1} MiB ({speed:.1} MiB/s)"),
                        };
                        emit_progress(app, component, "downloading", pct, msg, false, None);
                        last_emit = Instant::now();
                    }
                    std::thread::sleep(Duration::from_millis(200));
                }
                Err(e) => break Err(format!("wait error: {e}")),
            }
        };

        let stderr_text = stderr_handle.join().unwrap_or_default();
        match status {
            Ok(st) if st.success() && fs::metadata(&part).map(|m| m.len() > 1024).unwrap_or(false) => {
                if dest.exists() {
                    let _ = fs::remove_file(dest);
                }
                fs::rename(&part, dest)
                    .map_err(|e| format!("Failed to finalize download {}: {e}", dest.display()))?;
                emit_progress(
                    app,
                    component,
                    "downloading",
                    pct_end,
                    format!("Downloaded {label} successfully."),
                    false,
                    None,
                );
                return Ok(());
            }
            Ok(st) => {
                let tail = stderr_text.lines().rev().take(2).collect::<Vec<_>>().join(" ");
                errors.push(format!("{url}: exit {st} ({tail})"));
            }
            Err(e) => errors.push(format!("{url}: {e}")),
        }
        let _ = fs::remove_file(&part);
    }

    Err(format!(
        "Failed to download {label} from all {} source(s): {}",
        urls.len(),
        errors.join(" | ")
    ))
}

fn run_streaming_command(
    app: &AppHandle,
    component: &str,
    stage: &str,
    pct_start: u8,
    pct_end: u8,
    cmd: &mut Command,
) -> Result<(), String> {
    configure_hidden(cmd);
    cmd.stdin(Stdio::null());
    cmd.stdout(Stdio::piped());
    cmd.stderr(Stdio::piped());

    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Failed to launch process ({:?}): {e}", cmd.get_program()))?;

    let stdout = child.stdout.take();
    let stderr = child.stderr.take();

    let app_out = app.clone();
    let comp_out = component.to_string();
    let stg_out = stage.to_string();
    let out_thread = std::thread::spawn(move || {
        let mut lines_seen: u32 = 0;
        let mut tail: Vec<String> = Vec::new();
        if let Some(pipe) = stdout {
            for line in BufReader::new(pipe).lines().map_while(Result::ok) {
                let trimmed = line.trim().to_string();
                if trimmed.is_empty() {
                    continue;
                }
                lines_seen += 1;
                if tail.len() >= 10 {
                    tail.remove(0);
                }
                tail.push(trimmed.clone());
                let span = pct_end.saturating_sub(pct_start) as u32;
                let pct = pct_start + ((lines_seen.min(40) * span) / 40) as u8;
                emit_progress(&app_out, &comp_out, &stg_out, pct, trimmed, false, None);
            }
        }
        tail
    });

    let app_err = app.clone();
    let comp_err = component.to_string();
    let stg_err = stage.to_string();
    let err_thread = std::thread::spawn(move || {
        let mut tail: Vec<String> = Vec::new();
        if let Some(pipe) = stderr {
            for line in BufReader::new(pipe).lines().map_while(Result::ok) {
                let trimmed = line.trim().to_string();
                if trimmed.is_empty() {
                    continue;
                }
                if tail.len() >= 10 {
                    tail.remove(0);
                }
                tail.push(trimmed.clone());
                emit_progress(&app_err, &comp_err, &stg_err, pct_start, trimmed, false, None);
            }
        }
        tail
    });

    let status = child.wait().map_err(|e| format!("Process wait failed: {e}"))?;
    let out_tail = out_thread.join().unwrap_or_default();
    let err_tail = err_thread.join().unwrap_or_default();

    if status.success() {
        Ok(())
    } else {
        let detail = if !err_tail.is_empty() {
            err_tail.join(" | ")
        } else {
            out_tail.join(" | ")
        };
        Err(format!("Command exited with {status}: {detail}"))
    }
}

fn swap_directory_atomically(staged: &Path, target: &Path) -> Result<(), String> {
    let parent = target
        .parent()
        .ok_or_else(|| format!("Invalid target dir: {}", target.display()))?;
    fs::create_dir_all(parent)
        .map_err(|e| format!("Failed to create {}: {e}", parent.display()))?;

    let backup = parent.join(format!(
        ".{}-old-{}",
        target.file_name().and_then(|n| n.to_str()).unwrap_or("runtime"),
        unique_stamp()
    ));

    if target.exists() {
        fs::rename(target, &backup).map_err(|e| {
            format!(
                "Failed to move previous runtime {} aside (ensure no process is locking it): {e}",
                target.display()
            )
        })?;
    }

    if let Err(e) = fs::rename(staged, target) {
        if backup.exists() {
            let _ = fs::rename(&backup, target);
        }
        return Err(format!(
            "Failed to promote staged runtime {} -> {}: {e}",
            staged.display(),
            target.display()
        ));
    }

    if backup.exists() {
        let _ = fs::remove_dir_all(&backup);
    }
    Ok(())
}

/// Installs/repairs a self-contained portable Python 3.12 runtime into `<data_root>/runtime/python`.
pub fn install_python_runtime_blocking(
    app: &AppHandle,
    sidecar: &SidecarManager,
    cfg: &BootstrapConfig,
    resource_dir: Option<&Path>,
    mirror: Option<&str>,
    pip_index_override: Option<&str>,
) -> Result<RuntimeInstallResult, String> {
    let comp = "python";
    let res = install_python_inner(app, sidecar, cfg, resource_dir, mirror, pip_index_override);
    if let Err(ref e) = res {
        emit_progress(app, comp, "error", 0, e.clone(), true, Some(e.clone()));
    }
    res
}

fn install_python_inner(
    app: &AppHandle,
    sidecar: &SidecarManager,
    cfg: &BootstrapConfig,
    resource_dir: Option<&Path>,
    mirror: Option<&str>,
    pip_index_override: Option<&str>,
) -> Result<RuntimeInstallResult, String> {
    let comp = "python";
    cfg.ensure_directories()?;
    let data_root = normalize_host_path(Path::new(&cfg.data_root));
    let runtime_root = data_root.join("runtime");
    let target_dir = runtime_root.join("python");
    let stamp = unique_stamp();
    let temp_dir = data_root.join("tmp").join(format!("install-python-{stamp}"));
    let stage_dir = runtime_root.join(format!(".python-stage-{stamp}"));
    fs::create_dir_all(&temp_dir)
        .map_err(|e| format!("Failed to create temp dir {}: {e}", temp_dir.display()))?;

    let cleanup = |t: &Path, s: &Path| {
        let _ = fs::remove_dir_all(t);
        let _ = fs::remove_dir_all(s);
    };

    let (urls, pip_index) = resolve_python_sources(
        mirror,
        pip_index_override,
        std::env::consts::OS,
        std::env::consts::ARCH,
    )?;

    // 1. Download python-build-standalone archive
    let archive_path = temp_dir.join("python-standalone.tar.gz");
    if let Err(e) = download_with_fallback(
        app,
        comp,
        &urls,
        &archive_path,
        5,
        35,
        &format!("Python {PYTHON_VERSION}"),
    ) {
        cleanup(&temp_dir, &stage_dir);
        return Err(e);
    }

    // 2. Extract archive
    emit_progress(app, comp, "extracting", 36, "Extracting portable Python 3.12 runtime...", false, None);
    let extract_dir = temp_dir.join("extract");
    fs::create_dir_all(&extract_dir)
        .map_err(|e| format!("Failed to create extract dir: {e}"))?;
    let mut tar_cmd = Command::new(system_tar_bin());
    tar_cmd.args(["-xzf"]).arg(&archive_path).args(["-C"]).arg(&extract_dir);
    if let Err(e) = run_streaming_command(app, comp, "extracting", 36, 44, &mut tar_cmd) {
        cleanup(&temp_dir, &stage_dir);
        return Err(format!("Failed to extract Python archive: {e}"));
    }

    let extracted_py = extract_dir.join("python");
    if !extracted_py.is_dir() {
        cleanup(&temp_dir, &stage_dir);
        return Err("Extracted archive did not contain expected 'python/' directory.".to_string());
    }
    if let Err(e) = fs::rename(&extracted_py, &stage_dir) {
        cleanup(&temp_dir, &stage_dir);
        return Err(format!("Failed to move extracted Python into staging: {e}"));
    }

    #[cfg(windows)]
    let staged_exe = stage_dir.join("python.exe");
    #[cfg(not(windows))]
    let staged_exe = stage_dir.join("bin").join("python3");

    if !staged_exe.is_file() {
        cleanup(&temp_dir, &stage_dir);
        return Err(format!("Python binary missing after extraction: {}", staged_exe.display()));
    }

    // 3. Install core dependencies via pip
    let req_file = temp_dir.join("requirements-core.txt");
    fs::write(&req_file, CORE_REQUIREMENTS_TXT)
        .map_err(|e| format!("Failed to write requirements file: {e}"))?;

    emit_progress(
        app,
        comp,
        "installing_packages",
        45,
        "Installing Holograph core Python packages (numpy, scipy, pymupdf, fastapi, uvicorn)...",
        false,
        None,
    );

    let run_pip = |idx_url: Option<&str>| -> Result<(), String> {
        let mut pip_cmd = Command::new(&staged_exe);
        for strip in ["PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX"] {
            pip_cmd.env_remove(strip);
        }
        pip_cmd.env("PYTHONNOUSERSITE", "1");
        pip_cmd.env("PYTHONUTF8", "1");
        pip_cmd.env("PYTHONUNBUFFERED", "1");
        pip_cmd.args([
            "-m",
            "pip",
            "install",
            "--no-cache-dir",
            "--disable-pip-version-check",
            "--progress-bar",
            "off",
            "--timeout",
            "120",
            "-r",
        ]);
        pip_cmd.arg(&req_file);
        if let Some(idx) = idx_url {
            pip_cmd.args(["-i", idx]);
        }
        run_streaming_command(app, comp, "installing_packages", 46, 82, &mut pip_cmd)
    };

    if let Err(first_err) = run_pip(pip_index.as_deref()) {
        if pip_index.is_some() {
            emit_progress(
                app,
                comp,
                "installing_packages",
                50,
                "Mirror pip install failed; retrying with official PyPI...",
                false,
                None,
            );
            if let Err(second_err) = run_pip(None) {
                cleanup(&temp_dir, &stage_dir);
                return Err(format!(
                    "pip install failed on mirror ({first_err}) and official PyPI ({second_err})"
                ));
            }
        } else {
            cleanup(&temp_dir, &stage_dir);
            return Err(format!("pip install failed: {first_err}"));
        }
    }

    // 4. Write sitecustomize.py bridge
    emit_progress(app, comp, "configuring", 84, "Writing portable Python sitecustomize.py bridge...", false, None);
    #[cfg(windows)]
    let site_packages = stage_dir.join("Lib").join("site-packages");
    #[cfg(not(windows))]
    let site_packages = stage_dir.join("lib").join("python3.12").join("site-packages");
    fs::create_dir_all(&site_packages)
        .map_err(|e| format!("Failed to locate site-packages: {e}"))?;
    fs::write(site_packages.join("sitecustomize.py"), SITECUSTOMIZE_PY)
        .map_err(|e| format!("Failed to write sitecustomize.py: {e}"))?;

    // 5. Verify core imports
    emit_progress(app, comp, "verifying", 87, "Verifying Python core modules...", false, None);
    let mut verify_cmd = Command::new(&staged_exe);
    for strip in ["PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX"] {
        verify_cmd.env_remove(strip);
    }
    verify_cmd.env("PYTHONNOUSERSITE", "1");
    verify_cmd.env("PYTHONUTF8", "1");
    verify_cmd.args([
        "-c",
        "import numpy, scipy, PIL, cv2, matplotlib, pymupdf, fontTools, pypandoc, fastapi, uvicorn, pydantic; print('Core Python verified:', numpy.__version__, pymupdf.__version__)",
    ]);
    if let Err(e) = run_streaming_command(app, comp, "verifying", 87, 91, &mut verify_cmd) {
        cleanup(&temp_dir, &stage_dir);
        return Err(format!("Python verification failed: {e}"));
    }

    let marker_json = format!(
        "{{\"pythonVersion\":\"{PYTHON_VERSION}\",\"releaseTag\":\"{PYTHON_RELEASE_TAG}\",\"installedBy\":\"holograph-studio\"}}"
    );
    let _ = fs::write(stage_dir.join(".holograph-python-ready"), &marker_json);
    let _ = fs::write(stage_dir.join(USER_INSTALLED_MARKER), &marker_json);

    // 6. Stop existing sidecar, swap into <data_root>/runtime/python, restart sidecar
    emit_progress(app, comp, "restarting", 93, "Activating installed Python runtime & restarting Sidecar...", false, None);
    sidecar.shutdown();
    if let Err(e) = swap_directory_atomically(&stage_dir, &target_dir) {
        cleanup(&temp_dir, &stage_dir);
        return Err(e);
    }
    let _ = fs::remove_dir_all(&temp_dir);

    let updated_rt = resolve_runtime_paths(cfg, resource_dir);
    let sidecar_info = sidecar.start(app, cfg, &updated_rt)?;
    let diagnostics = build_diagnostics(sidecar, cfg, resource_dir);

    #[cfg(windows)]
    let final_exe = target_dir.join("python.exe");
    #[cfg(not(windows))]
    let final_exe = target_dir.join("bin").join("python3");

    emit_progress(
        app,
        comp,
        "done",
        100,
        format!("Python {PYTHON_VERSION} installed and Sidecar is running."),
        true,
        None,
    );

    Ok(RuntimeInstallResult {
        component: comp.to_string(),
        ok: true,
        install_dir: target_dir.to_string_lossy().to_string(),
        executable_path: final_exe.to_string_lossy().to_string(),
        sidecar: Some(sidecar_info),
        diagnostics,
    })
}

fn find_extracted_tinytex_root(extract_dir: &Path) -> Option<PathBuf> {
    let direct = extract_dir.join("TinyTeX");
    if direct.is_dir() {
        return Some(direct);
    }
    let dot_direct = extract_dir.join(".TinyTeX");
    if dot_direct.is_dir() {
        return Some(dot_direct);
    }
    if let Ok(entries) = fs::read_dir(extract_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            if p.is_dir() && p.join("bin").is_dir() {
                return Some(p);
            }
        }
    }
    None
}

fn find_tlmgr_in_tinytex(root: &Path) -> Option<(PathBuf, PathBuf)> {
    #[cfg(windows)]
    let bin_name = "tlmgr.bat";
    #[cfg(not(windows))]
    let bin_name = "tlmgr";

    if let Ok(entries) = fs::read_dir(root.join("bin")) {
        for entry in entries.flatten() {
            let dir = entry.path();
            if dir.is_dir() {
                let tlmgr = dir.join(bin_name);
                if tlmgr.is_file() {
                    return Some((dir, tlmgr));
                }
            }
        }
    }
    None
}

fn apply_isolated_tex_env(cmd: &mut Command, tt_root: &Path, texbin: &Path, iso_cache: &Path) {
    for strip in [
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
        "XDG_CACHE_HOME",
    ] {
        cmd.env_remove(strip);
    }
    #[cfg(windows)]
    let sep = ";";
    #[cfg(not(windows))]
    let sep = ":";

    let clean_root = normalize_host_path(tt_root);
    let clean_bin = normalize_host_path(texbin);
    let clean_cache = normalize_host_path(iso_cache);

    let texmfcnf = format!(
        "{}{}{}",
        clean_root.join("texmf-config").display(),
        sep,
        clean_root.join("texmf-dist").join("web2c").display()
    );
    cmd.env("TEXMFROOT", &clean_root);
    cmd.env("TEXMFDIST", clean_root.join("texmf-dist"));
    cmd.env("TEXMFSYSVAR", clean_root.join("texmf-var"));
    cmd.env("TEXMFSYSCONFIG", clean_root.join("texmf-config"));
    cmd.env("TEXMFCNF", texmfcnf);
    cmd.env("TEXMFVAR", clean_cache.join("texmf-var"));
    cmd.env("TEXMFCONFIG", clean_cache.join("texmf-config"));
    cmd.env("TEXMFHOME", clean_cache.join("texmf-home"));
    cmd.env("XDG_CACHE_HOME", clean_cache.join("xdg"));

    let existing_path = std::env::var("PATH").unwrap_or_default();
    cmd.env("PATH", format!("{}{sep}{existing_path}", clean_bin.display()));
}

/// Installs/repairs an isolated minimal TinyTeX (XeLaTeX + STIX2 + Fandol + TikZ/math packages)
/// into `<data_root>/runtime/tinytex`.
pub fn install_tinytex_runtime_blocking(
    app: &AppHandle,
    sidecar: &SidecarManager,
    cfg: &BootstrapConfig,
    resource_dir: Option<&Path>,
    mirror: Option<&str>,
) -> Result<RuntimeInstallResult, String> {
    let comp = "tinytex";
    let res = install_tinytex_inner(app, sidecar, cfg, resource_dir, mirror);
    if let Err(ref e) = res {
        emit_progress(app, comp, "error", 0, e.clone(), true, Some(e.clone()));
    }
    res
}

fn install_tinytex_inner(
    app: &AppHandle,
    sidecar: &SidecarManager,
    cfg: &BootstrapConfig,
    resource_dir: Option<&Path>,
    mirror: Option<&str>,
) -> Result<RuntimeInstallResult, String> {
    let comp = "tinytex";
    cfg.ensure_directories()?;
    let data_root = normalize_host_path(Path::new(&cfg.data_root));
    let runtime_root = data_root.join("runtime");
    let target_dir = runtime_root.join("tinytex");
    let stamp = unique_stamp();
    let temp_dir = data_root.join("tmp").join(format!("install-tinytex-{stamp}"));
    let stage_dir = runtime_root.join(format!(".tinytex-stage-{stamp}"));
    let iso_cache = temp_dir.join("texcache");
    for d in [
        &temp_dir,
        &iso_cache.join("texmf-var"),
        &iso_cache.join("texmf-config"),
        &iso_cache.join("texmf-home"),
        &iso_cache.join("xdg"),
    ] {
        fs::create_dir_all(d).map_err(|e| format!("Failed to create {}: {e}", d.display()))?;
    }

    let cleanup = |t: &Path, s: &Path| {
        let _ = fs::remove_dir_all(t);
        let _ = fs::remove_dir_all(s);
    };

    let (base_urls, ctan_mirrors) = resolve_tinytex_sources(mirror, std::env::consts::OS)?;
    let asset_name = tinytex_asset_name_for(std::env::consts::OS)?;
    let base_archive = temp_dir.join(&asset_name);

    // 1. Download TinyTeX-0 base archive
    if let Err(e) = download_with_fallback(
        app,
        comp,
        &base_urls,
        &base_archive,
        4,
        24,
        &format!("TinyTeX base ({TINYTEX_VERSION})"),
    ) {
        cleanup(&temp_dir, &stage_dir);
        return Err(e);
    }

    // 2. Extract TinyTeX-0
    emit_progress(app, comp, "extracting", 25, "Extracting TinyTeX-0 base infrastructure...", false, None);
    let extract_dir = temp_dir.join("extract");
    fs::create_dir_all(&extract_dir)
        .map_err(|e| format!("Failed to create extract dir: {e}"))?;

    #[cfg(windows)]
    {
        let mut sfx = Command::new(&base_archive);
        sfx.arg("-y")
            .arg(format!("-o{}", extract_dir.display()))
            .current_dir(&extract_dir);
        if let Err(e) = run_streaming_command(app, comp, "extracting", 25, 32, &mut sfx) {
            cleanup(&temp_dir, &stage_dir);
            return Err(format!("Failed to extract TinyTeX-0 Windows archive: {e}"));
        }
    }
    #[cfg(not(windows))]
    {
        let mut tar_cmd = Command::new(system_tar_bin());
        tar_cmd.args(["-xzf"]).arg(&base_archive).args(["-C"]).arg(&extract_dir);
        if let Err(e) = run_streaming_command(app, comp, "extracting", 25, 32, &mut tar_cmd) {
            cleanup(&temp_dir, &stage_dir);
            return Err(format!("Failed to extract TinyTeX-0 archive: {e}"));
        }
    }

    let extracted_root = match find_extracted_tinytex_root(&extract_dir) {
        Some(p) => p,
        None => {
            cleanup(&temp_dir, &stage_dir);
            return Err("Extracted TinyTeX-0 archive did not contain TinyTeX/bin.".to_string());
        }
    };
    if let Err(e) = fs::rename(&extracted_root, &stage_dir) {
        cleanup(&temp_dir, &stage_dir);
        return Err(format!("Failed to stage TinyTeX directory: {e}"));
    }

    let (texbin, tlmgr_bin) = match find_tlmgr_in_tinytex(&stage_dir) {
        Some(pair) => pair,
        None => {
            cleanup(&temp_dir, &stage_dir);
            return Err("tlmgr binary not found inside extracted TinyTeX.".to_string());
        }
    };

    // 3. Configure tlmgr options & CTAN repository (trying mirrors in order)
    emit_progress(app, comp, "configuring", 33, "Configuring isolated tlmgr repository & options...", false, None);
    let mut repo_ok = false;
    for repo_url in &ctan_mirrors {
        let mut cmd = Command::new(&tlmgr_bin);
        apply_isolated_tex_env(&mut cmd, &stage_dir, &texbin, &iso_cache);
        cmd.args(["option", "repository", repo_url]);
        if run_streaming_command(app, comp, "configuring", 33, 35, &mut cmd).is_ok() {
            repo_ok = true;
            break;
        }
    }
    if !repo_ok {
        cleanup(&temp_dir, &stage_dir);
        return Err("Failed to configure tlmgr CTAN repository.".to_string());
    }

    for (opt, val) in [("docfiles", "0"), ("srcfiles", "0"), ("autobackup", "0")] {
        let mut cmd = Command::new(&tlmgr_bin);
        apply_isolated_tex_env(&mut cmd, &stage_dir, &texbin, &iso_cache);
        cmd.args(["option", opt, val]);
        let _ = run_streaming_command(app, comp, "configuring", 35, 36, &mut cmd);
    }

    // 4. Install audited packages from scripts/tinytex-packages.txt in batches of 25
    let packages = parse_manifest_lines(TINYTEX_PACKAGES_TXT);
    let batch_size = 25usize;
    let total_batches = packages.len().div_ceil(batch_size).max(1);

    for (batch_idx, chunk) in packages.chunks(batch_size).enumerate() {
        let b_start = 36 + ((batch_idx * 44) / total_batches) as u8;
        let b_end = 36 + (((batch_idx + 1) * 44) / total_batches) as u8;
        emit_progress(
            app,
            comp,
            "installing_packages",
            b_start,
            format!(
                "Installing TeX Live batch {}/{} ({} packages)...",
                batch_idx + 1,
                total_batches,
                chunk.len()
            ),
            false,
            None,
        );

        let mut succeeded = false;
        for attempt in 1..=2 {
            let mut cmd = Command::new(&tlmgr_bin);
            apply_isolated_tex_env(&mut cmd, &stage_dir, &texbin, &iso_cache);
            cmd.arg("install").args(chunk);
            if run_streaming_command(app, comp, "installing_packages", b_start, b_end, &mut cmd).is_ok() {
                succeeded = true;
                break;
            }
            if attempt < 2 {
                // Switch to fallback CTAN mirror if available before retry
                if let Some(fallback_repo) = ctan_mirrors.get(attempt) {
                    let mut sw = Command::new(&tlmgr_bin);
                    apply_isolated_tex_env(&mut sw, &stage_dir, &texbin, &iso_cache);
                    sw.args(["option", "repository", fallback_repo]);
                    let _ = run_streaming_command(app, comp, "installing_packages", b_start, b_start, &mut sw);
                }
                std::thread::sleep(Duration::from_secs(2));
            }
        }

        if !succeeded {
            // Fall back to per-package install so transient misses or retired aliases report clearly
            for pkg in chunk {
                let mut cmd = Command::new(&tlmgr_bin);
                apply_isolated_tex_env(&mut cmd, &stage_dir, &texbin, &iso_cache);
                cmd.args(["install", pkg]);
                if let Err(e) = run_streaming_command(app, comp, "installing_packages", b_start, b_end, &mut cmd) {
                    cleanup(&temp_dir, &stage_dir);
                    return Err(format!("Failed to install TeX package '{pkg}': {e}"));
                }
            }
        }
    }

    // 5. Harden texmf.cnf (disable shell_escape) & build xelatex.fmt + ls-R
    emit_progress(app, comp, "configuring", 82, "Hardening texmf.cnf & building XeLaTeX format...", false, None);
    let web2c_cfg = stage_dir.join("texmf-config").join("web2c");
    fs::create_dir_all(&web2c_cfg)
        .map_err(|e| format!("Failed to create texmf-config/web2c: {e}"))?;
    fs::write(
        web2c_cfg.join("texmf.cnf"),
        "% Holograph Studio hardened TeX Live configuration\nshell_escape = f\nopenout_any = p\nopenin_any = p\n",
    )
    .map_err(|e| format!("Failed to write hardened texmf.cnf: {e}"))?;

    #[cfg(windows)]
    let (mktexlsr_name, fmtutil_name, kpsewhich_name) =
        ("mktexlsr.exe", "fmtutil-sys.exe", "kpsewhich.exe");
    #[cfg(not(windows))]
    let (mktexlsr_name, fmtutil_name, kpsewhich_name) = ("mktexlsr", "fmtutil-sys", "kpsewhich");

    let mktexlsr = texbin.join(mktexlsr_name);
    if mktexlsr.is_file() {
        let mut cmd = Command::new(&mktexlsr);
        apply_isolated_tex_env(&mut cmd, &stage_dir, &texbin, &iso_cache);
        let _ = run_streaming_command(app, comp, "configuring", 83, 85, &mut cmd);
    }

    let fmtutil = texbin.join(fmtutil_name);
    if fmtutil.is_file() {
        let mut cmd = Command::new(&fmtutil);
        apply_isolated_tex_env(&mut cmd, &stage_dir, &texbin, &iso_cache);
        cmd.args(["--byfmt", "xelatex"]);
        if let Err(e) = run_streaming_command(app, comp, "configuring", 85, 90, &mut cmd) {
            cleanup(&temp_dir, &stage_dir);
            return Err(format!("fmtutil-sys --byfmt xelatex failed: {e}"));
        }
    }

    // 6. Verify xelatex + kpsewhich + mandatory OpenType fonts
    emit_progress(app, comp, "verifying", 91, "Verifying XeLaTeX, STIX Two, and Fandol fonts...", false, None);
    if !has_valid_texbin(&texbin) {
        cleanup(&temp_dir, &stage_dir);
        return Err("TinyTeX verification failed: xelatex or kpsewhich missing.".to_string());
    }
    let kpsewhich = texbin.join(kpsewhich_name);
    for font in [
        "STIXTwoMath-Regular.otf",
        "STIXTwoText-Regular.otf",
        "FandolSong-Regular.otf",
        "FandolHei-Regular.otf",
    ] {
        let mut cmd = Command::new(&kpsewhich);
        configure_hidden(&mut cmd);
        apply_isolated_tex_env(&mut cmd, &stage_dir, &texbin, &iso_cache);
        cmd.arg(font);
        let out = cmd
            .output()
            .map_err(|e| format!("Failed to run kpsewhich for {font}: {e}"))?;
        let resolved = String::from_utf8_lossy(&out.stdout).trim().to_string();
        if !out.status.success() || resolved.is_empty() {
            cleanup(&temp_dir, &stage_dir);
            return Err(format!("TinyTeX verification failed: font '{font}' not found."));
        }
    }

    let marker_json = format!(
        "{{\"tinytexVersion\":\"{TINYTEX_VERSION}\",\"installedBy\":\"holograph-studio\"}}"
    );
    let _ = fs::write(stage_dir.join(".holograph-tinytex-ready"), &marker_json);
    let _ = fs::write(stage_dir.join(USER_INSTALLED_MARKER), &marker_json);

    // 7. Promote into <data_root>/runtime/tinytex and refresh sidecar
    emit_progress(app, comp, "restarting", 95, "Activating TinyTeX & refreshing Sidecar FN_TEXBIN...", false, None);
    if let Err(e) = swap_directory_atomically(&stage_dir, &target_dir) {
        cleanup(&temp_dir, &stage_dir);
        return Err(e);
    }
    let _ = fs::remove_dir_all(&temp_dir);

    let updated_rt = resolve_runtime_paths(cfg, resource_dir);
    let sidecar_info = if updated_rt.python_exe.is_some() {
        Some(sidecar.restart(app, cfg, &updated_rt)?)
    } else {
        Some(sidecar.info())
    };
    let diagnostics = build_diagnostics(sidecar, cfg, resource_dir);
    let final_texbin = find_texbin_in_tinytex(&target_dir)
        .map(|p| p.to_string_lossy().to_string())
        .unwrap_or_else(|| target_dir.to_string_lossy().to_string());

    emit_progress(
        app,
        comp,
        "done",
        100,
        format!("TinyTeX ({TINYTEX_VERSION}) installed and XeLaTeX verified."),
        true,
        None,
    );

    Ok(RuntimeInstallResult {
        component: comp.to_string(),
        ok: true,
        install_dir: target_dir.to_string_lossy().to_string(),
        executable_path: final_texbin,
        sidecar: sidecar_info,
        diagnostics,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_resolve_python_sources_official_and_cn() {
        let (urls_off, pip_off) =
            resolve_python_sources(Some("official"), None, "windows", "x86_64").unwrap();
        assert_eq!(urls_off.len(), 1);
        assert!(urls_off[0].contains("x86_64-pc-windows-msvc-install_only_stripped.tar.gz"));
        assert!(pip_off.is_none());

        let (urls_cn, pip_cn) =
            resolve_python_sources(Some("cn"), None, "macos", "aarch64").unwrap();
        assert!(urls_cn.len() >= 2);
        assert!(urls_cn[0].contains("aarch64-apple-darwin"));
        assert!(urls_cn.last().unwrap().starts_with(PYTHON_OFFICIAL_BASE));
        assert_eq!(pip_cn.as_deref(), Some(PYPI_TUNA));

        let (_, pip_custom) = resolve_python_sources(
            Some("https://mirrors.aliyun.com/pypi/simple/"),
            None,
            "windows",
            "x86_64",
        )
        .unwrap();
        assert_eq!(
            pip_custom.as_deref(),
            Some("https://mirrors.aliyun.com/pypi/simple/")
        );
    }

    #[test]
    fn test_resolve_tinytex_sources_official_and_cn() {
        let (base_cn, ctan_cn) = resolve_tinytex_sources(Some("cn"), "windows").unwrap();
        assert!(base_cn[0].contains("TinyTeX-0-windows-"));
        assert_eq!(ctan_cn[0], CTAN_TUNA);
        assert_eq!(ctan_cn.last().map(String::as_str), Some(CTAN_OFFICIAL));

        let (base_mac, ctan_off) = resolve_tinytex_sources(None, "macos").unwrap();
        assert!(base_mac[0].contains("TinyTeX-0-darwin-"));
        assert_eq!(ctan_off, vec![CTAN_OFFICIAL.to_string()]);
    }

    #[test]
    fn test_embedded_manifests_parse_cleanly() {
        let reqs = parse_manifest_lines(CORE_REQUIREMENTS_TXT);
        assert!(reqs.iter().any(|r| r.starts_with("numpy")));
        assert!(reqs.iter().any(|r| r.starts_with("pymupdf")));
        assert!(reqs.iter().any(|r| r.starts_with("fastapi")));

        let pkgs = parse_manifest_lines(TINYTEX_PACKAGES_TXT);
        assert!(pkgs.len() > 80);
        assert!(pkgs.contains(&"stix2-otf".to_string()));
        assert!(pkgs.contains(&"fandol".to_string()));
        assert!(pkgs.contains(&"xetex".to_string()));
    }
}
