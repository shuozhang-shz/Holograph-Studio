use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};

/// Marker file created by one-click runtime installer inside `<data_root>/runtime/{python,tinytex}`
/// so a user-repaired runtime takes precedence over a potentially damaged read-only install dir.
pub const USER_INSTALLED_MARKER: &str = ".holograph-user-installed";

/// Strips Windows extended-length verbatim path prefixes (`\\?\` and `\\?\UNC\`) that Tauri's
/// `app.path().resource_dir()` returns on Windows.
///
/// TeX Live's `kpathsea` (`kpsewhich.exe` / `xelatex.exe`) converts `\\?\` to `//?/` and fails
/// to locate `texmf.cnf`, packages, and OpenType fonts; Python `PYTHONPATH` / `subprocess` and
/// `cmd.exe` also misbehave with `\\?\` prefixes.
pub fn normalize_host_path_str(raw: &str) -> String {
    let trimmed = raw.trim();
    if let Some(rest) = trimmed
        .strip_prefix(r"\\?\UNC\")
        .or_else(|| trimmed.strip_prefix(r"\\?\unc\"))
    {
        return format!(r"\\{rest}");
    }
    if let Some(rest) = trimmed.strip_prefix(r"\\?\") {
        return rest.to_string();
    }
    if let Some(rest) = trimmed.strip_prefix("//?/") {
        return rest.to_string();
    }
    trimmed.to_string()
}

pub fn normalize_host_path(path: &Path) -> PathBuf {
    PathBuf::from(normalize_host_path_str(&path.to_string_lossy()))
}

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
    pub resource_dir: Option<String>,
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
        let clean_root = normalize_host_path(data_root);
        let root_str = clean_root.to_string_lossy().to_string();
        Self {
            version: 1,
            data_root: root_str,
            paths: BootstrapPaths {
                models_dir: clean_root.join("models").to_string_lossy().to_string(),
                cache_dir: clean_root.join("cache").to_string_lossy().to_string(),
                output_dir: clean_root.join("output").to_string_lossy().to_string(),
                ml_ext_dir: clean_root.join("ml-ext").to_string_lossy().to_string(),
            },
        }
    }

    pub fn sanitized(mut self) -> Self {
        self.data_root = normalize_host_path_str(&self.data_root);
        self.paths.models_dir = normalize_host_path_str(&self.paths.models_dir);
        self.paths.cache_dir = normalize_host_path_str(&self.paths.cache_dir);
        self.paths.output_dir = normalize_host_path_str(&self.paths.output_dir);
        self.paths.ml_ext_dir = normalize_host_path_str(&self.paths.ml_ext_dir);
        self
    }

    pub fn ensure_directories(&self) -> Result<(), String> {
        let root = Path::new(&self.data_root);
        let dirs = [
            root.to_path_buf(),
            PathBuf::from(&self.paths.models_dir),
            PathBuf::from(&self.paths.cache_dir),
            PathBuf::from(&self.paths.output_dir),
            PathBuf::from(&self.paths.ml_ext_dir),
            root.join("runtime"),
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
    let clean_root = normalize_host_path(root);
    #[cfg(windows)]
    let candidates = [
        clean_root.join("bin").join("windows"),
        clean_root.join("bin").join("win32"),
    ];
    #[cfg(target_os = "macos")]
    let candidates = [
        clean_root.join("bin").join("universal-darwin"),
        clean_root.join("bin").join("x86_64-darwin"),
        clean_root.join("bin").join("arm64-darwin"),
    ];
    #[cfg(all(unix, not(target_os = "macos")))]
    let candidates = [
        clean_root.join("bin").join("x86_64-linux"),
        clean_root.join("bin").join("aarch64-linux"),
    ];

    for cand in candidates {
        if has_valid_texbin(&cand) {
            return Some(cand);
        }
    }
    if let Ok(entries) = fs::read_dir(clean_root.join("bin")) {
        for entry in entries.flatten() {
            let p = normalize_host_path(&entry.path());
            if p.is_dir() && has_valid_texbin(&p) {
                return Some(p);
            }
        }
    }
    None
}

/// Detects the development workspace root (directory containing both `vendor/holograph` and `backend`).
/// Only probes `CARGO_MANIFEST_DIR` in debug builds so release binaries installed on the build host
/// never accidentally point back into the developer's source tree.
pub fn detect_repo_root() -> Option<PathBuf> {
    let mut seeds: Vec<PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(p) = exe.parent() {
            seeds.push(normalize_host_path(p));
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        seeds.push(normalize_host_path(&cwd));
    }
    #[cfg(debug_assertions)]
    if let Some(manifest_dir) = option_env!("CARGO_MANIFEST_DIR") {
        seeds.push(normalize_host_path(Path::new(manifest_dir)));
    }

    for seed in seeds {
        let mut cur: Option<&Path> = Some(seed.as_path());
        for _ in 0..6 {
            if let Some(dir) = cur {
                if dir.join("vendor").join("holograph").is_dir() && dir.join("backend").is_dir() {
                    return Some(normalize_host_path(dir));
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
        let trimmed = normalize_host_path_str(&env_root);
        if !trimmed.is_empty() {
            return PathBuf::from(trimmed);
        }
    }
    if let Some(repo) = repo_root {
        return normalize_host_path(repo).join("HolographData");
    }
    normalize_host_path(local_data_dir)
        .join("HolographStudio")
        .join("Data")
}

pub fn load_or_init(
    app_config_dir: &Path,
    local_data_dir: &Path,
) -> Result<(BootstrapConfig, PathBuf), String> {
    let clean_config_dir = normalize_host_path(app_config_dir);
    let clean_local_dir = normalize_host_path(local_data_dir);
    fs::create_dir_all(&clean_config_dir)
        .map_err(|e| format!("Failed to create app config dir {}: {e}", clean_config_dir.display()))?;
    let config_file = clean_config_dir.join("bootstrap.json");

    let cfg = if config_file.is_file() {
        let raw = fs::read_to_string(&config_file)
            .map_err(|e| format!("Failed to read {}: {e}", config_file.display()))?;
        match serde_json::from_str::<BootstrapConfig>(&raw) {
            Ok(parsed) if !parsed.data_root.trim().is_empty() => parsed.sanitized(),
            _ => {
                let repo = detect_repo_root();
                let root = default_data_root(&clean_local_dir, repo.as_deref());
                let fresh = BootstrapConfig::from_data_root(&root);
                save_config(&config_file, &fresh)?;
                fresh
            }
        }
    } else {
        let repo = detect_repo_root();
        let root = default_data_root(&clean_local_dir, repo.as_deref());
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
    let s = normalize_host_path_str(&new_root.to_string_lossy());
    if s.trim().is_empty() {
        return Err("Data root path cannot be empty.".to_string());
    }
    let clean_new = PathBuf::from(&s);
    if clean_new.parent().is_none() {
        return Err("Please select a folder rather than a filesystem drive root.".to_string());
    }
    let cur_norm = normalize_host_path_str(&current_root.to_string_lossy()).to_lowercase();
    let new_norm = s.to_lowercase();
    if new_norm != cur_norm
        && (new_norm.starts_with(&format!("{cur_norm}\\"))
            || new_norm.starts_with(&format!("{cur_norm}/")))
    {
        return Err("New data root cannot be nested inside the current data root.".to_string());
    }
    Ok(())
}

fn python_bin_in_root(py_root: &Path) -> PathBuf {
    #[cfg(windows)]
    {
        py_root.join("python.exe")
    }
    #[cfg(not(windows))]
    {
        py_root.join("bin").join("python3")
    }
}

/// Collects normalized candidate resource roots (Tauri `resource_dir`, nested `resources/`,
/// and the executable's directory for Windows NSIS installs).
fn collect_resource_roots(resource_dir: Option<&Path>) -> Vec<PathBuf> {
    let mut roots: Vec<PathBuf> = Vec::new();
    let mut push_unique = |p: PathBuf| {
        let norm = normalize_host_path(&p);
        if norm.is_dir() && !roots.contains(&norm) {
            roots.push(norm);
        }
    };

    if let Some(res) = resource_dir {
        let norm = normalize_host_path(res);
        push_unique(norm.clone());
        push_unique(norm.join("resources"));
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(exe_dir) = exe.parent() {
            let norm = normalize_host_path(exe_dir);
            push_unique(norm.clone());
            push_unique(norm.join("resources"));
        }
    }
    roots
}

/// Resolves bundled (production), user-repaired (`<data_root>/runtime/`), or workspace (dev)
/// runtime binaries and app directories with all Windows `\\?\` prefixes stripped.
pub fn resolve_runtime_paths(cfg: &BootstrapConfig, resource_dir: Option<&Path>) -> RuntimePaths {
    let repo_root = detect_repo_root();
    let data_root = normalize_host_path(Path::new(&cfg.data_root));
    let resource_roots = collect_resource_roots(resource_dir);
    let normalized_resource_dir = resource_dir
        .map(normalize_host_path)
        .or_else(|| resource_roots.first().cloned())
        .map(|p| p.to_string_lossy().to_string());

    // 1. Python executable:
    //    (a) user-repaired override in `<data_root>/runtime/python` (when `.holograph-user-installed` exists)
    //    (b) bundled `<resource_dir>/runtime/python`
    //    (c) fallback `<data_root>/runtime/python` (one-click installed runtime)
    //    (d) dev workspace `runtime/python` -> `backend/.venv`
    let mut py_candidates: Vec<PathBuf> = Vec::new();
    let user_py_root = data_root.join("runtime").join("python");
    if user_py_root.join(USER_INSTALLED_MARKER).is_file() {
        py_candidates.push(python_bin_in_root(&user_py_root));
    }
    for res in &resource_roots {
        py_candidates.push(python_bin_in_root(&res.join("runtime").join("python")));
    }
    py_candidates.push(python_bin_in_root(&user_py_root));
    if let Some(repo) = &repo_root {
        py_candidates.push(python_bin_in_root(&repo.join("runtime").join("python")));
        #[cfg(windows)]
        py_candidates.push(
            repo.join("backend")
                .join(".venv")
                .join("Scripts")
                .join("python.exe"),
        );
        #[cfg(not(windows))]
        py_candidates.push(
            repo.join("backend")
                .join(".venv")
                .join("bin")
                .join("python"),
        );
    }
    let python_exe = py_candidates
        .into_iter()
        .find(|p| p.is_file())
        .map(|p| normalize_host_path(&p).to_string_lossy().to_string());

    // 2. TinyTeX root & texbin:
    //    (a) user-repaired override in `<data_root>/runtime/tinytex` (when `.holograph-user-installed` exists)
    //    (b) bundled `<resource_dir>/runtime/tinytex`
    //    (c) fallback `<data_root>/runtime/tinytex`
    //    (d) dev workspace `runtime/tinytex`
    //    (e) FN_TEXBIN env var
    let mut tinytex_candidates: Vec<PathBuf> = Vec::new();
    let user_tt_root = data_root.join("runtime").join("tinytex");
    if user_tt_root.join(USER_INSTALLED_MARKER).is_file() {
        tinytex_candidates.push(user_tt_root.clone());
    }
    for res in &resource_roots {
        tinytex_candidates.push(res.join("runtime").join("tinytex"));
    }
    tinytex_candidates.push(user_tt_root);
    if let Some(repo) = &repo_root {
        tinytex_candidates.push(repo.join("runtime").join("tinytex"));
    }

    let mut tinytex_root: Option<String> = None;
    let mut texbin_dir: Option<String> = None;
    for root in tinytex_candidates {
        if let Some(bin) = find_texbin_in_tinytex(&root) {
            tinytex_root = Some(normalize_host_path(&root).to_string_lossy().to_string());
            texbin_dir = Some(normalize_host_path(&bin).to_string_lossy().to_string());
            break;
        }
    }
    if texbin_dir.is_none() {
        if let Ok(env_texbin) = std::env::var("FN_TEXBIN") {
            let p = PathBuf::from(normalize_host_path_str(&env_texbin));
            if has_valid_texbin(&p) {
                texbin_dir = Some(p.to_string_lossy().to_string());
            }
        }
    }

    // 3. Vendor Holograph & Backend directories
    let mut vendor_dir = resource_roots
        .iter()
        .map(|r| r.join("app").join("holograph"))
        .find(|p| p.is_dir())
        .map(|p| normalize_host_path(&p).to_string_lossy().to_string());
    let mut backend_dir = resource_roots
        .iter()
        .map(|r| r.join("app").join("backend"))
        .find(|p| p.is_dir())
        .map(|p| normalize_host_path(&p).to_string_lossy().to_string());

    let is_dev = vendor_dir.is_none() || backend_dir.is_none();
    if let Some(repo) = &repo_root {
        if vendor_dir.is_none() && repo.join("vendor").join("holograph").is_dir() {
            vendor_dir = Some(
                normalize_host_path(&repo.join("vendor").join("holograph"))
                    .to_string_lossy()
                    .to_string(),
            );
        }
        if backend_dir.is_none() && repo.join("backend").is_dir() {
            backend_dir = Some(
                normalize_host_path(&repo.join("backend"))
                    .to_string_lossy()
                    .to_string(),
            );
        }
    }

    // 4. Optional offline preloaded preset archive (-IncludePresetData build)
    let preload_preset_tar = resource_roots
        .iter()
        .map(|r| r.join("preload").join("holograph-data-v1.tar.gz"))
        .find(|p| p.is_file())
        .map(|p| normalize_host_path(&p).to_string_lossy().to_string());

    let studio_config_file = data_root
        .join("studio-config.json")
        .to_string_lossy()
        .to_string();

    RuntimePaths {
        is_dev,
        resource_dir: normalized_resource_dir,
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
    fn test_normalize_host_path_strips_windows_verbatim_unc_prefixes() {
        assert_eq!(
            normalize_host_path_str(r"\\?\E:\Holograph Studio\runtime\tinytex"),
            r"E:\Holograph Studio\runtime\tinytex"
        );
        assert_eq!(
            normalize_host_path_str(r"\\?\UNC\server\share\Holograph Studio"),
            r"\\server\share\Holograph Studio"
        );
        assert_eq!(
            normalize_host_path_str("//?/C:/Program Files/Holograph Studio"),
            "C:/Program Files/Holograph Studio"
        );
        assert_eq!(
            normalize_host_path_str("/Applications/Holograph Studio.app/Contents/Resources"),
            "/Applications/Holograph Studio.app/Contents/Resources"
        );
    }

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

    #[test]
    fn test_resolve_runtime_paths_discovers_data_root_fallback_and_strips_unc() {
        let tmp = std::env::temp_dir().join("holograph_runtime_fallback_test");
        let _ = fs::remove_dir_all(&tmp);
        let res_dir = tmp.join("Install Dir With Spaces");
        let data_root = tmp.join("UserData");
        fs::create_dir_all(res_dir.join("app").join("holograph")).unwrap();
        fs::create_dir_all(res_dir.join("app").join("backend")).unwrap();

        // Put Python & TinyTeX ONLY in <data_root>/runtime/{python,tinytex}
        let user_py = python_bin_in_root(&data_root.join("runtime").join("python"));
        fs::create_dir_all(user_py.parent().unwrap()).unwrap();
        fs::write(&user_py, b"").unwrap();

        #[cfg(windows)]
        let tt_bin = data_root.join("runtime").join("tinytex").join("bin").join("windows");
        #[cfg(target_os = "macos")]
        let tt_bin = data_root.join("runtime").join("tinytex").join("bin").join("universal-darwin");
        #[cfg(all(unix, not(target_os = "macos")))]
        let tt_bin = data_root.join("runtime").join("tinytex").join("bin").join("x86_64-linux");

        fs::create_dir_all(&tt_bin).unwrap();
        #[cfg(windows)]
        {
            fs::write(tt_bin.join("xelatex.exe"), b"").unwrap();
            fs::write(tt_bin.join("kpsewhich.exe"), b"").unwrap();
        }
        #[cfg(not(windows))]
        {
            fs::write(tt_bin.join("xelatex"), b"").unwrap();
            fs::write(tt_bin.join("kpsewhich"), b"").unwrap();
        }

        let cfg = BootstrapConfig::from_data_root(&data_root);
        let unc_res = PathBuf::from(format!(r"\\?\{}", res_dir.display()));
        let rt = resolve_runtime_paths(&cfg, Some(&unc_res));

        assert!(!rt.is_dev);
        assert_eq!(rt.python_exe.as_deref(), Some(user_py.to_string_lossy().as_ref()));
        assert_eq!(rt.texbin_dir.as_deref(), Some(tt_bin.to_string_lossy().as_ref()));
        assert!(!rt.resource_dir.as_deref().unwrap_or("").starts_with(r"\\?\"));
        assert!(!rt.vendor_dir.as_deref().unwrap_or("").starts_with(r"\\?\"));
        assert!(!rt.backend_dir.as_deref().unwrap_or("").starts_with(r"\\?\"));

        let _ = fs::remove_dir_all(&tmp);
    }
}
