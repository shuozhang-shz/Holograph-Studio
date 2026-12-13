pub mod bootstrap;
pub mod commands;
pub mod process_guard;
pub mod runtime_installer;
pub mod sidecar;

use crate::bootstrap::{load_or_init, normalize_host_path, resolve_runtime_paths};
use crate::commands::AppState;
use crate::runtime_installer::RuntimeInstallerLocks;
use crate::sidecar::SidecarManager;
use std::sync::Mutex;
use tauri::{Manager, RunEvent};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let sidecar_for_exit = SidecarManager::new();
    let sidecar_for_setup = sidecar_for_exit.clone();

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(move |app| {
            let app_config_dir = normalize_host_path(
                &app.path()
                    .app_config_dir()
                    .map_err(|e| format!("Unable to resolve app_config_dir: {e}"))?,
            );
            let local_data_dir = normalize_host_path(
                &app.path()
                    .app_local_data_dir()
                    .unwrap_or_else(|_| app_config_dir.clone()),
            );
            let resource_dir = app
                .path()
                .resource_dir()
                .ok()
                .map(|p| normalize_host_path(&p));

            let (cfg, cfg_file) = load_or_init(&app_config_dir, &local_data_dir)?;
            let runtime = resolve_runtime_paths(&cfg, resource_dir.as_deref());

            app.manage(AppState {
                sidecar: sidecar_for_setup.clone(),
                bootstrap_config: Mutex::new(cfg.clone()),
                bootstrap_file: cfg_file,
                installer_locks: RuntimeInstallerLocks::new(),
            });

            // Launch Python sidecar asynchronously so the Studio window opens immediately
            // without blocking UI paint; emits `sidecar:status` when ready.
            let handle = app.handle().clone();
            let mgr = sidecar_for_setup.clone();
            std::thread::spawn(move || {
                let _ = mgr.start(&handle, &cfg, &runtime);
            });

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_sidecar_info,
            commands::get_sidecar_diagnostics,
            commands::restart_sidecar,
            commands::install_python_runtime,
            commands::install_tinytex_runtime,
            commands::get_bootstrap_config,
            commands::set_data_root,
            commands::pick_directory,
            commands::pick_files,
            commands::save_file_dialog,
            commands::open_path_in_os,
            commands::get_platform_info,
        ])
        .build(tauri::generate_context!())
        .expect("error while building Holograph Studio Tauri application");

    app.run(move |_app_handle, event| {
        if matches!(event, RunEvent::ExitRequested { .. } | RunEvent::Exit) {
            sidecar_for_exit.shutdown();
        }
    });
}
