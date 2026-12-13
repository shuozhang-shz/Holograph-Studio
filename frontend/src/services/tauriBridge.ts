import type { RuntimeInstallProgressEvent, SidecarDiagnostics } from '../types/holograph';

export interface SidecarConnectionInfo {
  port: number;
  token: string;
  baseUrl: string;
  pid?: number;
  status?: string;
  running?: boolean;
  apiVersion?: string;
  lastError?: string | null;
  recentLogs?: string[];
}

export interface BootstrapConfig {
  version: number;
  dataRoot: string;
  paths?: {
    modelsDir?: string;
    cacheDir?: string;
    outputDir?: string;
    mlExtDir?: string;
  };
}

export interface FileFilterSpec {
  name: string;
  extensions: string[];
}

export interface PickFilesOptions {
  title?: string;
  multiple?: boolean;
  filters?: FileFilterSpec[];
}

export interface SaveFileOptions {
  title?: string;
  defaultDir?: string;
  defaultName?: string;
  filters?: FileFilterSpec[];
}

export interface PlatformInfo {
  os: 'windows' | 'macos' | 'linux';
  arch: string;
  isTauri: boolean;
}

type InvokeFn = <T>(cmd: string, args?: Record<string, unknown>) => Promise<T>;

declare global {
  interface Window {
    __TAURI_INTERNALS__?: {
      invoke?: InvokeFn;
    };
  }
}

export function isTauriRuntime(): boolean {
  return typeof window !== 'undefined' && typeof window.__TAURI_INTERNALS__ !== 'undefined';
}

async function callTauriInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  if (typeof window !== 'undefined' && typeof window.__TAURI_INTERNALS__?.invoke === 'function') {
    return window.__TAURI_INTERNALS__.invoke<T>(cmd, args);
  }
  const core = await import('@tauri-apps/api/core');
  return core.invoke<T>(cmd, args);
}

export function normalizeSidecarInfo(
  raw: Record<string, unknown> | null | undefined,
): SidecarConnectionInfo | null {
  if (!raw || typeof raw !== 'object') return null;
  const port = Number(raw.port ?? 0);
  if (!Number.isFinite(port) || port <= 0) return null;
  const token = String(raw.token ?? '');
  const baseUrlRaw = raw.baseUrl ?? raw.base_url;
  const baseUrl =
    typeof baseUrlRaw === 'string' && baseUrlRaw.length > 0
      ? baseUrlRaw.replace(/\/$/, '')
      : `http://127.0.0.1:${port}/api/v1`;
  const normalizedBase = baseUrl.endsWith('/api/v1') ? baseUrl : `${baseUrl}/api/v1`;
  const status = raw.status !== undefined ? String(raw.status) : undefined;
  return {
    port,
    token,
    baseUrl: normalizedBase,
    pid: raw.pid !== undefined && raw.pid !== null ? Number(raw.pid) : undefined,
    status,
    running: raw.running !== undefined ? Boolean(raw.running) : status === 'running' || port > 0,
    apiVersion: raw.apiVersion !== undefined ? String(raw.apiVersion) : 'v1',
    lastError: raw.lastError !== undefined ? (raw.lastError ? String(raw.lastError) : null) : null,
    recentLogs: Array.isArray(raw.recentLogs) ? raw.recentLogs.map(String) : undefined,
  };
}

export function normalizeSidecarDiagnostics(
  raw: Record<string, unknown> | null | undefined,
): SidecarDiagnostics | null {
  if (!raw || typeof raw !== 'object') return null;
  const stderrRaw = raw.lastStderr ?? raw.last_stderr ?? raw.recentLogs ?? raw.recent_logs;
  return {
    status: String(raw.status ?? 'unknown'),
    port: raw.port !== undefined && raw.port !== null ? Number(raw.port) : null,
    error: (raw.error ?? raw.lastError ?? raw.last_error) ? String(raw.error ?? raw.lastError ?? raw.last_error) : null,
    lastStderr: Array.isArray(stderrRaw) ? stderrRaw.map(String) : [],
    pythonPath: (raw.pythonPath ?? raw.python_path) ? String(raw.pythonPath ?? raw.python_path) : null,
    texBin: (raw.texBin ?? raw.tex_bin) ? String(raw.texBin ?? raw.tex_bin) : null,
    resourceDir: (raw.resourceDir ?? raw.resource_dir) ? String(raw.resourceDir ?? raw.resource_dir) : null,
    dataRoot: (raw.dataRoot ?? raw.data_root) ? String(raw.dataRoot ?? raw.data_root) : null,
    pythonPresent: Boolean(raw.pythonPresent ?? raw.python_present),
    tinytexPresent: Boolean(raw.tinytexPresent ?? raw.tinytex_present),
  };
}

function unwrapBootstrapConfig(raw: Record<string, unknown> | null | undefined): BootstrapConfig | null {
  if (!raw || typeof raw !== 'object') return null;
  const cfg = (raw.config as Record<string, unknown> | undefined) ?? raw;
  const dataRoot = String(cfg.dataRoot ?? cfg.data_root ?? '');
  if (!dataRoot) return null;
  const rawPaths = (cfg.paths as Record<string, string> | undefined) ?? undefined;
  return {
    version: Number(cfg.version ?? 1),
    dataRoot,
    paths: rawPaths
      ? {
          modelsDir: rawPaths.modelsDir ?? rawPaths.models_dir,
          cacheDir: rawPaths.cacheDir ?? rawPaths.cache_dir,
          outputDir: rawPaths.outputDir ?? rawPaths.output_dir,
          mlExtDir: rawPaths.mlExtDir ?? rawPaths.ml_ext_dir,
        }
      : undefined,
  };
}

export class TauriBridge {
  isDesktopRuntime(): boolean {
    return isTauriRuntime();
  }

  async getSidecarInfo(): Promise<SidecarConnectionInfo | null> {
    if (!this.isDesktopRuntime()) return null;
    try {
      const raw = await callTauriInvoke<Record<string, unknown>>('get_sidecar_info');
      return normalizeSidecarInfo(raw);
    } catch {
      return null;
    }
  }

  async restartSidecar(): Promise<SidecarConnectionInfo | null> {
    if (!this.isDesktopRuntime()) return null;
    const raw = await callTauriInvoke<Record<string, unknown>>('restart_sidecar');
    return normalizeSidecarInfo(raw);
  }

  async getSidecarRawStatus(): Promise<{ status: string; info: SidecarConnectionInfo | null; lastError: string | null }> {
    if (!this.isDesktopRuntime()) {
      return { status: 'offline_browser', info: null, lastError: null };
    }
    try {
      const raw = await callTauriInvoke<Record<string, unknown>>('get_sidecar_info');
      const status = String(raw?.status ?? 'starting');
      const lastError = raw?.lastError ? String(raw.lastError) : raw?.last_error ? String(raw.last_error) : null;
      return { status, info: normalizeSidecarInfo(raw), lastError };
    } catch (err) {
      return { status: 'error', info: null, lastError: err instanceof Error ? err.message : String(err) };
    }
  }

  async getSidecarDiagnostics(): Promise<SidecarDiagnostics | null> {
    if (!this.isDesktopRuntime()) return null;
    try {
      const raw = await callTauriInvoke<Record<string, unknown>>('get_sidecar_diagnostics');
      return normalizeSidecarDiagnostics(raw);
    } catch {
      return null;
    }
  }

  async installPythonRuntime(mirror?: string, pipIndexUrl?: string): Promise<SidecarConnectionInfo | null> {
    if (!this.isDesktopRuntime()) {
      throw new Error('install_python_runtime requires the Tauri desktop shell');
    }
    const raw = await callTauriInvoke<Record<string, unknown>>('install_python_runtime', {
      mirror: mirror ?? null,
      pipIndexUrl: pipIndexUrl ?? null,
    });
    const nested = (raw?.sidecar as Record<string, unknown> | undefined) ?? raw;
    return normalizeSidecarInfo(nested);
  }

  async installTinytexRuntime(
    mirror?: string,
  ): Promise<{ texBin?: string | null; sidecar?: SidecarConnectionInfo | null }> {
    if (!this.isDesktopRuntime()) {
      throw new Error('install_tinytex_runtime requires the Tauri desktop shell');
    }
    const raw = await callTauriInvoke<Record<string, unknown>>('install_tinytex_runtime', {
      mirror: mirror ?? null,
    });
    const diag = normalizeSidecarDiagnostics(raw?.diagnostics as Record<string, unknown> | undefined);
    const sidecar = normalizeSidecarInfo(raw?.sidecar as Record<string, unknown> | undefined);
    return {
      texBin:
        diag?.texBin ??
        (raw?.texBin ?? raw?.tex_bin ?? raw?.installDir ? String(raw?.texBin ?? raw?.tex_bin ?? raw?.installDir) : null),
      sidecar,
    };
  }

  async onRuntimeInstallProgress(
    handler: (evt: RuntimeInstallProgressEvent) => void,
  ): Promise<() => void> {
    if (!this.isDesktopRuntime()) return () => {};
    try {
      const eventApi = await import('@tauri-apps/api/event');
      const unlisten = await eventApi.listen<Record<string, unknown>>('runtime:install-progress', (evt) => {
        const p = evt.payload ?? {};
        const comp = String(p.component ?? 'python') === 'tinytex' ? 'tinytex' : 'python';
        handler({
          component: comp,
          stage: String(p.stage ?? ''),
          percent: Number(p.percent ?? 0),
          message: String(p.message ?? ''),
          done: Boolean(p.done),
          error: p.error ? String(p.error) : null,
        });
      });
      return unlisten;
    } catch {
      return () => {};
    }
  }

  async onSidecarStatus(
    handler: (info: SidecarConnectionInfo | null, status: string, lastError?: string | null) => void,
  ): Promise<() => void> {
    if (!this.isDesktopRuntime()) {
      return () => {};
    }
    try {
      const eventApi = await import('@tauri-apps/api/event');
      const unlisten = await eventApi.listen<Record<string, unknown>>('sidecar:status', (evt) => {
        const payload = evt.payload ?? {};
        const status = String(payload.status ?? 'unknown');
        const lastError = payload.lastError ? String(payload.lastError) : payload.last_error ? String(payload.last_error) : null;
        handler(normalizeSidecarInfo(payload), status, lastError);
      });
      return unlisten;
    } catch {
      return () => {};
    }
  }

  async getBootstrapConfig(): Promise<BootstrapConfig | null> {
    if (!this.isDesktopRuntime()) return null;
    try {
      const raw = await callTauriInvoke<Record<string, unknown>>('get_bootstrap_config');
      return unwrapBootstrapConfig(raw);
    } catch {
      return null;
    }
  }

  async setDataRoot(dataRoot: string): Promise<BootstrapConfig | null> {
    if (!this.isDesktopRuntime()) {
      return { version: 1, dataRoot };
    }
    const raw = await callTauriInvoke<Record<string, unknown>>('set_data_root', {
      dataRoot,
    });
    return unwrapBootstrapConfig(raw) ?? { version: 1, dataRoot };
  }

  async pickDirectory(defaultPath?: string): Promise<string | null> {
    if (!this.isDesktopRuntime()) return null;
    try {
      const res = await callTauriInvoke<string | null>('pick_directory', {
        defaultPath: defaultPath ?? null,
      });
      return res ?? null;
    } catch {
      return null;
    }
  }

  async pickFiles(options?: PickFilesOptions): Promise<string[] | null> {
    if (!this.isDesktopRuntime()) return null;
    try {
      const res = await callTauriInvoke<string[] | null>('pick_files', {
        title: options?.title ?? null,
        multiple: options?.multiple ?? false,
        filters: options?.filters ?? null,
      });
      return Array.isArray(res) ? res : null;
    } catch {
      return null;
    }
  }

  async saveFileDialog(options?: SaveFileOptions): Promise<string | null> {
    if (!this.isDesktopRuntime()) return null;
    try {
      const res = await callTauriInvoke<string | null>('save_file_dialog', {
        title: options?.title ?? null,
        defaultDir: options?.defaultDir ?? null,
        defaultName: options?.defaultName ?? null,
        filters: options?.filters ?? null,
      });
      return res ?? null;
    } catch {
      return null;
    }
  }

  async openPathInOs(path: string, reveal = true): Promise<boolean> {
    if (!this.isDesktopRuntime()) return false;
    try {
      await callTauriInvoke<void>('open_path_in_os', { path, reveal });
      return true;
    } catch {
      return false;
    }
  }

  async getPlatformInfo(): Promise<PlatformInfo> {
    if (this.isDesktopRuntime()) {
      try {
        const raw = await callTauriInvoke<Record<string, unknown>>('get_platform_info');
        const osStr = String(raw?.os ?? raw?.platform ?? 'windows').toLowerCase();
        const os: PlatformInfo['os'] =
          osStr.includes('mac') || osStr.includes('darwin')
            ? 'macos'
            : osStr.includes('linux')
              ? 'linux'
              : 'windows';
        return {
          os,
          arch: String(raw?.arch ?? 'x86_64'),
          isTauri: true,
        };
      } catch {
        // fall through to browser heuristic
      }
    }
    const navPlatform = typeof navigator !== 'undefined' ? navigator.platform : 'Win32';
    const os: PlatformInfo['os'] = /Mac/i.test(navPlatform)
      ? 'macos'
      : /Linux/i.test(navPlatform)
        ? 'linux'
        : 'windows';
    return { os, arch: 'unknown', isTauri: false };
  }
}

export const tauriBridge = new TauriBridge();
