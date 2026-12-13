use crate::bootstrap::{
    normalize_host_path, resolve_runtime_paths, save_config, validate_new_data_root,
    BootstrapConfig, BootstrapSnapshot,
};
use crate::runtime_installer::{
    build_diagnostics, install_python_runtime_blocking, install_tinytex_runtime_blocking,
    RuntimeInstallResult, RuntimeInstallerLocks, SidecarDiagnostics,
};
use crate::sidecar::{SidecarInfo, SidecarManager};
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use tauri::{AppHandle, Manager, State};
use tauri_plugin_dialog::{DialogExt, FilePath};
use tauri_plugin_opener::OpenerExt;

pub struct AppState {
    pub sidecar: SidecarManager,
    pub bootstrap_config: Mutex<BootstrapConfig>,
    pub bootstrap_file: PathBuf,
    pub installer_locks: RuntimeInstallerLocks,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct FileFilterSpec {
    pub name: String,
    pub extensions: Vec<String>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PlatformInfo {
    pub os: String,
    pub arch: String,
    pub app_version: String,
    pub is_dev: bool,
    pub bundled_python_ready: bool,
    pub bundled_tex_ready: bool,
    pub supports_local_cuda_training: bool,
}

fn resource_dir_opt(app: &AppHandle) -> Option<PathBuf> {
    app.path()
        .resource_dir()
        .ok()
        .map(|p| normalize_host_path(&p))
}

fn file_path_to_string(fp: FilePath) -> String {
    match fp {
        FilePath::Path(p) => normalize_host_path(&p).to_string_lossy().to_string(),
        FilePath::Url(u) => u.to_string(),
    }
}

#[tauri::command]
pub fn get_sidecar_info(state: State<'_, AppState>) -> SidecarInfo {
    state.sidecar.info()
}

#[tauri::command]
pub fn get_sidecar_diagnostics(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<SidecarDiagnostics, String> {
    let cfg = state
        .bootstrap_config
        .lock()
        .map_err(|_| "Config lock poisoned".to_string())?
        .clone();
    let res_dir = resource_dir_opt(&app);
    Ok(build_diagnostics(&state.sidecar, &cfg, res_dir.as_deref()))
}

#[tauri::command]
pub async fn restart_sidecar(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<SidecarInfo, String> {
    let cfg = state
        .bootstrap_config
        .lock()
        .map_err(|_| "Config lock poisoned".to_string())?
        .clone();
    let res_dir = resource_dir_opt(&app);
    let runtime = resolve_runtime_paths(&cfg, res_dir.as_deref());
    let mgr = state.sidecar.clone();
    tauri::async_runtime::spawn_blocking(move || mgr.restart(&app, &cfg, &runtime))
        .await
        .map_err(|e| format!("Restart task join error: {e}"))?
}

#[tauri::command]
pub async fn install_python_runtime(
    app: AppHandle,
    state: State<'_, AppState>,
    mirror: Option<String>,
    pip_index_url: Option<String>,
) -> Result<RuntimeInstallResult, String> {
    let _guard = state.installer_locks.acquire_python()?;
    let cfg = state
        .bootstrap_config
        .lock()
        .map_err(|_| "Config lock poisoned".to_string())?
        .clone();
    let res_dir = resource_dir_opt(&app);
    let mgr = state.sidecar.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let _hold = _guard;
        install_python_runtime_blocking(
            &app,
            &mgr,
            &cfg,
            res_dir.as_deref(),
            mirror.as_deref(),
            pip_index_url.as_deref(),
        )
    })
    .await
    .map_err(|e| format!("Python installer task join error: {e}"))?
}

#[tauri::command]
pub async fn install_tinytex_runtime(
    app: AppHandle,
    state: State<'_, AppState>,
    mirror: Option<String>,
) -> Result<RuntimeInstallResult, String> {
    let _guard = state.installer_locks.acquire_tinytex()?;
    let cfg = state
        .bootstrap_config
        .lock()
        .map_err(|_| "Config lock poisoned".to_string())?
        .clone();
    let res_dir = resource_dir_opt(&app);
    let mgr = state.sidecar.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let _hold = _guard;
        install_tinytex_runtime_blocking(&app, &mgr, &cfg, res_dir.as_deref(), mirror.as_deref())
    })
    .await
    .map_err(|e| format!("TinyTeX installer task join error: {e}"))?
}

#[tauri::command]
pub fn get_bootstrap_config(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<BootstrapSnapshot, String> {
    let cfg = state
        .bootstrap_config
        .lock()
        .map_err(|_| "Config lock poisoned".to_string())?
        .clone();
    let res_dir = resource_dir_opt(&app);
    let runtime = resolve_runtime_paths(&cfg, res_dir.as_deref());
    Ok(BootstrapSnapshot {
        config: cfg,
        config_file: state.bootstrap_file.to_string_lossy().to_string(),
        runtime,
    })
}

#[tauri::command]
pub async fn set_data_root(
    app: AppHandle,
    state: State<'_, AppState>,
    data_root: Option<String>,
    new_root: Option<String>,
    restart_engine: Option<bool>,
) -> Result<BootstrapSnapshot, String> {
    let raw_root = data_root
        .or(new_root)
        .ok_or_else(|| "Missing required parameter: dataRoot".to_string())?;
    let target = normalize_host_path(Path::new(raw_root.trim()));
    let updated_cfg = {
        let mut guard = state
            .bootstrap_config
            .lock()
            .map_err(|_| "Config lock poisoned".to_string())?;
        validate_new_data_root(Path::new(&guard.data_root), &target)?;
        let fresh = BootstrapConfig::from_data_root(&target);
        fresh.ensure_directories()?;
        save_config(&state.bootstrap_file, &fresh)?;
        *guard = fresh.clone();
        fresh
    };

    let res_dir = resource_dir_opt(&app);
    let runtime = resolve_runtime_paths(&updated_cfg, res_dir.as_deref());

    if restart_engine.unwrap_or(true) {
        let mgr = state.sidecar.clone();
        let app_clone = app.clone();
        let cfg_clone = updated_cfg.clone();
        let rt_clone = runtime.clone();
        let _ = tauri::async_runtime::spawn_blocking(move || {
            mgr.restart(&app_clone, &cfg_clone, &rt_clone)
        })
        .await;
    }

    Ok(BootstrapSnapshot {
        config: updated_cfg,
        config_file: state.bootstrap_file.to_string_lossy().to_string(),
        runtime,
    })
}

#[tauri::command]
pub async fn pick_directory(
    app: AppHandle,
    title: Option<String>,
    default_path: Option<String>,
) -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut builder = app.dialog().file();
        if let Some(t) = title {
            builder = builder.set_title(t);
        }
        if let Some(dp) = default_path {
            let p = normalize_host_path(Path::new(&dp));
            if p.exists() {
                builder = builder.set_directory(p);
            }
        }
        Ok(builder.blocking_pick_folder().map(file_path_to_string))
    })
    .await
    .map_err(|e| format!("Dialog task failed: {e}"))?
}

#[tauri::command]
pub async fn pick_files(
    app: AppHandle,
    title: Option<String>,
    filters: Option<Vec<FileFilterSpec>>,
    multiple: Option<bool>,
    default_path: Option<String>,
) -> Result<Vec<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut builder = app.dialog().file();
        if let Some(t) = title {
            builder = builder.set_title(t);
        }
        if let Some(dp) = default_path {
            let p = normalize_host_path(Path::new(&dp));
            if p.exists() {
                builder = builder.set_directory(p);
            }
        }
        if let Some(fs_list) = filters {
            for f in fs_list {
                let ext_refs: Vec<&str> = f.extensions.iter().map(String::as_str).collect();
                builder = builder.add_filter(f.name, &ext_refs);
            }
        }
        if multiple.unwrap_or(false) {
            Ok(builder
                .blocking_pick_files()
                .map(|v| v.into_iter().map(file_path_to_string).collect())
                .unwrap_or_default())
        } else {
            Ok(builder
                .blocking_pick_file()
                .map(|p| vec![file_path_to_string(p)])
                .unwrap_or_default())
        }
    })
    .await
    .map_err(|e| format!("File dialog task failed: {e}"))?
}

fn resolve_existing_dir(primary: Option<&str>, fallback: Option<&str>) -> Option<PathBuf> {
    for cand in [primary, fallback].into_iter().flatten() {
        let trimmed = cand.trim();
        if trimmed.is_empty() {
            continue;
        }
        let mut cur = normalize_host_path(Path::new(trimmed));
        if cur.is_file() {
            if let Some(parent) = cur.parent() {
                if parent.is_dir() {
                    return Some(parent.to_path_buf());
                }
            }
        }
        if cur.is_dir() {
            return Some(cur);
        }
        // Walk up to nearest existing ancestor directory (e.g., if outputDir not created yet)
        while let Some(parent) = cur.parent() {
            if parent.is_dir() {
                return Some(parent.to_path_buf());
            }
            cur = parent.to_path_buf();
        }
    }
    None
}

fn sanitize_default_file_name(raw: &str) -> Option<String> {
    let cleaned: String = raw
        .trim()
        .chars()
        .map(|c| match c {
            '<' | '>' | ':' | '"' | '/' | '\\' | '|' | '?' | '*' => '_',
            c if c.is_control() => '_',
            c => c,
        })
        .collect();
    let trimmed = cleaned.trim().trim_end_matches(['.', ' ']).to_string();
    if trimmed.is_empty() {
        None
    } else {
        Some(trimmed)
    }
}

fn normalize_filter_extensions(exts: &[String]) -> Vec<String> {
    exts.iter()
        .map(|e| e.trim().trim_start_matches('.').to_string())
        .filter(|e| !e.is_empty())
        .collect()
}

#[tauri::command]
pub async fn save_file_dialog(
    app: AppHandle,
    state: State<'_, AppState>,
    title: Option<String>,
    default_dir: Option<String>,
    default_path: Option<String>,
    default_name: Option<String>,
    filters: Option<Vec<FileFilterSpec>>,
) -> Result<Option<String>, String> {
    let fallback_output_dir = state
        .bootstrap_config
        .lock()
        .ok()
        .map(|cfg| cfg.paths.output_dir.clone());

    tauri::async_runtime::spawn_blocking(move || {
        let mut builder = app.dialog().file();
        if let Some(t) = title.as_deref().map(str::trim).filter(|s| !s.is_empty()) {
            builder = builder.set_title(t);
        }
        if let Some(dir) = resolve_existing_dir(
            default_dir.as_deref().or(default_path.as_deref()),
            fallback_output_dir.as_deref(),
        ) {
            builder = builder.set_directory(dir);
        }
        if let Some(name) = default_name
            .as_deref()
            .and_then(sanitize_default_file_name)
        {
            builder = builder.set_file_name(name);
        }
        if let Some(fs_list) = filters {
            for f in fs_list {
                let normalized = normalize_filter_extensions(&f.extensions);
                if normalized.is_empty() {
                    continue;
                }
                let ext_refs: Vec<&str> = normalized.iter().map(String::as_str).collect();
                builder = builder.add_filter(f.name, &ext_refs);
            }
        }
        Ok(builder.blocking_save_file().map(file_path_to_string))
    })
    .await
    .map_err(|e| format!("Save dialog task failed: {e}"))?
}

#[tauri::command]
pub fn open_path_in_os(
    app: AppHandle,
    path: String,
    reveal: Option<bool>,
) -> Result<(), String> {
    let trimmed = path.trim();
    if trimmed.is_empty() {
        return Err("Path cannot be empty.".to_string());
    }
    let target = normalize_host_path(Path::new(trimmed));
    if target.is_dir() {
        return app
            .opener()
            .open_path(target.to_string_lossy().to_string(), None::<&str>)
            .map_err(|e| format!("Failed to open directory in OS: {e}"));
    }
    if target.is_file() {
        if reveal.unwrap_or(true) {
            if app.opener().reveal_item_in_dir(&target).is_ok() {
                return Ok(());
            }
            if let Some(parent) = target.parent() {
                if parent.is_dir() {
                    return app
                        .opener()
                        .open_path(parent.to_string_lossy().to_string(), None::<&str>)
                        .map_err(|e| format!("Failed to open parent directory in OS: {e}"));
                }
            }
        }
        return app
            .opener()
            .open_path(target.to_string_lossy().to_string(), None::<&str>)
            .map_err(|e| format!("Failed to open file in OS: {e}"));
    }
    if let Some(parent) = resolve_existing_dir(Some(trimmed), None) {
        return app
            .opener()
            .open_path(parent.to_string_lossy().to_string(), None::<&str>)
            .map_err(|e| format!("Failed to open nearest directory in OS: {e}"));
    }
    Err(format!("Path does not exist: {trimmed}"))
}

#[tauri::command]
pub fn get_platform_info(
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<PlatformInfo, String> {
    let cfg = state
        .bootstrap_config
        .lock()
        .map_err(|_| "Config lock poisoned".to_string())?
        .clone();
    let res_dir = resource_dir_opt(&app);
    let runtime = resolve_runtime_paths(&cfg, res_dir.as_deref());

    let os = std::env::consts::OS.to_string();
    let arch = std::env::consts::ARCH.to_string();
    let supports_local_cuda_training = os == "windows" || os == "linux";

    Ok(PlatformInfo {
        os,
        arch,
        app_version: app.package_info().version.to_string(),
        is_dev: runtime.is_dev,
        bundled_python_ready: runtime.python_exe.is_some(),
        bundled_tex_ready: runtime.texbin_dir.is_some(),
        supports_local_cuda_training,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn test_sanitize_default_file_name() {
        assert_eq!(
            sanitize_default_file_name("连续介质力学_作业3.pdf").as_deref(),
            Some("连续介质力学_作业3.pdf")
        );
        assert_eq!(
            sanitize_default_file_name("hw:3/final*?.pdf").as_deref(),
            Some("hw_3_final__.pdf")
        );
        assert_eq!(
            sanitize_default_file_name("  report.pdf..  ").as_deref(),
            Some("report.pdf")
        );
        assert_eq!(sanitize_default_file_name("   ...  "), None);
    }

    #[test]
    fn test_normalize_filter_extensions() {
        let raw = vec![
            ".pdf".to_string(),
            " PNG ".to_string(),
            "".to_string(),
            ".".to_string(),
            "*".to_string(),
        ];
        assert_eq!(
            normalize_filter_extensions(&raw),
            vec!["pdf".to_string(), "PNG".to_string(), "*".to_string()]
        );
    }

    #[test]
    fn test_resolve_existing_dir_handles_files_and_ancestors() {
        let tmp = std::env::temp_dir().join("holograph_save_dialog_dir_test");
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let file = tmp.join("sample.pdf");
        fs::write(&file, b"%PDF-1.4").unwrap();

        assert_eq!(
            resolve_existing_dir(Some(&tmp.to_string_lossy()), None),
            Some(tmp.clone())
        );
        assert_eq!(
            resolve_existing_dir(Some(&file.to_string_lossy()), None),
            Some(tmp.clone())
        );
        let nested = tmp.join("does_not_exist").join("deep");
        assert_eq!(
            resolve_existing_dir(Some(&nested.to_string_lossy()), None),
            Some(tmp.clone())
        );
        assert_eq!(
            resolve_existing_dir(None, Some(&tmp.to_string_lossy())),
            Some(tmp.clone())
        );

        let _ = fs::remove_dir_all(&tmp);
    }
}
