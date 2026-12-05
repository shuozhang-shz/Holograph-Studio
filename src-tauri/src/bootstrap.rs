use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BootstrapPaths {
    pub models_dir: String,
    pub cache_dir: String,
    pub output_dir: String,
    pub ml_ext_dir: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BootstrapConfig {
    pub version: u32,
    pub data_root: String,
    pub paths: BootstrapPaths,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct RuntimePaths {
    pub is_dev: bool,
    pub python_exe: Option<String>,
    pub tinytex_root: Option<String>,
    pub texbin_dir: Option<String>,
    pub vendor_dir: Option<String>,
    pub backend_dir: Option<String>,
    pub preload_preset_tar: Option<String>,
    pub studio_config_file: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BootstrapSnapshot {
    #[serde(flatten)]
    pub config: BootstrapConfig,
    pub config_file: String,
    pub runtime: RuntimePaths,
}

impl BootstrapConfig {
    pub fn from_data_root(data_root: &Path) -> Self {
        let root_str = data_root.to_string_lossy().to_string();
        Self {
            version: 1,
            data_root: root_str,
            paths: BootstrapPaths {
                models_dir: data_root.join("models").to_string_lossy().to_string(),
                cache_dir: data_root.join("cache").to_string_lossy().to_string(),
                output_dir: data_root.join("output").to_string_lossy().to_string(),
                ml_ext_dir: data_root.join("ml-ext").to_string_lossy().to_string(),
            },
        }
    }

    pub fn ensure_directories(&self) -> Result<(), String> {
        let root = Path::new(&self.data_root);
        let dirs = [
            root.to_path_buf(),
            PathBuf::from(&self.paths.models_dir),
            PathBuf::from(&self.paths.cache_dir),
            PathBuf::from(&self.paths.output_dir),
            PathBuf::from(&self.paths.ml_ext_dir),
            root.join("data"),
            root.join("runs"),
            root.join("projects"),
            root.join("logs"),
            root.join("tmp"),
            PathBuf::from(&self.paths.cache_dir).join("texmf-var"),
            PathBuf::from(&self.paths.cache_dir).join("texmf-config"),
            PathBuf::from(&self.paths.cache_dir).join("texmf-home"),
            PathBuf::from(&self.paths.cache_dir).join("xdg"),
            PathBuf::from(&self.paths.cache_dir).join("matplotlib"),
        ];
        for d in dirs {
            fs::create_dir_all(&d)
                .map_err(|e| format!("Failed to create directory {}: {e}", d.display()))?;
        }
        Ok(())
    }
}

/// Returns true iff `dir` contains BOTH `xelatex` and `kpsewhich` executables.
/// Upstream p6/texmath.py, p7/compose.py, and p9/papers.py require both.
pub fn has_valid_texbin(dir: &Path) -> bool {
    #[cfg(windows)]
    let (xelatex, kpsewhich) = ("xelatex.exe", "kpsewhich.exe");
    #[cfg(not(windows))]
    let (xelatex, kpsewhich) = ("xelatex", "kpsewhich");

    dir.join(xelatex).is_file() && dir.join(kpsewhich).is_file()
}

/// Given a TinyTeX root directory, finds its platform `bin/<arch>` directory
/// containing both `xelatex` and `kpsewhich`.
pub fn find_texbin_in_tinytex(root: &Path) -> Option<PathBuf> {
    #[cfg(windows)]
    let candidates = [root.join("bin").join("windows"), root.join("bin").join("win32")];
    #[cfg(target_os = "macos")]
    let candidates = [
        root.join("bin").join("universal-darwin"),
        root.join("bin").join("x86_64-darwin"),
        root.join("bin").join("arm64-darwin"),
    ];
    #[cfg(all(unix, not(target_os = "macos")))]
    let candidates = [
        root.join("bin").join("x86_64-linux"),
        root.join("bin").join("aarch64-linux"),
    ];

    for cand in candidates {
        if has_valid_texbin(&cand) {
            return Some(cand);
        }
    }
    if let Ok(entries) = fs::read_dir(root.join("bin")) {
        for entry in entries.flatten() {
            let p = entry.path();
            if p.is_dir() && has_valid_texbin(&p) {
                return Some(p);
            }
        }
    }
    None
}

/// Detects the development workspace root (directory containing both `vendor/holograph` and `backend`).
pub fn detect_repo_root() -> Option<PathBuf> {
    let mut seeds: Vec<PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(p) = exe.parent() {
            seeds.push(p.to_path_buf());
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        seeds.push(cwd);
    }
    if let Some(manifest_dir) = option_env!("CARGO_MANIFEST_DIR") {
        seeds.push(PathBuf::from(manifest_dir));
    }

    for seed in seeds {
        let mut cur: Option<&Path> = Some(seed.as_path());
        for _ in 0..6 {
            if let Some(dir) = cur {
                if dir.join("vendor").join("holograph").is_dir() && dir.join("backend").is_dir() {
                    return Some(dir.to_path_buf());
                }
                cur = dir.parent();
            } else {
                break;
            }
        }
    }
    None
}

/// Computes a safe default `data_root`:
/// - Honors `HOLOGRAPH_DATA_ROOT` env var if set.
/// - In dev workspace (e.g. `E:\Holograph`), defaults to `<repo_root>/HolographData` (off C:/Desktop).
/// - In production, falls back to `<local_data_dir>/HolographStudio/Data` (user-configurable via `set_data_root`).
pub fn default_data_root(local_data_dir: &Path, repo_root: Option<&Path>) -> PathBuf {
    if let Ok(env_root) = std::env::var("HOLOGRAPH_DATA_ROOT") {
        let trimmed = env_root.trim();
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed);
        }
    }
    if let Some(repo) = repo_root {
        return repo.join("HolographData");
    }
    local_data_dir.join("HolographStudio").join("Data")
}

pub fn load_or_init(app_config_dir: &Path, local_data_dir: &Path) -> Result<(BootstrapConfig, PathBuf), String> {
    fs::create_dir_all(app_config_dir)
        .map_err(|e| format!("Failed to create app config dir {}: {e}", app_config_dir.display()))?;
    let config_file = app_config_dir.join("bootstrap.json");

    let cfg = if config_file.is_file() {
        let raw = fs::read_to_string(&config_file)
            .map_err(|e| format!("Failed to read {}: {e}", config_file.display()))?;
        match serde_json::from_str::<BootstrapConfig>(&raw) {
            Ok(parsed) if !parsed.data_root.trim().is_empty() => parsed,
            _ => {
                let repo = detect_repo_root();
                let root = default_data_root(local_data_dir, repo.as_deref());
                let fresh = BootstrapConfig::from_data_root(&root);
                save_config(&config_file, &fresh)?;
                fresh
            }
        }
    } else {
        let repo = detect_repo_root();
        let root = default_data_root(local_data_dir, repo.as_deref());
        let fresh = BootstrapConfig::from_data_root(&root);
        save_config(&config_file, &fresh)?;
        fresh
    };

    cfg.ensure_directories()?;
    Ok((cfg, config_file))
}

pub fn save_config(config_file: &Path, cfg: &BootstrapConfig) -> Result<(), String> {
    if let Some(parent) = config_file.parent() {
        fs::create_dir_all(parent)
            .map_err(|e| format!("Failed to create config parent dir: {e}"))?;
    }
    let json = serde_json::to_string_pretty(cfg)
        .map_err(|e| format!("Failed to serialize bootstrap config: {e}"))?;
    let tmp = config_file.with_extension("json.tmp");
    fs::write(&tmp, json).map_err(|e| format!("Failed to write {}: {e}", tmp.display()))?;
    #[cfg(windows)]
    if config_file.exists() {
        let _ = fs::remove_file(config_file);
    }
    fs::rename(&tmp, config_file)
        .map_err(|e| format!("Failed to commit {}: {e}", config_file.display()))?;
    Ok(())
}

/// Validates a user-selected `data_root` before updating `bootstrap.json`.
pub fn validate_new_data_root(current_root: &Path, new_root: &Path) -> Result<(), String> {
    let s = new_root.to_string_lossy();
    if s.trim().is_empty() {
        return Err("Data root path cannot be empty.".to_string());
    }
    if new_root.parent().is_none() {
        return Err("Please select a folder rather than a filesystem drive root.".to_string());
    }
    let cur_norm = current_root.to_string_lossy().to_lowercase();
    let new_norm = new_root.to_string_lossy().to_lowercase();
    if new_norm != cur_norm
        && (new_norm.starts_with(&format!("{cur_norm}\\"))
            || new_norm.starts_with(&format!("{cur_norm}/")))
    {
        return Err("New data root cannot be nested inside the current data root.".to_string());
    }
    Ok(())
}

/// Resolves bundled (production) or workspace (development) runtime binaries and app directories.
pub fn resolve_runtime_paths(cfg: &BootstrapConfig, resource_dir: Option<&Path>) -> RuntimePaths {
    let repo_root = detect_repo_root();
    let data_root = Path::new(&cfg.data_root);

    // 1. Python executable (prod bundled -> local staged runtime -> dev backend/.venv)
    let mut py_candidates: Vec<PathBuf> = Vec::new();
    if let Some(res) = resource_dir {
        #[cfg(windows)]
        py_candidates.push(res.join("runtime").join("python").join("python.exe"));
        #[cfg(not(windows))]
        py_candidates.push(res.join("runtime").join("python").join("bin").join("python3"));
    }
    if let Some(repo) = &repo_root {
        #[cfg(windows)]
        {
            py_candidates.push(repo.join("runtime").join("python").join("python.exe"));
            py_candidates.push(repo.join("backend").join(".venv").join("Scripts").join("python.exe"));
        }
        #[cfg(not(windows))]
        {
            py_candidates.push(repo.join("runtime").join("python").join("bin").join("python3"));
            py_candidates.push(repo.join("backend").join(".venv").join("bin").join("python"));
        }
    }
    let python_exe = py_candidates
        .into_iter()
        .find(|p| p.is_file())
        .map(|p| p.to_string_lossy().to_string());

    // 2. TinyTeX root & texbin (bundled resources -> data_root/runtime/tinytex -> repo/runtime/tinytex -> FN_TEXBIN)
    let mut tinytex_candidates: Vec<PathBuf> = Vec::new();
    if let Some(res) = resource_dir {
        tinytex_candidates.push(res.join("runtime").join("tinytex"));
    }
    tinytex_candidates.push(data_root.join("runtime").join("tinytex"));
    if let Some(repo) = &repo_root {
        tinytex_candidates.push(repo.join("runtime").join("tinytex"));
    }

    let mut tinytex_root: Option<String> = None;
    let mut texbin_dir: Option<String> = None;
    for root in tinytex_candidates {
        if let Some(bin) = find_texbin_in_tinytex(&root) {
            tinytex_root = Some(root.to_string_lossy().to_string());
            texbin_dir = Some(bin.to_string_lossy().to_string());
            break;
        }
    }
    if texbin_dir.is_none() {
        if let Ok(env_texbin) = std::env::var("FN_TEXBIN") {
            let p = PathBuf::from(env_texbin.trim());
            if has_valid_texbin(&p) {
                texbin_dir = Some(p.to_string_lossy().to_string());
            }
        }
    }

    // 3. Vendor Holograph & Backend directories
    let mut vendor_dir = resource_dir
        .map(|r| r.join("app").join("holograph"))
        .filter(|p| p.is_dir())
        .map(|p| p.to_string_lossy().to_string());
    let mut backend_dir = resource_dir
        .map(|r| r.join("app").join("backend"))
        .filter(|p| p.is_dir())
        .map(|p| p.to_string_lossy().to_string());

    let is_dev = vendor_dir.is_none() || backend_dir.is_none();
    if let Some(repo) = &repo_root {
        if vendor_dir.is_none() && repo.join("vendor").join("holograph").is_dir() {
            vendor_dir = Some(repo.join("vendor").join("holograph").to_string_lossy().to_string());
        }
        if backend_dir.is_none() && repo.join("backend").is_dir() {
            backend_dir = Some(repo.join("backend").to_string_lossy().to_string());
        }
    }

    // 4. Optional offline preloaded preset archive (-IncludePresetData build)
    let preload_preset_tar = resource_dir
        .map(|r| r.join("preload").join("holograph-data-v1.tar.gz"))
        .filter(|p| p.is_file())
        .map(|p| p.to_string_lossy().to_string());

    let studio_config_file = data_root
        .join("studio-config.json")
        .to_string_lossy()
        .to_string();

    RuntimePaths {
        is_dev,
        python_exe,
        tinytex_root,
        texbin_dir,
        vendor_dir,
        backend_dir,
        preload_preset_tar,
        studio_config_file,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_config_roundtrip() {
        let tmp = std::env::temp_dir().join("holograph_bootstrap_test");
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let cfg_file = tmp.join("bootstrap.json");
        let data_root = tmp.join("Data");
        let cfg = BootstrapConfig::from_data_root(&data_root);
        save_config(&cfg_file, &cfg).unwrap();

        let loaded: BootstrapConfig =
            serde_json::from_str(&fs::read_to_string(&cfg_file).unwrap()).unwrap();
        assert_eq!(loaded.version, 1);
        assert_eq!(loaded.data_root, cfg.data_root);
        assert_eq!(loaded.paths.cache_dir, cfg.paths.cache_dir);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_validate_new_data_root() {
        let cur = Path::new("E:\\HolographData");
        assert!(validate_new_data_root(cur, Path::new("")).is_err());
        assert!(validate_new_data_root(cur, Path::new("E:\\HolographData\\sub")).is_err());
        assert!(validate_new_data_root(cur, Path::new("D:\\HolographData")).is_ok());
    }

    #[test]
    fn test_has_valid_texbin_requires_both_binaries() {
        let tmp = std::env::temp_dir().join("holograph_texbin_test");
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();

        #[cfg(windows)]
        let (x, k) = ("xelatex.exe", "kpsewhich.exe");
        #[cfg(not(windows))]
        let (x, k) = ("xelatex", "kpsewhich");

        assert!(!has_valid_texbin(&tmp));
        fs::write(tmp.join(x), b"").unwrap();
        assert!(!has_valid_texbin(&tmp));
        fs::write(tmp.join(k), b"").unwrap();
        assert!(has_valid_texbin(&tmp));

        let _ = fs::remove_dir_all(&tmp);
    }
}
