use crate::bootstrap::{
    resolve_runtime_paths, save_config, validate_new_data_root, BootstrapConfig, BootstrapSnapshot,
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
    app.path().resource_dir().ok()
}

fn file_path_to_string(fp: FilePath) -> String {
    match fp {
        FilePath::Path(p) => p.to_string_lossy().to_string(),
        FilePath::Url(u) => u.to_string(),
    }
}

#[tauri::command]
pub fn get_sidecar_info(state: State<'_, AppState>) -> SidecarInfo {
    state.sidecar.info()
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
    let target = PathBuf::from(raw_root.trim());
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
            let p = PathBuf::from(dp);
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
            let p = PathBuf::from(dp);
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

#[tauri::command]
pub async fn save_file_dialog(
    app: AppHandle,
    title: Option<String>,
    default_name: Option<String>,
    filters: Option<Vec<FileFilterSpec>>,
    default_path: Option<String>,
) -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut builder = app.dialog().file();
        if let Some(t) = title {
            builder = builder.set_title(t);
        }
        if let Some(name) = default_name {
            builder = builder.set_file_name(name);
        }
        if let Some(dp) = default_path {
            let p = PathBuf::from(dp);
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
        Ok(builder.blocking_save_file().map(file_path_to_string))
    })
    .await
    .map_err(|e| format!("Save dialog task failed: {e}"))?
}

#[tauri::command]
pub fn open_path_in_os(app: AppHandle, path: String) -> Result<(), String> {
    let trimmed = path.trim();
    if trimmed.is_empty() {
        return Err("Path cannot be empty.".to_string());
    }
    app.opener()
        .open_path(trimmed, None::<&str>)
        .map_err(|e| format!("Failed to open path in OS: {e}"))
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
