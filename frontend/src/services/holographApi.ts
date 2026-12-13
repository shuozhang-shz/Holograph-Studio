import {
  COURSE_TEMPLATES,
  PAPER_TEMPLATES,
  PEN_TYPES,
  PRESET_HANDS,
  type CourseTemplate,
} from '../data/catalog';
import type {
  EditorDiagnostic,
  ExportFormat,
  HeaderAnchors,
  HeaderBox,
  LookMode,
  MirrorPreset,
  PaperTemplate,
  PersonalHandProfile,
  ProfileBuildMode,
  RenderedPage,
  RenderOptions,
  RuntimeHealth,
  SheetKind,
  SidecarDiagnostics,
  StorageDirectories,
} from '../types/holograph';
import { streamAuthenticatedSse } from './sseParser';
import { tauriBridge, type SidecarConnectionInfo, type TauriBridge } from './tauriBridge';

declare global {
  interface Window {
    __HOLOGRAPH_SIDECAR__?: {
      baseUrl: string;
      token?: string;
    };
  }
}

export interface RenderRequestPayload {
  title: string;
  format: 'md' | 'tex' | 'txt';
  content: string;
  options: RenderOptions;
}

export interface RenderCallbacks {
  signal?: AbortSignal;
  onJobStart?: (jobId: string) => void;
  onProgress?: (percent: number, stageLabel: string) => void;
  onLog?: (line: string) => void;
}

export interface RenderResponsePayload {
  jobId: string;
  mode: 'live' | 'simulation';
  pages: RenderedPage[];
  durationSec: number;
  warnings: string[];
  diagnostics: EditorDiagnostic[];
  outputFiles: string[];
  headerBox?: HeaderBox | null;
  headerAnchors?: HeaderAnchors | null;
}

export interface ExportRenderedResult {
  files: string[];
  savedDir: string;
  primaryPath: string;
  simulated: boolean;
}

export interface ProfileBuildRequest {
  name: string;
  sourceType: 'pdfs' | 'sheet_paper' | 'sheet_digital';
  mode: ProfileBuildMode;
  sheetKind?: SheetKind;
  inputPaths: string[];
  fileNames: string[];
  force?: boolean;
}

export interface JobProgressCallbacks {
  signal?: AbortSignal;
  onJobStart?: (jobId: string) => void;
  onProgress?: (stageIndex: number, progress: number, logLine: string, stageLabel?: string) => void;
}

export interface AssetJobCallbacks {
  signal?: AbortSignal;
  onJobStart?: (jobId: string) => void;
  onProgress?: (progress: number, stageLabel: string, mbPerSec?: number) => void;
  onLog?: (line: string) => void;
}

export class SidecarApiError extends Error {
  code: string;
  hint?: string;
  status: number;

  constructor(status: number, code: string, message: string, hint?: string) {
    super(message);
    this.name = 'SidecarApiError';
    this.status = status;
    this.code = code;
    this.hint = hint;
  }
}

const DEFAULT_OFFLINE_HEALTH: RuntimeHealth = {
  connection: 'offline',
  endpoint: '',
  platform: typeof navigator !== 'undefined' && /Mac/i.test(navigator.platform) ? 'macos' : 'windows',
  gpu: {
    available: false,
    name: '',
    vramGb: 0,
  },
  sidecar: {
    installed: false,
    healthy: false,
    version: 'Python 3.12',
    path: '',
    detailZh: '未检测到运行中的本地 Sidecar 服务，请点击“立即启动”或“一键下载安装 / 修复引擎”。',
    detailEn: 'Local Python sidecar is not running. Click Start Engine or One-Click Install / Repair.',
  },
  xelatex: {
    installed: false,
    healthy: false,
    version: 'TinyTeX XeLaTeX',
    pandocVersion: 'Pandoc 3.x',
    path: '',
    packagesVerified: ['amsmath', 'ctex', 'unicode-math', 'tikz', 'circuitikz', 'pgfplots', 'mhchem', 'siunitx'],
    detailZh: '未检测到可用的 XeLaTeX / TinyTeX，可一键下载安装。',
    detailEn: 'XeLaTeX / TinyTeX not detected yet. Use One-Click Install.',
  },
  presetPack: {
    installed: false,
    healthy: false,
    version: 'data-v1 (holograph-data-v1.tar.gz)',
    path: '',
    sizeMb: 202,
    presetsInstalled: 0,
    presetsTotal: 15,
    sha256Verified: false,
    detailZh: '15 套预设字迹与 MathWriting 数学符号字形包（约 202 MB，CC BY-NC-SA 4.0）。',
    detailEn: '15 preset hands & MathWriting symbols (~202 MB, CC BY-NC-SA 4.0).',
  },
  mlPack: {
    installed: false,
    healthy: false,
    version: 'PyTorch CUDA + SDT + holograph-models-v1',
    path: '',
    sizeMb: 3500,
    torchInstalled: false,
    torchCudaReady: false,
    sdtWeightsReady: false,
    recognisersReady: false,
    modelsInstalled: false,
    ready: false,
    missingPackages: [],
    missingCheckpoints: [],
    detailZh: '仅“我的字迹”本地建档与 SDT 微调需要；使用预设字迹渲染无需安装。',
    detailEn: 'Only needed for building personal hands locally; preset rendering runs on CPU.',
  },
};

export function createStartingHealth(diag?: SidecarDiagnostics | null): RuntimeHealth {
  return {
    ...DEFAULT_OFFLINE_HEALTH,
    connection: 'starting',
    endpoint: '',
    sidecar: {
      installed: diag ? diag.pythonPresent : true,
      healthy: false,
      version: 'Python 3.12',
      path: diag?.pythonPath ?? '',
      detailZh: '正在启动本地 Python 引擎（首次冷启动可能需 10–30 秒，请稍候）…',
      detailEn: 'Starting local Python sidecar engine (first launch may take 10–30s)…',
    },
    xelatex: {
      ...DEFAULT_OFFLINE_HEALTH.xelatex,
      installed: Boolean(diag?.tinytexPresent),
      path: diag?.texBin ?? '',
      detailZh: diag?.tinytexPresent
        ? '已发现内置 TinyTeX，等待引擎启动后校验宏包…'
        : '等待本地引擎启动后检测内置 TinyTeX…',
      detailEn: diag?.tinytexPresent
        ? 'Bundled TinyTeX detected; verifying once engine boots…'
        : 'Waiting for engine startup to verify TinyTeX…',
    },
  };
}

export interface HolographApiClientOptions {
  baseUrl?: string;
  token?: string;
  fetchImpl?: typeof fetch;
  bridge?: TauriBridge;
}

export class HolographApiClient {
  private baseUrl: string;
  private token?: string;
  private fetchImpl: typeof fetch;
  private bridge: TauriBridge;
  private connectionResolved = false;

  constructor(opts?: HolographApiClientOptions) {
    const injected = typeof window !== 'undefined' ? window.__HOLOGRAPH_SIDECAR__ : undefined;
    const envUrl =
      typeof import.meta !== 'undefined' && import.meta.env
        ? (import.meta.env.VITE_SIDECAR_URL as string | undefined)
        : undefined;
    const envToken =
      typeof import.meta !== 'undefined' && import.meta.env
        ? (import.meta.env.VITE_SIDECAR_TOKEN as string | undefined)
        : undefined;

    this.baseUrl = (opts?.baseUrl || injected?.baseUrl || envUrl || 'http://127.0.0.1:8765/api/v1').replace(/\/$/, '');
    this.token = opts?.token ?? injected?.token ?? envToken;
    this.fetchImpl = opts?.fetchImpl ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
    this.bridge = opts?.bridge ?? tauriBridge;
  }

  getConnectionInfo(): { baseUrl: string; hasToken: boolean } {
    return { baseUrl: this.baseUrl, hasToken: Boolean(this.token) };
  }

  applySidecarInfo(info: SidecarConnectionInfo | null) {
    if (!info) return;
    this.baseUrl = info.baseUrl.replace(/\/$/, '');
    if (info.token) {
      this.token = info.token;
    }
    this.connectionResolved = true;
  }

  async ensureConnection(forceRefresh = false): Promise<void> {
    if (this.connectionResolved && !forceRefresh) return;
    const info = await this.bridge.getSidecarInfo();
    if (info) {
      this.applySidecarInfo(info);
    } else if (!this.bridge.isDesktopRuntime()) {
      // Only latch in browser mode; in Tauri desktop mode the sidecar may still be starting
      this.connectionResolved = true;
    }
  }

  async restartSidecar(): Promise<SidecarConnectionInfo | null> {
    const info = await this.bridge.restartSidecar();
    if (info) {
      this.applySidecarInfo(info);
    } else {
      this.connectionResolved = false;
    }
    return info;
  }

  private authHeaders(includeJson = true): Record<string, string> {
    const h: Record<string, string> = {};
    if (includeJson) {
      h['Content-Type'] = 'application/json';
    }
    if (this.token) {
      h['Authorization'] = `Bearer ${this.token}`;
      h['X-Holograph-Token'] = this.token;
    }
    return h;
  }

  private resolveUrl(pathOrUrl: string): string {
    if (/^https?:\/\//i.test(pathOrUrl)) {
      return pathOrUrl;
    }
    if (pathOrUrl.startsWith('/api/')) {
      const origin = new URL(this.baseUrl).origin;
      return `${origin}${pathOrUrl}`;
    }
    const clean = pathOrUrl.startsWith('/') ? pathOrUrl : `/${pathOrUrl}`;
    return `${this.baseUrl}${clean}`;
  }

  private async requestJson<T>(
    path: string,
    init?: RequestInit,
    timeoutMs = 6000,
  ): Promise<T> {
    await this.ensureConnection();
    const controller = new AbortController();
    const externalSignal = init?.signal;
    const onExternalAbort = () => controller.abort();
    externalSignal?.addEventListener('abort', onExternalAbort, { once: true });
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    try {
      const isFormData = typeof FormData !== 'undefined' && init?.body instanceof FormData;
      const res = await this.fetchImpl(this.resolveUrl(path), {
        ...init,
        headers: {
          ...this.authHeaders(!isFormData),
          ...(init?.headers ?? {}),
        },
        signal: controller.signal,
      });

      if (!res.ok) {
        let code = `HTTP_${res.status}`;
        let msg = res.statusText || `HTTP ${res.status}`;
        let hint: string | undefined;
        try {
          const errJson = (await res.json()) as {
            error?: { code?: string; message?: string; hint?: string };
            detail?: string;
          };
          if (errJson.error) {
            code = errJson.error.code ?? code;
            msg = errJson.error.message ?? msg;
            hint = errJson.error.hint;
          } else if (errJson.detail) {
            msg = errJson.detail;
          }
        } catch {
          const text = await res.text().catch(() => '');
          if (text) msg = text;
        }
        throw new SidecarApiError(res.status, code, msg, hint);
      }

      return (await res.json()) as T;
    } finally {
      clearTimeout(timer);
      externalSignal?.removeEventListener('abort', onExternalAbort);
    }
  }

  /**
   * Fetches protected sidecar images/PDFs with Bearer auth and returns an object Blob URL.
   * Guarantees WebView2/WKWebView never use unauthenticated <img> URLs or PDF iframes.
   */
  async fetchBlobUrl(pathOrUrl: string, signal?: AbortSignal): Promise<{ url: string; mimeType: string }> {
    await this.ensureConnection();
    const res = await this.fetchImpl(this.resolveUrl(pathOrUrl), {
      method: 'GET',
      headers: this.authHeaders(false),
      signal,
    });
    if (!res.ok) {
      throw new SidecarApiError(res.status, 'ARTIFACT_FETCH_FAILED', `Failed to load artifact (${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    return { url, mimeType: blob.type || res.headers.get('content-type') || 'application/octet-stream' };
  }

  /**
   * Streams a backend job over authenticated SSE (/api/v1/jobs/{jobId}/events).
   */
  private async awaitJobSse<TResult>(
    jobId: string,
    eventsUrl: string | undefined,
    handlers: {
      signal?: AbortSignal;
      onProgress?: (data: Record<string, unknown>) => void;
      onLog?: (line: string) => void;
    },
  ): Promise<{ result: TResult; warnings: string[] }> {
    await this.ensureConnection();
    const url = this.resolveUrl(eventsUrl || `/jobs/${encodeURIComponent(jobId)}/events`);

    let finalResult: TResult | null = null;
    let finalWarnings: string[] = [];
    let failedError: SidecarApiError | null = null;
    let cancelled = false;

    await streamAuthenticatedSse({
      url,
      headers: this.authHeaders(false),
      signal: handlers.signal,
      fetchImpl: this.fetchImpl,
      onEvent: (msg, parsed) => {
        const obj = (parsed && typeof parsed === 'object' ? parsed : {}) as Record<string, unknown>;
        if (msg.event === 'progress') {
          handlers.onProgress?.(obj);
        } else if (msg.event === 'log') {
          const line = String(obj.line ?? msg.data ?? '').trim();
          if (line) handlers.onLog?.(line);
        } else if (msg.event === 'completed') {
          finalResult = (obj.result ?? obj) as TResult;
          if (Array.isArray(obj.warnings)) {
            finalWarnings = obj.warnings.map(String);
          }
        } else if (msg.event === 'failed') {
          const errObj = (obj.error as Record<string, unknown> | undefined) ?? obj;
          failedError = new SidecarApiError(
            500,
            String(errObj.code ?? 'JOB_FAILED'),
            String(errObj.message ?? 'Job execution failed'),
            errObj.hint ? String(errObj.hint) : undefined,
          );
        } else if (msg.event === 'cancelled') {
          cancelled = true;
        }
      },
    });

    if (cancelled) {
      throw new SidecarApiError(499, 'JOB_CANCELLED', 'Job cancelled');
    }
    if (failedError) {
      throw failedError;
    }
    if (finalResult !== null) {
      return { result: finalResult, warnings: finalWarnings };
    }

    // Fallback: query final job state once if stream closed right before terminal event
    const status = await this.requestJson<Record<string, unknown>>(`/jobs/${encodeURIComponent(jobId)}`, {
      method: 'GET',
      signal: handlers.signal,
    });
    if (status.status === 'failed') {
      const errObj = (status.error as Record<string, unknown> | undefined) ?? {};
      throw new SidecarApiError(
        500,
        String(errObj.code ?? 'JOB_FAILED'),
        String(errObj.message ?? 'Job failed'),
        errObj.hint ? String(errObj.hint) : undefined,
      );
    }
    if (status.status === 'cancelled') {
      throw new SidecarApiError(499, 'JOB_CANCELLED', 'Job cancelled');
    }
    return {
      result: (status.result ?? status) as TResult,
      warnings: Array.isArray(status.warnings) ? status.warnings.map(String) : [],
    };
  }

  async cancelJob(jobId: string): Promise<boolean> {
    try {
      await this.requestJson(`/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' }, 3000);
      return true;
    } catch {
      return false;
    }
  }

  async checkHealth(fresh = false): Promise<RuntimeHealth> {
    if (this.bridge.isDesktopRuntime()) {
      const rawStatus = await this.bridge.getSidecarRawStatus();
      if (!rawStatus.info) {
        const diag = await this.bridge.getSidecarDiagnostics();
        if (rawStatus.status === 'starting') {
          return createStartingHealth(diag);
        }
        return {
          ...DEFAULT_OFFLINE_HEALTH,
          connection: 'offline',
          endpoint: '',
          sidecar: {
            ...DEFAULT_OFFLINE_HEALTH.sidecar,
            installed: Boolean(diag?.pythonPresent),
            path: diag?.pythonPath ?? '',
            detailZh: rawStatus.lastError || diag?.error
              ? `本地引擎未能启动：${rawStatus.lastError || diag?.error}`
              : DEFAULT_OFFLINE_HEALTH.sidecar.detailZh,
            detailEn: rawStatus.lastError || diag?.error
              ? `Local engine failed to start: ${rawStatus.lastError || diag?.error}`
              : DEFAULT_OFFLINE_HEALTH.sidecar.detailEn,
          },
          xelatex: {
            ...DEFAULT_OFFLINE_HEALTH.xelatex,
            installed: Boolean(diag?.tinytexPresent),
            path: diag?.texBin ?? '',
          },
        };
      }
      this.applySidecarInfo(rawStatus.info);
    }

    try {
      await this.ensureConnection(true);
      // Cold /health under Windows Defender + first-time TeX/GPU probing can take 6–10s
      const healthTimeoutMs = this.bridge.isDesktopRuntime() ? 15_000 : 10_000;
      const healthPath = fresh ? '/health?fresh=1' : '/health';
      const raw = await this.requestJson<Record<string, unknown>>(healthPath, { method: 'GET' }, healthTimeoutMs);
      if (raw && typeof raw === 'object' && 'sidecar' in raw) {
        return { ...(raw as unknown as RuntimeHealth), connection: 'live', endpoint: this.baseUrl };
      }
      const py = (raw.python as Record<string, string> | undefined) ?? {};
      const tex = (raw.tex as Record<string, unknown> | undefined) ?? {};
      const pandoc = (raw.pandoc as Record<string, unknown> | undefined) ?? {};
      const gpu = (raw.gpu as Record<string, unknown> | undefined) ?? {};
      const assets = (raw.assets as Record<string, unknown> | undefined) ?? {};
      const mlRaw = (raw.mlPack as Record<string, unknown> | undefined) ?? {};
      const paths = (raw.paths as Record<string, string> | undefined) ?? {};
      const platRaw = String(raw.platform ?? 'win32');
      const platform = platRaw.includes('darwin') ? 'macos' : platRaw.includes('linux') ? 'linux' : 'windows';
      const vramMb = Number(mlRaw.vramMb ?? gpu.vramMb ?? 0);
      const gpuAvail = Boolean(mlRaw.gpuAvailable ?? (gpu.cudaAvailable || gpu.nvidiaSmiDetected));
      const gpuName = String(mlRaw.gpuName ?? gpu.deviceName ?? (gpuAvail ? 'NVIDIA GPU' : ''));
      const torchInstalled = Boolean(mlRaw.torchInstalled ?? gpu.torchInstalled);
      const torchVersion = mlRaw.torchVersion ? String(mlRaw.torchVersion) : undefined;
      const cudaAvailable = Boolean(mlRaw.cudaAvailable ?? mlRaw.torchCudaReady ?? (torchInstalled && gpu.cudaAvailable));
      const missingPackages = Array.isArray(mlRaw.missingPackages) ? mlRaw.missingPackages.map(String) : [];
      const missingCheckpoints = Array.isArray(mlRaw.missingCheckpoints)
        ? mlRaw.missingCheckpoints.map(String)
        : Array.isArray(mlRaw.missingMlFiles)
          ? mlRaw.missingMlFiles.map(String)
          : Array.isArray(assets.missingMlFiles)
            ? assets.missingMlFiles.map(String)
            : [];
      const modelsInstalled = Boolean(mlRaw.modelsInstalled ?? assets.mlPackReady);
      const mlReady = Boolean(mlRaw.ready ?? (modelsInstalled && cudaAvailable));
      const sdtCodeReady = mlRaw.sdtCodeReady !== undefined ? Boolean(mlRaw.sdtCodeReady) : modelsInstalled;
      const sdtContentReady = mlRaw.sdtContentReady !== undefined ? Boolean(mlRaw.sdtContentReady) : modelsInstalled;
      const sdtWeightsOnly =
        mlRaw.sdtWeightsReady !== undefined
          ? Boolean(mlRaw.sdtWeightsReady)
          : !missingCheckpoints.some((m) => m.toLowerCase().includes('sdt')) && modelsInstalled;
      const sdtReady = sdtCodeReady && sdtWeightsOnly && sdtContentReady;
      const recogReady =
        mlRaw.recognisersReady !== undefined
          ? Boolean(mlRaw.recognisersReady)
          : !missingCheckpoints.some((m) => m.toLowerCase().includes('recog')) && modelsInstalled;

      return {
        connection: 'live',
        endpoint: this.baseUrl,
        platform,
        gpu: {
          available: gpuAvail,
          name: gpuName || 'No NVIDIA GPU',
          vramGb: Number((vramMb / 1024).toFixed(1)),
          cudaVersion: gpu.driverVersion ? `Driver ${String(gpu.driverVersion)}` : undefined,
        },
        sidecar: {
          installed: true,
          healthy: raw.status === 'ok',
          version: `Python ${py.version ?? '3.12'} · Sidecar ${String(raw.sidecarVersion ?? '0.1.2')}`,
          path: py.executable ?? '',
          detailZh: '本地 Python Sidecar 引擎运行正常。',
          detailEn: 'Local Python sidecar engine is healthy.',
        },
        xelatex: {
          installed: Boolean(tex.available),
          healthy: Boolean(tex.available && pandoc.available),
          version: String(tex.version ?? (tex.available ? 'XeLaTeX Ready' : 'XeLaTeX Missing')),
          pandocVersion: pandoc.available ? 'Pandoc Ready' : 'Missing',
          path: String(tex.binDir ?? ''),
          packagesVerified: Array.isArray(tex.packagesVerified)
            ? tex.packagesVerified.map(String)
            : DEFAULT_OFFLINE_HEALTH.xelatex.packagesVerified,
          detailZh: tex.available ? 'XeLaTeX 与 kpsewhich 检测正常。' : '未检测到 XeLaTeX，请点击下方一键安装 TinyTeX。',
          detailEn: tex.available ? 'XeLaTeX & kpsewhich verified.' : 'XeLaTeX not found; use One-Click Install TinyTeX.',
        },
        presetPack: {
          installed: Boolean(assets.presetPackInstalled),
          healthy: Boolean(assets.renderDataReady),
          version: 'data-v1 (holograph-data-v1.tar.gz)',
          path: paths.dataRoot ?? '',
          sizeMb: 202,
          presetsInstalled: Number(assets.presetsReadyCount ?? 0),
          presetsTotal: Number(assets.presetsTotalCount ?? 15),
          sha256Verified: Boolean(assets.presetPackInstalled),
          detailZh: assets.presetPackInstalled
            ? `已安装 ${Number(assets.presetsReadyCount ?? 15)}/15 套预设字迹与符号字形。`
            : DEFAULT_OFFLINE_HEALTH.presetPack.detailZh,
          detailEn: assets.presetPackInstalled
            ? `${Number(assets.presetsReadyCount ?? 15)}/15 preset hands & MathWriting symbols ready.`
            : DEFAULT_OFFLINE_HEALTH.presetPack.detailEn,
        },
        mlPack: {
          installed: mlReady,
          healthy: mlReady,
          version: String(mlRaw.version ?? 'PyTorch CUDA + SDT + holograph-models-v1'),
          path: String(mlRaw.path ?? paths.modelsDir ?? ''),
          sizeMb: Number(mlRaw.sizeMb ?? 3500),
          torchInstalled,
          torchVersion,
          torchCudaReady: cudaAvailable,
          sdtCodeReady,
          sdtWeightsReady: sdtReady,
          sdtContentReady,
          recognisersReady: recogReady,
          modelsInstalled,
          ready: mlReady,
          missingPackages,
          missingCheckpoints,
          reason: mlRaw.reason ? String(mlRaw.reason) : undefined,
          detailZh: mlRaw.detailZh
            ? String(mlRaw.detailZh)
            : mlReady
              ? 'PyTorch CUDA、SDT 生成权重与汉字识别模型均已就绪，可直接训练个人字迹。'
              : mlRaw.reason
                ? String(mlRaw.reason)
                : DEFAULT_OFFLINE_HEALTH.mlPack.detailZh,
          detailEn: mlRaw.detailEn
            ? String(mlRaw.detailEn)
            : mlReady
              ? 'PyTorch CUDA, SDT weights, and character recognisers are ready for personal hand training.'
              : mlRaw.reason
                ? String(mlRaw.reason)
                : DEFAULT_OFFLINE_HEALTH.mlPack.detailEn,
        },
      };
    } catch {
      return {
        ...DEFAULT_OFFLINE_HEALTH,
        endpoint: this.bridge.isDesktopRuntime() ? '' : this.baseUrl,
      };
    }
  }

  private mapProfileRecord(pr: Record<string, unknown>, fallbackName = 'custom'): PersonalHandProfile {
    const srcRaw = String(pr.source ?? 'pdf');
    const source: PersonalHandProfile['source'] =
      srcRaw === 'import' || srcRaw === 'imported'
        ? 'imported'
        : srcRaw === 'sheet_paper'
          ? 'sheet_paper'
          : srcRaw === 'sheet_digital' || srcRaw.includes('sheet')
            ? 'sheet_digital'
            : 'pdf';
    const ownCount = Number(pr.ownCjkCount ?? 0);
    const genCount = Number(pr.generatedCjkCount ?? 0);
    const diskBytes = Number(pr.diskBytes ?? 0);
    const modeRaw = pr.mode ? String(pr.mode) : '';
    const mode: ProfileBuildMode =
      modeRaw === 'quality' || modeRaw === 'fast'
        ? modeRaw
        : pr.hasFinetunedModel
          ? 'quality'
          : 'fast';
    const name = String(pr.name ?? pr.id ?? fallbackName);
    return {
      name,
      handKey: String(pr.handKey ?? pr.id ?? name),
      source,
      calibrated: Boolean(pr.calibrated),
      mode,
      glyphCount: Number(pr.glyphCount ?? (ownCount + genCount)),
      sizeMb:
        pr.sizeMb !== undefined
          ? Number(pr.sizeMb)
          : diskBytes > 0
            ? Number((diskBytes / (1024 * 1024)).toFixed(1))
            : 0,
      createdAt: String(pr.updatedAt ?? pr.createdAt ?? new Date().toISOString()),
      sampleChars: String(pr.sampleChars ?? '力学微积分概率矩阵解证'),
    };
  }

  async listHands(): Promise<{ presets: typeof PRESET_HANDS; profiles: PersonalHandProfile[] }> {
    try {
      const raw = await this.requestJson<{
        presets?: Array<{ id?: string; slug?: string; installed?: boolean }>;
        profiles?: Array<Record<string, unknown>>;
      }>('/hands', { method: 'GET' }, 10_000);

      const installedMap = new Map<string, boolean>();
      for (const p of raw.presets ?? []) {
        const slug = p.slug || (p.id ? p.id.replace(/^preset:/, '') : '');
        if (slug) installedMap.set(slug, Boolean(p.installed));
      }

      const presets = PRESET_HANDS.map((base) => ({
        ...base,
        installed: installedMap.has(base.id) ? Boolean(installedMap.get(base.id)) : base.installed,
      }));

      const profiles: PersonalHandProfile[] = (raw.profiles ?? []).map((pr) => this.mapProfileRecord(pr));

      return { presets, profiles };
    } catch {
      return { presets: PRESET_HANDS, profiles: [] };
    }
  }

  async listPapers(): Promise<PaperTemplate[]> {
    try {
      const raw = await this.requestJson<{ papers?: Array<Record<string, unknown>> }>('/papers', { method: 'GET' }, 10_000);
      if (!Array.isArray(raw.papers) || raw.papers.length === 0) return PAPER_TEMPLATES;
      const byId = new Map(PAPER_TEMPLATES.map((p) => [p.id, p]));
      return raw.papers.map((item) => {
        const id = String(item.id ?? '');
        const existing = byId.get(id);
        if (existing) {
          return {
            ...existing,
            zh: String(item.labelZh ?? existing.zh),
            screenOnly: item.screenOnly !== undefined ? Boolean(item.screenOnly) : existing.screenOnly,
          };
        }
        return {
          id,
          zh: String(item.labelZh ?? id),
          en: String(item.labelEn ?? id),
          category: 'ruled',
          bgHex: '#FCFCF9',
          ruleHex: '#D0D2D3',
          pattern: 'ruled',
          screenOnly: Boolean(item.screenOnly),
        };
      });
    } catch {
      return PAPER_TEMPLATES;
    }
  }

  async listPens(): Promise<typeof PEN_TYPES> {
    try {
      await this.requestJson('/pens', { method: 'GET' }, 2000);
      return PEN_TYPES;
    } catch {
      return PEN_TYPES;
    }
  }

  async listTemplates(): Promise<CourseTemplate[]> {
    try {
      const raw = await this.requestJson<{ templates?: Array<Record<string, unknown>> }>(
        '/templates',
        { method: 'GET' },
        10_000,
      );
      if (!Array.isArray(raw.templates) || raw.templates.length === 0) return COURSE_TEMPLATES;
      return raw.templates.map((tpl) => ({
        id: String(tpl.id ?? `tpl-${Math.random()}`),
        titleZh: String(tpl.titleZh ?? tpl.title ?? tpl.id ?? 'Template'),
        titleEn: String(tpl.titleEn ?? tpl.title ?? tpl.id ?? 'Template'),
        courseZh: String(tpl.category ?? '内置课程'),
        courseEn: String(tpl.category ?? 'Course'),
        format: String(tpl.format) === 'latex' ? 'tex' : 'md',
        recommendedPaper: String(tpl.recommendedPaper ?? 'ruled_cream'),
        recommendedHand: String(tpl.recommendedHand ?? 'preset:neat'),
        content: String(tpl.content ?? ''),
      }));
    } catch {
      return COURSE_TEMPLATES;
    }
  }

  async renderDocument(
    payload: RenderRequestPayload,
    callbacks?: RenderCallbacks,
  ): Promise<RenderResponsePayload> {
    const start = performance.now();
    // Always include 'ipad' PNG alongside 'pdf' so WebView2/WKWebView renders crisp PNGs (never native PDF iframes)
    const looksRequested: LookMode[] =
      payload.options.look === 'pdf' ? ['pdf', 'ipad'] : [payload.options.look];

    const body = {
      content: payload.content,
      format: payload.format === 'tex' ? 'latex' : 'markdown',
      filename: `${payload.title}.${payload.format}`,
      options: {
        hand: payload.options.hand,
        paper: payload.options.paper,
        looks: looksRequested,
        pen: payload.options.pen,
        ink: payload.options.ink,
        penWidth: payload.options.penWidth,
        desk: payload.options.desk,
        stock: payload.options.stock,
        deform: payload.options.deform,
        light: payload.options.light,
        scanMode: payload.options.scanMode,
        messy: payload.options.messy,
        messyText: payload.options.useSplitMessy ? payload.options.messyText : null,
        messyMath: payload.options.useSplitMessy ? payload.options.messyMath : null,
        header: payload.options.header || null,
        headerAlign: payload.options.headerAlign,
        headerPos: payload.options.headerAlign === 'custom' ? payload.options.headerPos : null,
        pageNumbers: payload.options.pageNumbers,
        strikeouts: payload.options.strikeouts,
        figureStyle: payload.options.figureStyle,
        pages: payload.options.maxPages,
        seed: payload.options.seed,
      },
    };

    try {
      const initRes = await this.requestJson<Record<string, unknown>>(
        '/render',
        {
          method: 'POST',
          body: JSON.stringify(body),
          signal: callbacks?.signal,
        },
        30_000,
      );

      let jobId = String(initRes.jobId ?? `live-${Date.now()}`);
      let resultObj: Record<string, unknown> = initRes;
      let warnings: string[] = [];

      if (initRes.jobId && !initRes.artifacts && !initRes.pages) {
        callbacks?.onJobStart?.(jobId);
        const sseOut = await this.awaitJobSse<Record<string, unknown>>(
          jobId,
          initRes.eventsUrl ? String(initRes.eventsUrl) : undefined,
          {
            signal: callbacks?.signal,
            onProgress: (p) => {
              const frac = Number(p.progress ?? 0);
              const pct = frac <= 1 ? Math.round(frac * 100) : Math.round(frac);
              callbacks?.onProgress?.(pct, String(p.stageLabel ?? p.stage ?? 'Rendering…'));
            },
            onLog: callbacks?.onLog,
          },
        );
        resultObj = sseOut.result;
        warnings = sseOut.warnings;
        if (resultObj.jobId) jobId = String(resultObj.jobId);
      }

      // Extract artifact page URLs and convert to authenticated Blob URLs
      const artifacts = (resultObj.artifacts as Record<string, unknown> | undefined) ?? {};
      const artifactPages = Array.isArray(artifacts.pages)
        ? (artifacts.pages as Array<Record<string, unknown>>)
        : [];

      const pages: RenderedPage[] = [];
      for (let i = 0; i < artifactPages.length; i++) {
        const pg = artifactPages[i];
        const pageNo = Number(pg.page ?? i + 1);
        const preferredUrl =
          payload.options.look === 'photo'
            ? pg.photoUrl
            : payload.options.look === 'scan'
              ? pg.scanUrl
              : payload.options.look === 'scanapp'
                ? pg.scanappUrl
                : pg.ipadUrl;
        const rawUrl = preferredUrl || pg.ipadUrl || pg.photoUrl || pg.scanUrl || pg.scanappUrl;
        if (typeof rawUrl === 'string' && rawUrl.length > 0) {
          const blob = await this.fetchBlobUrl(rawUrl, callbacks?.signal);
          pages.push({
            pageNumber: pageNo,
            look: payload.options.look,
            url: blob.url,
            mimeType: blob.mimeType,
          });
        } else {
          pages.push({ pageNumber: pageNo, look: payload.options.look });
        }
      }

      const rawDiags = Array.isArray(resultObj.diagnostics)
        ? (resultObj.diagnostics as Array<Record<string, unknown>>)
        : [];
      const diagnostics: EditorDiagnostic[] = rawDiags.map((d, idx) => ({
        id: `backend-diag-${idx}`,
        severity: d.severity === 'error' ? 'error' : d.severity === 'info' ? 'info' : 'warning',
        line: Number(d.line ?? 1),
        message: String(d.message ?? ''),
      }));

      const rawHeaderBox = resultObj.headerBox as Record<string, unknown> | null | undefined;
      const headerBox: HeaderBox | null =
        rawHeaderBox && typeof rawHeaderBox === 'object'
          ? {
              x: Number(rawHeaderBox.x ?? 0),
              y: Number(rawHeaderBox.y ?? 0),
              w: Number(rawHeaderBox.w ?? 0),
              h: Number(rawHeaderBox.h ?? 0),
              cx: rawHeaderBox.cx !== undefined ? Number(rawHeaderBox.cx) : undefined,
              cy: rawHeaderBox.cy !== undefined ? Number(rawHeaderBox.cy) : undefined,
            }
          : null;

      const rawAnchors = (resultObj.headerAnchors ??
        resultObj.headerDefaults ??
        resultObj.defaultHeaderAnchors) as Record<string, Record<string, unknown>> | null | undefined;
      const headerAnchors: HeaderAnchors | null =
        rawAnchors && rawAnchors.left && rawAnchors.center && rawAnchors.right
          ? {
              left: { x: Number(rawAnchors.left.x), y: Number(rawAnchors.left.y) },
              center: { x: Number(rawAnchors.center.x), y: Number(rawAnchors.center.y) },
              right: { x: Number(rawAnchors.right.x), y: Number(rawAnchors.right.y) },
            }
          : null;

      const elapsedMs = Number(resultObj.elapsedMs ?? performance.now() - start);
      return {
        jobId,
        mode: 'live',
        pages: pages.length > 0 ? pages : [{ pageNumber: 1, look: payload.options.look }],
        durationSec: Number((elapsedMs / 1000).toFixed(2)),
        warnings,
        diagnostics,
        outputFiles: [],
        headerBox,
        headerAnchors,
      };
    } catch (err) {
      // Never swallow explicit sidecar business errors (like TEX_COMPILE_ERROR or JOB_CANCELLED)
      if (err instanceof SidecarApiError) {
        throw err;
      }
      if (callbacks?.signal?.aborted) {
        throw new SidecarApiError(499, 'JOB_CANCELLED', 'Render cancelled');
      }

      // Offline simulation fallback when sidecar is unreachable
      await new Promise((r) => setTimeout(r, 320));
      const estPages = Math.max(1, Math.min(payload.options.maxPages ?? 8, Math.ceil(payload.content.length / 820)));
      const pages: RenderedPage[] = Array.from({ length: estPages }, (_, idx) => ({
        pageNumber: idx + 1,
        look: payload.options.look,
      }));
      const dt = Number(((performance.now() - start) / 1000).toFixed(2));
      return {
        jobId: `sim-${Date.now()}`,
        mode: 'simulation',
        pages,
        durationSec: dt,
        warnings: [],
        diagnostics: [],
        outputFiles: [
          `${payload.title}.${payload.options.look === 'pdf' ? 'pdf' : payload.options.look === 'photo' ? 'jpg' : 'png'}`,
        ],
      };
    }
  }

  async exportRendered(
    jobId: string,
    format: ExportFormat,
    look: LookMode,
    targetDir?: string,
    stem?: string,
    targetPath?: string,
  ): Promise<ExportRenderedResult> {
    const looksToExport: LookMode[] | undefined =
      format === 'all'
        ? undefined
        : format === 'pdf'
          ? ['pdf']
          : format === 'png'
            ? ['ipad']
            : [look === 'scan' || look === 'scanapp' ? look : 'photo'];

    const fileName = targetPath ? targetPath.split(/[\\/]/).pop() ?? null : null;

    try {
      const res = await this.requestJson<{
        writtenFiles?: string[];
        files?: string[];
        savedDir?: string;
        primaryPath?: string;
      }>(
        `/render/${encodeURIComponent(jobId)}/export`,
        {
          method: 'POST',
          body: JSON.stringify({
            looks: looksToExport,
            format,
            targetPath: targetPath ?? null,
            fileName,
            targetDir: targetDir ?? null,
            destDir: targetDir ?? null,
            stem: stem ?? null,
          }),
        },
        20_000,
      );
      const files = res.files ?? res.writtenFiles ?? [];
      const primaryPath = res.primaryPath ?? files[0] ?? targetPath ?? '';
      const savedDir =
        res.savedDir ??
        (primaryPath ? primaryPath.slice(0, Math.max(primaryPath.lastIndexOf('/'), primaryPath.lastIndexOf('\\'))) : targetDir ?? '');
      return { files, savedDir, primaryPath, simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      const ext = format === 'all' ? 'pdf' : format;
      const fallbackPath = targetPath || `${targetDir || 'E:\\HolographData\\output'}\\${stem || jobId}.${ext}`;
      const fallbackDir =
        targetDir ||
        fallbackPath.slice(0, Math.max(fallbackPath.lastIndexOf('/'), fallbackPath.lastIndexOf('\\'))) ||
        'E:\\HolographData\\output';
      return {
        files: [fallbackPath],
        savedDir: fallbackDir,
        primaryPath: fallbackPath,
        simulated: true,
      };
    }
  }

  async fetchRenderedArtifactBlob(
    jobId: string,
    format: 'pdf' | 'png' | 'jpg',
    look: LookMode,
    page = 1,
  ): Promise<Blob | null> {
    try {
      await this.ensureConnection();
      const path =
        format === 'pdf'
          ? `/render/${encodeURIComponent(jobId)}/pdf`
          : `/render/${encodeURIComponent(jobId)}/pages/${page}/${format === 'png' ? 'ipad' : look === 'scan' || look === 'scanapp' ? look : 'photo'}`;
      const res = await this.fetchImpl(this.resolveUrl(path), {
        method: 'GET',
        headers: this.authHeaders(false),
      });
      if (!res.ok) return null;
      return await res.blob();
    } catch {
      return null;
    }
  }

  async generateSheet(
    sheets: SheetKind[],
    format: 'pdf' | 'html' | 'both',
    outDir?: string,
  ): Promise<{ outDir: string; files: Array<{ name: string; path: string; kind: string }>; simulated: boolean }> {
    try {
      const res = await this.requestJson<{
        outDir?: string;
        files?: Array<{ name: string; path: string; kind: string }>;
        path?: string;
      }>('/sheets/generate', {
        method: 'POST',
        body: JSON.stringify({ sheets, format, outDir: outDir ?? null }),
      });
      const files =
        res.files ??
        (res.path ? [{ name: res.path.split(/[\\/]/).pop() || 'sheet', path: res.path, kind: format }] : []);
      return { outDir: res.outDir ?? outDir ?? '', files, simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      const ext = format === 'html' ? 'html' : 'pdf';
      const fallbackDir = outDir || 'E:\\HolographData\\sheets';
      return {
        outDir: fallbackDir,
        files: sheets.map((s) => ({
          name: `holograph_${s}.${ext}`,
          path: `${fallbackDir}\\holograph_${s}.${ext}`,
          kind: ext,
        })),
        simulated: true,
      };
    }
  }

  async fetchWebSheetBlobUrl(): Promise<string | null> {
    try {
      const { url } = await this.fetchBlobUrl('/sheets/web');
      return url;
    } catch {
      return null;
    }
  }

  async uploadFiles(files: File[]): Promise<string[]> {
    const form = new FormData();
    for (const f of files) {
      form.append('files', f, f.name);
    }
    const res = await this.requestJson<{ paths?: string[]; files?: Array<{ path: string }> }>(
      '/uploads',
      { method: 'POST', body: form },
      60_000,
    );
    if (Array.isArray(res.paths)) return res.paths;
    if (Array.isArray(res.files)) return res.files.map((x) => x.path);
    return [];
  }

  async startProfileBuild(
    req: ProfileBuildRequest,
    callbacks?: JobProgressCallbacks,
  ): Promise<PersonalHandProfile> {
    const backendSourceType =
      req.sourceType === 'pdfs'
        ? 'pdfs'
        : req.sourceType === 'sheet_paper'
          ? 'sheet_photos'
          : req.fileNames.some((n) => n.toLowerCase().endsWith('.json'))
            ? 'sheet_json'
            : 'sheet_pdf';

    try {
      const initRes = await this.requestJson<Record<string, unknown>>(
        '/profiles/build',
        {
          method: 'POST',
          body: JSON.stringify({
            name: req.name,
            sourceType: backendSourceType,
            inputPaths: req.inputPaths.length > 0 ? req.inputPaths : req.fileNames,
            sheetKind: req.sheetKind ?? null,
            mode: req.mode,
            force: Boolean(req.force),
          }),
          signal: callbacks?.signal,
        },
        30_000,
      );

      if (initRes.jobId) {
        const jobId = String(initRes.jobId);
        callbacks?.onJobStart?.(jobId);
        const sseOut = await this.awaitJobSse<Record<string, unknown>>(
          jobId,
          initRes.eventsUrl ? String(initRes.eventsUrl) : undefined,
          {
            signal: callbacks?.signal,
            onProgress: (p) => {
              const frac = Number(p.progress ?? 0);
              const pct = frac <= 1 ? Math.round(frac * 100) : Math.round(frac);
              const step = Math.max(0, Number(p.step ?? 1) - 1);
              const label = String(p.stageLabel ?? p.stage ?? 'Building profile…');
              callbacks?.onProgress?.(step, pct, `[${step + 1}] ${label}`, label);
            },
            onLog: (line) => callbacks?.onProgress?.(0, -1, line),
          },
        );
        const builtProf = sseOut.result?.profile as Record<string, unknown> | undefined;
        if (builtProf && typeof builtProf === 'object') {
          return this.mapProfileRecord(builtProf, req.name);
        }
      }

      return {
        name: req.name,
        handKey: req.name,
        source: req.sourceType === 'pdfs' ? 'pdf' : req.sourceType,
        calibrated: true,
        mode: req.mode,
        glyphCount: req.mode === 'quality' ? 3640 : 1280,
        sizeMb: req.mode === 'quality' ? 42.6 : 18.4,
        createdAt: new Date().toISOString(),
        sampleChars: '力学微积分概率矩阵解证',
      };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      const stages = [
        { p: 18, msg: `[1/4] Reading input strokes (${req.fileNames.join(', ') || 'sample_sheet.pdf'})…` },
        { p: 46, msg: `[2/4] Extracting character crops & running ResNet character filter…` },
        {
          p: 78,
          msg:
            req.mode === 'quality'
              ? `[3/4] Fine-tuning SDT Chinese/English style encoder on CUDA (quality mode)…`
              : `[3/4] Synthesizing style kit & reference drafts via SDT (fast mode)…`,
        },
        { p: 100, msg: `[4/4] Calibrating baseline drift, slant & spacing -> data/p3/${req.name}/calib.json` },
      ];
      for (let i = 0; i < stages.length; i++) {
        callbacks?.onProgress?.(i, stages[i].p, stages[i].msg);
        await new Promise((r) => setTimeout(r, 450));
      }
      return {
        name: req.name,
        handKey: req.name,
        source: req.sourceType === 'pdfs' ? 'pdf' : req.sourceType,
        calibrated: true,
        mode: req.mode,
        glyphCount: req.mode === 'quality' ? 3640 : 1280,
        sizeMb: req.mode === 'quality' ? 42.6 : 18.4,
        createdAt: new Date().toISOString(),
        sampleChars: '力学微积分概率矩阵解证',
      };
    }
  }

  async pregenProfile(
    profileName: string,
    count = 3500,
    callbacks?: AssetJobCallbacks,
  ): Promise<{ generatedCount: number; simulated: boolean }> {
    try {
      const initRes = await this.requestJson<Record<string, unknown>>(
        `/profiles/${encodeURIComponent(profileName)}/pregen`,
        {
          method: 'POST',
          body: JSON.stringify({ count }),
          signal: callbacks?.signal,
        },
        30_000,
      );
      if (initRes.jobId) {
        const jobId = String(initRes.jobId);
        callbacks?.onJobStart?.(jobId);
        await this.awaitJobSse<Record<string, unknown>>(
          jobId,
          initRes.eventsUrl ? String(initRes.eventsUrl) : undefined,
          {
            signal: callbacks?.signal,
            onProgress: (p) => {
              const frac = Number(p.progress ?? 0);
              const pct = frac <= 1 ? Math.round(frac * 100) : Math.round(frac);
              callbacks?.onProgress?.(pct, String(p.stageLabel ?? `Generating ${count} CJK chars…`));
            },
            onLog: callbacks?.onLog,
          },
        );
      }
      return { generatedCount: count, simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      for (const pct of [20, 55, 85, 100]) {
        callbacks?.onProgress?.(pct, `Pre-generating ${count} common CJK characters (${pct}%)…`);
        await new Promise((r) => setTimeout(r, 260));
      }
      return { generatedCount: count, simulated: true };
    }
  }

  async renameProfile(oldName: string, newName: string): Promise<{ simulated: boolean }> {
    try {
      await this.requestJson(`/profiles/${encodeURIComponent(oldName)}`, {
        method: 'PATCH',
        body: JSON.stringify({ newName }),
      });
      return { simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      return { simulated: true };
    }
  }

  async deleteProfile(name: string): Promise<{ simulated: boolean }> {
    try {
      await this.requestJson(`/profiles/${encodeURIComponent(name)}`, {
        method: 'DELETE',
      });
      return { simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      return { simulated: true };
    }
  }

  async exportProfileBundle(
    profileName: string,
    targetPath?: string,
    includeFinetunedModel = false,
  ): Promise<{ bundlePath: string; simulated: boolean }> {
    try {
      const res = await this.requestJson<{ bundlePath?: string; path?: string }>(
        `/profiles/${encodeURIComponent(profileName)}/export`,
        {
          method: 'POST',
          body: JSON.stringify({
            targetPath: targetPath ?? null,
            includeFinetunedModel,
          }),
        },
        60_000,
      );
      return {
        bundlePath: res.bundlePath ?? res.path ?? targetPath ?? `${profileName}.holograph-hand`,
        simulated: false,
      };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      return {
        bundlePath: targetPath || `E:\\HolographData\\output\\${profileName}.holograph-hand`,
        simulated: true,
      };
    }
  }

  async importProfileBundle(
    source: { bundlePath?: string; file?: File; targetName?: string; overwrite?: boolean },
  ): Promise<{ profile: PersonalHandProfile; simulated: boolean }> {
    try {
      let res: Record<string, unknown>;
      if (source.file && !source.bundlePath) {
        const form = new FormData();
        form.append('file', source.file, source.file.name);
        if (source.targetName) form.append('targetName', source.targetName);
        form.append('overwrite', String(Boolean(source.overwrite)));
        res = await this.requestJson<Record<string, unknown>>('/profiles/import', {
          method: 'POST',
          body: form,
        }, 60_000);
      } else {
        res = await this.requestJson<Record<string, unknown>>('/profiles/import', {
          method: 'POST',
          body: JSON.stringify({
            bundlePath: source.bundlePath,
            targetName: source.targetName ?? null,
            overwrite: Boolean(source.overwrite),
          }),
        }, 60_000);
      }
      const name = String(res.name ?? source.targetName ?? 'imported_hand');
      return {
        profile: {
          name,
          handKey: name,
          source: 'imported',
          calibrated: Boolean(res.calibrated ?? true),
          mode: res.includesFinetunedModel ? 'quality' : 'fast',
          glyphCount: Number(res.glyphCount ?? 3500),
          sizeMb: Number(res.sizeMb ?? 18.2),
          createdAt: new Date().toISOString(),
          sampleChars: '函数极限微积分电磁场',
        },
        simulated: false,
      };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      const rawName = source.targetName || source.file?.name || source.bundlePath?.split(/[\\/]/).pop() || 'imported_hand';
      const stem = rawName.replace(/\.holograph-hand$/i, '').replace(/\.zip$/i, '') || 'imported_hand';
      return {
        profile: {
          name: stem,
          handKey: stem,
          source: 'imported',
          calibrated: true,
          mode: 'quality',
          glyphCount: 3500,
          sizeMb: source.file ? Math.max(12, Number((source.file.size / (1024 * 1024)).toFixed(1))) : 18.6,
          createdAt: new Date().toISOString(),
          sampleChars: '函数极限微积分电磁场',
        },
        simulated: true,
      };
    }
  }

  async installPresetPack(
    params: { action: 'download' | 'import_file'; url?: string; filePath?: string; mirrorMode?: MirrorPreset },
    callbacks?: AssetJobCallbacks,
  ): Promise<{ simulated: boolean }> {
    try {
      const initRes = await this.requestJson<Record<string, unknown>>(
        '/assets/preset-pack',
        {
          method: 'POST',
          body: JSON.stringify({
            action: params.action,
            url: params.url || null,
            filePath: params.filePath || null,
            mirror: params.mirrorMode === 'official' ? 'official' : params.mirrorMode === 'cn' ? 'cn' : 'auto',
          }),
          signal: callbacks?.signal,
        },
        30_000,
      );
      if (initRes.jobId) {
        const jobId = String(initRes.jobId);
        callbacks?.onJobStart?.(jobId);
        await this.awaitJobSse(
          jobId,
          initRes.eventsUrl ? String(initRes.eventsUrl) : undefined,
          {
            signal: callbacks?.signal,
            onProgress: (p) => {
              const frac = Number(p.progress ?? 0);
              const pct = frac <= 1 ? Math.round(frac * 100) : Math.round(frac);
              const metrics = (p.metrics as Record<string, unknown> | undefined) ?? {};
              const speed = metrics.mbPerSec !== undefined ? Number(metrics.mbPerSec) : undefined;
              callbacks?.onProgress?.(pct, String(p.stageLabel ?? 'Installing preset pack…'), speed);
            },
            onLog: callbacks?.onLog,
          },
        );
      }
      return { simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      throw new SidecarApiError(
        503,
        'SIDECAR_OFFLINE',
        'Python 本地引擎未连接，无法下载预设数据包。',
        '请先点击上方“立即启动”或“一键下载安装 / 修复引擎”。',
      );
    }
  }

  async installTinytexViaSidecar(
    params?: { mirror?: string; mirrorMode?: MirrorPreset },
    callbacks?: AssetJobCallbacks,
  ): Promise<void> {
    try {
      const initRes = await this.requestJson<Record<string, unknown>>(
        '/assets/tinytex',
        {
          method: 'POST',
          body: JSON.stringify({
            mirror: params?.mirrorMode === 'official' ? 'official' : params?.mirrorMode === 'cn' ? 'cn' : 'auto',
            url: params?.mirror || null,
          }),
          signal: callbacks?.signal,
        },
        30_000,
      );
      if (initRes.jobId) {
        const jobId = String(initRes.jobId);
        callbacks?.onJobStart?.(jobId);
        await this.awaitJobSse(
          jobId,
          initRes.eventsUrl ? String(initRes.eventsUrl) : undefined,
          {
            signal: callbacks?.signal,
            onProgress: (p) => {
              const frac = Number(p.progress ?? 0);
              const pct = frac <= 1 ? Math.round(frac * 100) : Math.round(frac);
              const metrics = (p.metrics as Record<string, unknown> | undefined) ?? {};
              const speed = metrics.mbPerSec !== undefined ? Number(metrics.mbPerSec) : undefined;
              callbacks?.onProgress?.(pct, String(p.stageLabel ?? 'Installing TinyTeX…'), speed);
            },
            onLog: callbacks?.onLog,
          },
        );
      }
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      throw new SidecarApiError(
        503,
        'SIDECAR_OFFLINE',
        'Python 本地引擎未连接，无法通过 Sidecar 安装 TinyTeX。',
        '请先启动或修复本地 Python 引擎。',
      );
    }
  }

  async manageMlPack(
    params: {
      action: 'status' | 'install_all' | 'download_models' | 'configure_sdt' | 'install_torch_cuda';
      mirrorMode?: MirrorPreset;
      pypiIndexUrl?: string;
      cudaIndexUrl?: string;
      modelsUrl?: string;
      modelsFilePath?: string;
      sdtDir?: string;
      sdtDataDir?: string;
    },
    callbacks?: AssetJobCallbacks,
  ): Promise<{ simulated: boolean }> {
    try {
      const initRes = await this.requestJson<Record<string, unknown>>(
        '/assets/ml-pack',
        {
          method: 'POST',
          body: JSON.stringify({
            action: params.action,
            mirror: params.mirrorMode === 'official' ? 'official' : params.mirrorMode === 'cn' ? 'cn' : 'auto',
            pipMirror: params.pypiIndexUrl || null,
            cudaIndexUrl: params.cudaIndexUrl || null,
            modelsUrl: params.modelsUrl || null,
            modelsFilePath: params.modelsFilePath || null,
            sdtDir: params.sdtDir || null,
            sdtDataDir: params.sdtDataDir || null,
          }),
          signal: callbacks?.signal,
        },
        30_000,
      );
      if (initRes.jobId) {
        const jobId = String(initRes.jobId);
        callbacks?.onJobStart?.(jobId);
        await this.awaitJobSse(
          jobId,
          initRes.eventsUrl ? String(initRes.eventsUrl) : undefined,
          {
            signal: callbacks?.signal,
            onProgress: (p) => {
              const frac = Number(p.progress ?? 0);
              const pct = frac <= 1 ? Math.round(frac * 100) : Math.round(frac);
              const metrics = (p.metrics as Record<string, unknown> | undefined) ?? {};
              const speed = metrics.mbPerSec !== undefined ? Number(metrics.mbPerSec) : undefined;
              callbacks?.onProgress?.(pct, String(p.stageLabel ?? 'Installing ML extension pack…'), speed);
            },
            onLog: callbacks?.onLog,
          },
        );
      }
      return { simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      throw new SidecarApiError(
        503,
        'SIDECAR_OFFLINE',
        'Python 本地引擎未连接，无法安装个人字迹训练扩展包。',
        '请先启动或一键修复上方 Python 本地引擎，再安装训练扩展包。',
      );
    }
  }

  async getStorageDirectories(): Promise<StorageDirectories | null> {
    try {
      const raw = await this.requestJson<Record<string, unknown>>('/settings/paths', { method: 'GET' }, 10_000);
      const freeBytes = Number(raw.freeBytes ?? 0);
      const usageBytes = Number(raw.diskUsageBytes ?? 0);
      return {
        dataRoot: String(raw.dataRoot ?? 'E:\\HolographData'),
        modelsDir: String(raw.modelsDir ?? 'E:\\HolographData\\models'),
        cacheDir: String(raw.cacheDir ?? 'E:\\HolographData\\cache'),
        outputDir: String(raw.outputDir ?? 'E:\\HolographData\\output'),
        freeSpaceGb: freeBytes > 0 ? Number((freeBytes / 1024 ** 3).toFixed(1)) : 317.6,
        usedByAppGb: usageBytes > 0 ? Number((usageBytes / 1024 ** 3).toFixed(2)) : 0.24,
      };
    } catch {
      return null;
    }
  }

  async saveStorageDirectories(dirs: StorageDirectories): Promise<{ ok: boolean; simulated: boolean }> {
    try {
      await this.bridge.setDataRoot(dirs.dataRoot);
      // set_data_root restarts the sidecar on a new port + token in Tauri desktop mode
      this.connectionResolved = false;
      await this.ensureConnection(true);
      await this.requestJson('/settings/paths', {
        method: 'PUT',
        body: JSON.stringify({
          dataRoot: dirs.dataRoot,
          modelsDir: dirs.modelsDir,
          cacheDir: dirs.cacheDir,
          outputDir: dirs.outputDir,
        }),
      });
      return { ok: true, simulated: false };
    } catch (err) {
      if (err instanceof SidecarApiError) throw err;
      return { ok: true, simulated: true };
    }
  }

  async clearCache(targets: Array<'texmath' | 'figures' | 'renders'> = ['texmath', 'figures', 'renders']): Promise<boolean> {
    try {
      await this.requestJson('/cache/clear', {
        method: 'POST',
        body: JSON.stringify({ targets }),
      });
      return true;
    } catch {
      return false;
    }
  }
}

export const holographApi = new HolographApiClient();
