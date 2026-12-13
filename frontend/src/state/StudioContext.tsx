import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import {
  DEFAULT_HEADER_ANCHORS,
  extractParentDir,
  sanitizeExportFilename,
} from '../components/Studio/headerGeometry';
import {
  COURSE_TEMPLATES,
  DEFAULT_RENDER_OPTIONS,
  INITIAL_DOCUMENTS,
  PAPER_TEMPLATES,
  PRESET_HANDS,
  type CourseTemplate,
} from '../data/catalog';
import { TRANSLATIONS, type Translations } from '../i18n/translations';
import { createStartingHealth, holographApi, SidecarApiError } from '../services/holographApi';
import { isTauriRuntime, tauriBridge, type FileFilterSpec } from '../services/tauriBridge';
import type {
  AppSettings,
  AppView,
  EditorDiagnostic,
  ExportFormat,
  HeaderAnchors,
  HeaderBox,
  MirrorPreset,
  PaperTemplate,
  PersonalHandProfile,
  PresetHandInfo,
  RenderedPage,
  RenderHistoryItem,
  RenderOptions,
  ResolvedTheme,
  RuntimeHealth,
  SidecarDiagnostics,
  SidecarLifecycleState,
  StudioDocument,
  ToastAction,
  ToastNotification,
} from '../types/holograph';
import { analyzeDiagnostics, safeReadJson, safeWriteJson } from './studioHelpers';

export const STORAGE_DOCS_KEY = 'holograph.studio.docs.v1';
export const STORAGE_OPTS_KEY = 'holograph.studio.options.v1';
export const STORAGE_SETTINGS_KEY = 'holograph.studio.settings.v1';
export const STORAGE_PROFILES_KEY = 'holograph.studio.profiles.v1';

const DEFAULT_SETTINGS: AppSettings = {
  theme: 'light',
  language: 'zh-CN',
  editorFontSize: 13.5,
  editorWordWrap: true,
  autoRenderPreview: true,
  directories: {
    dataRoot: 'E:\\HolographData',
    modelsDir: 'E:\\HolographData\\models',
    cacheDir: 'E:\\HolographData\\cache',
    outputDir: 'E:\\HolographData\\output',
    freeSpaceGb: 317.6,
    usedByAppGb: 0.24,
  },
};

function getBrowserStorage(): Storage | null {
  try {
    return typeof localStorage !== 'undefined' ? localStorage : null;
  } catch {
    return null;
  }
}

interface StudioContextValue {
  view: AppView;
  setView: (v: AppView) => void;
  sidebarOpen: boolean;
  setSidebarOpen: React.Dispatch<React.SetStateAction<boolean>>;
  inspectorOpen: boolean;
  setInspectorOpen: React.Dispatch<React.SetStateAction<boolean>>;

  settings: AppSettings;
  updateSettings: (patch: Partial<AppSettings>) => void;
  resolvedTheme: ResolvedTheme;
  t: Translations;

  documents: StudioDocument[];
  activeDoc: StudioDocument;
  templates: CourseTemplate[];
  papers: PaperTemplate[];
  selectDocument: (id: string) => void;
  updateActiveContent: (content: string) => void;
  updateActiveTitle: (title: string) => void;
  saveActiveDocumentNow: () => void;
  createDocument: (title?: string, content?: string, format?: 'md' | 'tex' | 'txt') => void;
  createFromTemplate: (templateId: string) => void;
  importFiles: (files: FileList | File[]) => Promise<void>;
  deleteDocument: (id: string) => void;
  diagnostics: EditorDiagnostic[];

  options: RenderOptions;
  updateOptions: (patch: Partial<RenderOptions>) => void;
  randomizeSeed: () => void;
  headerBox: HeaderBox | null;
  headerAnchors: HeaderAnchors;

  presets: PresetHandInfo[];
  personalProfiles: PersonalHandProfile[];
  addPersonalProfile: (profile: PersonalHandProfile) => void;
  renamePersonalProfile: (oldName: string, newName: string) => Promise<void>;
  deletePersonalProfile: (name: string) => Promise<void>;

  isRendering: boolean;
  renderProgress: number;
  renderStageLabel: string;
  lastJobId: string;
  renderedPages: RenderedPage[];
  renderMode: 'live' | 'simulation';
  lastRenderDuration: number | null;
  history: RenderHistoryItem[];
  triggerRender: (overrideOptions?: Partial<RenderOptions>) => Promise<void>;
  cancelRender: () => Promise<void>;
  quickExportActive: (format?: ExportFormat) => Promise<void>;
  saveAsModal: {
    open: boolean;
    format: ExportFormat;
    defaultFilename: string;
    defaultDir: string;
  } | null;
  confirmBrowserSaveAs: (fileName: string, dirPath: string) => Promise<void>;
  closeSaveAsModal: () => void;

  health: RuntimeHealth | null;
  sidecarState: SidecarLifecycleState;
  sidecarDiagnostics: SidecarDiagnostics | null;
  refreshHealth: (fresh?: boolean) => Promise<RuntimeHealth>;
  restartSidecarEngine: () => Promise<void>;

  settingsFocusTarget: 'runtime' | 'ml-pack' | 'preset-pack' | null;
  openSettingsFocus: (target: 'runtime' | 'ml-pack' | 'preset-pack') => void;
  clearSettingsFocus: () => void;

  firstRunDismissed: boolean;
  dismissFirstRunBanner: () => void;
  activeInstallTarget: 'python' | 'tinytex' | 'preset' | 'ml' | 'all' | null;
  lastInstallTarget: 'python' | 'tinytex' | 'preset' | 'ml' | null;
  assetJobRunning: boolean;
  assetJobProgress: number;
  assetJobStage: string;
  assetJobSpeedMb: number | null;
  assetJobLogs: string[];
  assetJobError: string | null;
  cancelAssetJob: () => Promise<void>;
  installPythonRuntime: (mirror?: string) => Promise<boolean>;
  installTinytexRuntime: (mirrorMode?: MirrorPreset, customMirror?: string) => Promise<boolean>;
  startPresetPackDownload: (mirrorUrl?: string, mirrorMode?: MirrorPreset) => Promise<boolean>;
  importPresetPackFile: (explicitPath?: string) => Promise<boolean>;
  installMlExtensionPack: (opts?: {
    action?: 'install_all' | 'download_models' | 'install_torch_cuda';
    mirrorMode?: MirrorPreset;
    pypiIndexUrl?: string;
    cudaIndexUrl?: string;
    modelsUrl?: string;
  }) => Promise<boolean>;
  installAllMissingComponents: (mirrorMode?: MirrorPreset) => Promise<void>;

  toast: ToastNotification | null;
  showToast: (msg: string, action?: ToastAction) => void;
}

const StudioContext = createContext<StudioContextValue | null>(null);

export const StudioProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [view, setView] = useState<AppView>('studio');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [inspectorOpen, setInspectorOpen] = useState(true);

  const [settings, setSettings] = useState<AppSettings>(() =>
    safeReadJson<AppSettings>(getBrowserStorage(), STORAGE_SETTINGS_KEY, DEFAULT_SETTINGS),
  );
  const [systemDark, setSystemDark] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)').matches : false,
  );

  const [documents, setDocuments] = useState<StudioDocument[]>(() => {
    const stored = safeReadJson<StudioDocument[]>(getBrowserStorage(), STORAGE_DOCS_KEY, INITIAL_DOCUMENTS);
    return stored.length > 0 ? stored : INITIAL_DOCUMENTS;
  });
  const [activeDocId, setActiveDocId] = useState<string>(() => documents[0]?.id ?? INITIAL_DOCUMENTS[0].id);

  const [options, setOptions] = useState<RenderOptions>(() => ({
    ...DEFAULT_RENDER_OPTIONS,
    ...safeReadJson<Partial<RenderOptions>>(getBrowserStorage(), STORAGE_OPTS_KEY, {}),
  }));

  const [presets, setPresets] = useState<PresetHandInfo[]>(PRESET_HANDS);
  const [papers, setPapers] = useState<PaperTemplate[]>(PAPER_TEMPLATES);
  const [templates, setTemplates] = useState<CourseTemplate[]>(COURSE_TEMPLATES);
  const [personalProfiles, setPersonalProfiles] = useState<PersonalHandProfile[]>(() =>
    safeReadJson<PersonalHandProfile[]>(getBrowserStorage(), STORAGE_PROFILES_KEY, []),
  );

  const [isRendering, setIsRendering] = useState(false);
  const [renderProgress, setRenderProgress] = useState(100);
  const [renderStageLabel, setRenderStageLabel] = useState('');
  const [lastJobId, setLastJobId] = useState('sim-initial');
  const [renderedPages, setRenderedPages] = useState<RenderedPage[]>([{ pageNumber: 1, look: 'pdf' }]);
  const [renderMode, setRenderMode] = useState<'live' | 'simulation'>('simulation');
  const [lastRenderDuration, setLastRenderDuration] = useState<number | null>(null);
  const [backendDiagnostics, setBackendDiagnostics] = useState<EditorDiagnostic[]>([]);
  const [headerBox, setHeaderBox] = useState<HeaderBox | null>(null);
  const [headerAnchors, setHeaderAnchors] = useState<HeaderAnchors>(DEFAULT_HEADER_ANCHORS);
  const [history, setHistory] = useState<RenderHistoryItem[]>([]);
  const [saveAsModal, setSaveAsModal] = useState<{
    open: boolean;
    format: ExportFormat;
    defaultFilename: string;
    defaultDir: string;
  } | null>(null);

  const activeRenderAbortRef = useRef<AbortController | null>(null);
  const activeRenderJobIdRef = useRef<string | null>(null);
  const activeAssetAbortRef = useRef<AbortController | null>(null);
  const activeAssetJobIdRef = useRef<string | null>(null);
  const blobUrlsRef = useRef<string[]>([]);

  const [health, setHealth] = useState<RuntimeHealth | null>(() =>
    tauriBridge.isDesktopRuntime() ? createStartingHealth(null) : null,
  );
  const [sidecarState, setSidecarState] = useState<SidecarLifecycleState>(() =>
    tauriBridge.isDesktopRuntime() ? 'starting' : 'offline_browser',
  );
  const [sidecarDiagnostics, setSidecarDiagnostics] = useState<SidecarDiagnostics | null>(null);
  const [settingsFocusTarget, setSettingsFocusTarget] = useState<'runtime' | 'ml-pack' | 'preset-pack' | null>(null);
  const [firstRunDismissed, setFirstRunDismissed] = useState(false);

  const [activeInstallTarget, setActiveInstallTarget] = useState<'python' | 'tinytex' | 'preset' | 'ml' | 'all' | null>(null);
  const [lastInstallTarget, setLastInstallTarget] = useState<'python' | 'tinytex' | 'preset' | 'ml' | null>(null);
  const [assetJobRunning, setAssetJobRunning] = useState(false);
  const [assetJobProgress, setAssetJobProgress] = useState(0);
  const [assetJobStage, setAssetJobStage] = useState('');
  const [assetJobSpeedMb, setAssetJobSpeedMb] = useState<number | null>(null);
  const [assetJobLogs, setAssetJobLogs] = useState<string[]>([]);
  const [assetJobError, setAssetJobError] = useState<string | null>(null);

  const [toast, setToast] = useState<ToastNotification | null>(null);

  const showToast = useCallback((msg: string, action?: ToastAction) => {
    setToast({ message: msg, action });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const ms = toast.action ? 6000 : 3000;
    const timer = window.setTimeout(() => setToast(null), ms);
    return () => window.clearTimeout(timer);
  }, [toast]);

  // Revoke blob URLs on unmount
  useEffect(() => {
    return () => {
      for (const u of blobUrlsRef.current) {
        URL.revokeObjectURL(u);
      }
    };
  }, []);

  // System dark-mode listener
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const handler = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  }, []);

  const resolvedTheme: ResolvedTheme =
    settings.theme === 'system' ? (systemDark ? 'dark' : 'light') : settings.theme;

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', resolvedTheme);
    document.documentElement.lang = settings.language;
  }, [resolvedTheme, settings.language]);

  // Debounced auto-save for documents
  useEffect(() => {
    const timer = window.setTimeout(() => {
      safeWriteJson(
        getBrowserStorage(),
        STORAGE_DOCS_KEY,
        documents.map((d) => ({ ...d, saved: true })),
      );
      setDocuments((prev) => (prev.some((d) => !d.saved) ? prev.map((d) => ({ ...d, saved: true })) : prev));
    }, 450);
    return () => window.clearTimeout(timer);
  }, [documents]);

  useEffect(() => {
    safeWriteJson(getBrowserStorage(), STORAGE_OPTS_KEY, options);
  }, [options]);

  useEffect(() => {
    safeWriteJson(getBrowserStorage(), STORAGE_SETTINGS_KEY, settings);
  }, [settings]);

  useEffect(() => {
    safeWriteJson(getBrowserStorage(), STORAGE_PROFILES_KEY, personalProfiles);
  }, [personalProfiles]);

  const refreshHealth = useCallback(async (fresh = false): Promise<RuntimeHealth> => {
    const [h, bootstrap, diag] = await Promise.all([
      holographApi.checkHealth(fresh),
      tauriBridge.getBootstrapConfig(),
      tauriBridge.getSidecarDiagnostics(),
    ]);
    setHealth(h);
    if (diag) setSidecarDiagnostics(diag);

    if (h.connection === 'live') {
      setSidecarState('running');
      const [handData, paperList, tplList, liveDirs] = await Promise.all([
        holographApi.listHands(),
        holographApi.listPapers(),
        holographApi.listTemplates(),
        holographApi.getStorageDirectories(),
      ]);
      if (handData.presets.length > 0) setPresets(handData.presets);
      setPersonalProfiles(handData.profiles);
      if (paperList.length > 0) setPapers(paperList);
      if (tplList.length > 0) setTemplates(tplList);
      if (liveDirs) {
        setSettings((prev) => ({ ...prev, directories: liveDirs }));
      }
    } else {
      if (h.connection === 'starting') {
        setSidecarState('starting');
      } else if (tauriBridge.isDesktopRuntime()) {
        setSidecarState(diag?.status === 'error' || diag?.error ? 'error' : 'stopped');
      } else {
        setSidecarState('offline_browser');
      }

      if (bootstrap?.dataRoot) {
        setSettings((prev) => ({
          ...prev,
          directories: {
            ...prev.directories,
            dataRoot: bootstrap.dataRoot,
            modelsDir: bootstrap.paths?.modelsDir ?? prev.directories.modelsDir,
            cacheDir: bootstrap.paths?.cacheDir ?? prev.directories.cacheDir,
            outputDir: bootstrap.paths?.outputDir ?? prev.directories.outputDir,
          },
        }));
      }
    }
    return h;
  }, []);

  useEffect(() => {
    let active = true;
    let unlistenStatus: (() => void) | null = null;
    let unlistenInstall: (() => void) | null = null;
    let retryTimer: number | null = null;
    let retryCount = 0;

    const scheduleColdBootRetry = () => {
      // Allow up to ~60s (75 * 800ms) for Windows Defender first-launch DLL scans
      if (!active || !tauriBridge.isDesktopRuntime() || retryCount >= 75) return;
      retryCount += 1;
      retryTimer = window.setTimeout(async () => {
        if (!active) return;
        const rawStatus = await tauriBridge.getSidecarRawStatus();
        if (!active) return;
        if (rawStatus.info && (rawStatus.status === 'running' || rawStatus.info.running)) {
          holographApi.applySidecarInfo(rawStatus.info);
          await refreshHealth();
          return;
        }
        if (rawStatus.status === 'error' || rawStatus.status === 'stopped') {
          setSidecarState(rawStatus.status === 'error' ? 'error' : 'stopped');
          await refreshHealth();
          return;
        }
        setSidecarState('starting');
        scheduleColdBootRetry();
      }, 800);
    };

    void (async () => {
      unlistenStatus = await tauriBridge.onSidecarStatus((info, status) => {
        if (!active) return;
        if (info && (status === 'running' || info.running)) {
          if (retryTimer !== null) {
            window.clearTimeout(retryTimer);
            retryTimer = null;
          }
          holographApi.applySidecarInfo(info);
          setSidecarState('running');
          void refreshHealth();
        } else if (status === 'starting') {
          setSidecarState('starting');
        } else if (status === 'error' || status === 'stopped') {
          if (retryTimer !== null) {
            window.clearTimeout(retryTimer);
            retryTimer = null;
          }
          setSidecarState(status === 'error' ? 'error' : 'stopped');
          void refreshHealth();
        }
      });

      unlistenInstall = await tauriBridge.onRuntimeInstallProgress((evt) => {
        if (!active) return;
        setAssetJobProgress(Math.max(0, Math.min(100, Math.round(evt.percent))));
        if (evt.message || evt.stage) {
          setAssetJobStage(evt.message || evt.stage);
          setAssetJobLogs((prev) => [...prev.slice(-150), `[${evt.component}:${evt.stage}] ${evt.message}`]);
        }
        if (evt.error) {
          setAssetJobError(evt.error);
        }
      });

      const rawStatus = await tauriBridge.getSidecarRawStatus();
      if (!active) return;
      if (rawStatus.info && (rawStatus.status === 'running' || rawStatus.info.running)) {
        holographApi.applySidecarInfo(rawStatus.info);
        await refreshHealth();
      } else if (tauriBridge.isDesktopRuntime() && rawStatus.status === 'starting') {
        setSidecarState('starting');
        const diag = await tauriBridge.getSidecarDiagnostics();
        if (active) {
          if (diag) setSidecarDiagnostics(diag);
          setHealth(createStartingHealth(diag));
          scheduleColdBootRetry();
        }
      } else {
        await refreshHealth();
      }
    })();

    return () => {
      active = false;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      unlistenStatus?.();
      unlistenInstall?.();
    };
  }, [refreshHealth]);

  const restartSidecarEngine = useCallback(async () => {
    const isZh = settings.language === 'zh-CN';
    setSidecarState('starting');
    setHealth((prev) => (prev ? { ...prev, connection: 'starting' } : createStartingHealth(sidecarDiagnostics)));
    showToast(isZh ? '正在启动 / 重启 Python 本地引擎…' : 'Starting / restarting Python sidecar…');
    try {
      await holographApi.restartSidecar();
    } catch (err) {
      showToast(err instanceof Error ? err.message : String(err));
    }
    await refreshHealth(true);
  }, [refreshHealth, settings.language, showToast, sidecarDiagnostics]);

  const openSettingsFocus = useCallback((target: 'runtime' | 'ml-pack' | 'preset-pack') => {
    setSettingsFocusTarget(target);
    setView('settings');
  }, []);

  const clearSettingsFocus = useCallback(() => {
    setSettingsFocusTarget(null);
  }, []);

  const activeDoc = useMemo(
    () => documents.find((d) => d.id === activeDocId) ?? documents[0],
    [documents, activeDocId],
  );

  const diagnostics = useMemo(
    () => [...analyzeDiagnostics(activeDoc.content), ...backendDiagnostics],
    [activeDoc.content, backendDiagnostics],
  );

  const updateSettings = useCallback((patch: Partial<AppSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  }, []);

  const updateOptions = useCallback((patch: Partial<RenderOptions>) => {
    if ('headerAlign' in patch || 'header' in patch || 'paper' in patch) {
      setHeaderBox(null);
    }
    setOptions((prev) => ({ ...prev, ...patch }));
  }, []);

  const randomizeSeed = useCallback(() => {
    setOptions((prev) => ({ ...prev, seed: Math.floor(Math.random() * 99999) + 1 }));
  }, []);

  const selectDocument = useCallback((id: string) => {
    setActiveDocId(id);
    setBackendDiagnostics([]);
  }, []);

  const updateActiveContent = useCallback(
    (content: string) => {
      setDocuments((prev) =>
        prev.map((doc) =>
          doc.id === activeDoc.id ? { ...doc, content, updatedAt: new Date().toISOString(), saved: false } : doc,
        ),
      );
    },
    [activeDoc.id],
  );

  const updateActiveTitle = useCallback(
    (title: string) => {
      setDocuments((prev) =>
        prev.map((doc) =>
          doc.id === activeDoc.id ? { ...doc, title, updatedAt: new Date().toISOString(), saved: false } : doc,
        ),
      );
    },
    [activeDoc.id],
  );

  const saveActiveDocumentNow = useCallback(() => {
    const next = documents.map((d) => ({ ...d, saved: true }));
    setDocuments(next);
    safeWriteJson(getBrowserStorage(), STORAGE_DOCS_KEY, next);
    showToast(settings.language === 'zh-CN' ? `已保存「${activeDoc.title}」` : `Saved "${activeDoc.title}"`);
  }, [activeDoc.title, documents, settings.language, showToast]);

  const createDocument = useCallback(
    (title?: string, content?: string, format: 'md' | 'tex' | 'txt' = 'md') => {
      const id = `doc-${Date.now()}`;
      const newDoc: StudioDocument = {
        id,
        title: title || (settings.language === 'zh-CN' ? '未命名作业' : 'Untitled Homework'),
        format,
        content:
          content ??
          `# 新作业\n\n1. 写出拉格朗日方程：\n\n$$\n\\frac{d}{dt}\\frac{\\partial L}{\\partial \\dot{q}_i} - \\frac{\\partial L}{\\partial q_i} = 0\n$$\n`,
        updatedAt: new Date().toISOString(),
        saved: true,
      };
      setDocuments((prev) => [newDoc, ...prev]);
      setActiveDocId(id);
    },
    [settings.language],
  );

  const createFromTemplate = useCallback(
    (templateId: string) => {
      const tpl = templates.find((c) => c.id === templateId);
      if (!tpl) return;
      createDocument(
        settings.language === 'zh-CN' ? tpl.titleZh : tpl.titleEn,
        tpl.content,
        tpl.format,
      );
      setOptions((prev) => ({
        ...prev,
        paper: tpl.recommendedPaper,
        hand: tpl.recommendedHand,
      }));
    },
    [createDocument, settings.language, templates],
  );

  const importFiles = useCallback(
    async (files: FileList | File[]) => {
      const arr = Array.from(files);
      for (const file of arr) {
        const lower = file.name.toLowerCase();
        if (!lower.endsWith('.md') && !lower.endsWith('.tex') && !lower.endsWith('.txt') && !lower.endsWith('.markdown')) {
          continue;
        }
        const text = await file.text();
        const ext = lower.endsWith('.tex') ? 'tex' : lower.endsWith('.txt') ? 'txt' : 'md';
        const stem = file.name.replace(/\.(md|markdown|tex|txt)$/i, '');
        createDocument(stem, text, ext);
      }
    },
    [createDocument],
  );

  const deleteDocument = useCallback(
    (id: string) => {
      setDocuments((prev) => {
        if (prev.length <= 1) return prev;
        const next = prev.filter((d) => d.id !== id);
        if (activeDocId === id) {
          setActiveDocId(next[0].id);
        }
        return next;
      });
    },
    [activeDocId],
  );

  const addPersonalProfile = useCallback((profile: PersonalHandProfile) => {
    setPersonalProfiles((prev) => {
      const filtered = prev.filter((p) => p.name !== profile.name);
      return [profile, ...filtered];
    });
  }, []);

  const renamePersonalProfile = useCallback(
    async (oldName: string, newName: string) => {
      const clean = newName.trim();
      if (!clean || clean === oldName) return;
      try {
        await holographApi.renameProfile(oldName, clean);
        setPersonalProfiles((prev) =>
          prev.map((p) => (p.name === oldName ? { ...p, name: clean, handKey: clean } : p)),
        );
        setOptions((prev) => (prev.hand === oldName ? { ...prev, hand: clean } : prev));
      } catch (err) {
        showToast(err instanceof Error ? err.message : String(err));
      }
    },
    [showToast],
  );

  const deletePersonalProfile = useCallback(
    async (name: string) => {
      try {
        await holographApi.deleteProfile(name);
        setPersonalProfiles((prev) => prev.filter((p) => p.name !== name));
        setOptions((prev) => (prev.hand === name ? { ...prev, hand: 'preset:neat' } : prev));
      } catch (err) {
        showToast(err instanceof Error ? err.message : String(err));
      }
    },
    [showToast],
  );

  const cancelRender = useCallback(async () => {
    const jobId = activeRenderJobIdRef.current;
    activeRenderAbortRef.current?.abort();
    if (jobId) {
      await holographApi.cancelJob(jobId);
    }
    setIsRendering(false);
    setRenderStageLabel('');
    showToast(settings.language === 'zh-CN' ? '已取消渲染任务' : 'Render cancelled');
  }, [settings.language, showToast]);

  const triggerRender = useCallback(
    async (overrideOptions?: Partial<RenderOptions>) => {
      const effectiveOptions: RenderOptions = overrideOptions
        ? { ...options, ...overrideOptions }
        : options;

      if (activeRenderAbortRef.current) {
        activeRenderAbortRef.current.abort();
      }
      const controller = new AbortController();
      activeRenderAbortRef.current = controller;
      activeRenderJobIdRef.current = null;

      setIsRendering(true);
      setRenderProgress(12);
      setRenderStageLabel(settings.language === 'zh-CN' ? '正在提交渲染任务…' : 'Submitting render job…');
      setBackendDiagnostics([]);

      try {
        const res = await holographApi.renderDocument(
          {
            title: activeDoc.title,
            format: activeDoc.format,
            content: activeDoc.content,
            options: effectiveOptions,
          },
          {
            signal: controller.signal,
            onJobStart: (jid) => {
              activeRenderJobIdRef.current = jid;
              setLastJobId(jid);
            },
            onProgress: (pct, stageLabel) => {
              setRenderProgress(Math.max(5, Math.min(98, pct)));
              if (stageLabel) setRenderStageLabel(stageLabel);
            },
          },
        );

        // Clean up previous Blob URLs before replacing
        for (const oldUrl of blobUrlsRef.current) {
          URL.revokeObjectURL(oldUrl);
        }
        blobUrlsRef.current = res.pages.map((p) => p.url).filter((u): u is string => Boolean(u));

        setLastJobId(res.jobId);
        setRenderedPages(res.pages);
        setRenderMode(res.mode);
        setLastRenderDuration(res.durationSec);
        setBackendDiagnostics(res.diagnostics);
        setHeaderBox(res.headerBox ?? null);
        if (res.headerAnchors) {
          setHeaderAnchors(res.headerAnchors);
        }
        setRenderProgress(100);
        setRenderStageLabel('');

        setHistory((prev) => [
          {
            id: res.jobId,
            docTitle: activeDoc.title,
            hand: effectiveOptions.hand,
            paper: effectiveOptions.paper,
            look: effectiveOptions.look,
            pages: res.pages.length,
            durationSec: res.durationSec,
            timestamp: new Date().toLocaleTimeString(),
            mode: res.mode,
            outputFiles: res.outputFiles,
          },
          ...prev.slice(0, 14),
        ]);
      } catch (err) {
        if (err instanceof SidecarApiError) {
          if (err.code !== 'JOB_CANCELLED') {
            setBackendDiagnostics([
              {
                id: `err-${Date.now()}`,
                severity: 'error',
                line: 1,
                message: `${err.code}: ${err.message}${err.hint ? ` (${err.hint})` : ''}`,
              },
            ]);
            showToast(err.message);
          }
        } else {
          showToast(err instanceof Error ? err.message : String(err));
        }
      } finally {
        activeRenderAbortRef.current = null;
        activeRenderJobIdRef.current = null;
        setIsRendering(false);
      }
    },
    [activeDoc, options, settings.language, showToast],
  );

  const executeExportToPath = useCallback(
    async (fmt: ExportFormat, targetPath: string) => {
      const parentDir = extractParentDir(targetPath) || settings.lastExportDir || settings.directories.outputDir;
      const tr = TRANSLATIONS[settings.language];
      try {
        const res = await holographApi.exportRendered(
          lastJobId,
          fmt,
          options.look,
          parentDir,
          activeDoc.title,
          targetPath,
        );
        if (parentDir) {
          setSettings((prev) => ({ ...prev, lastExportDir: parentDir }));
        }
        const revealTarget = res.primaryPath || res.files[0] || targetPath;
        const multiSuffix =
          res.files.length > 1
            ? settings.language === 'zh-CN'
              ? ` 等 ${res.files.length} 个文件`
              : ` (+${res.files.length - 1} files)`
            : '';
        showToast(
          `${tr.preview.exportedToast}: ${revealTarget}${multiSuffix}`,
          isTauriRuntime()
            ? {
                label: tr.preview.revealLocation,
                onClick: () => {
                  void tauriBridge.openPathInOs(revealTarget);
                },
              }
            : undefined,
        );
      } catch (err) {
        showToast(err instanceof Error ? err.message : String(err));
      }
    },
    [activeDoc.title, lastJobId, options.look, settings.directories.outputDir, settings.language, settings.lastExportDir, showToast],
  );

  const quickExportActive = useCallback(
    async (format?: ExportFormat) => {
      const fmt: ExportFormat =
        format ?? (options.look === 'pdf' ? 'pdf' : options.look === 'ipad' ? 'png' : 'jpg');
      const tr = TRANSLATIONS[settings.language];
      const defaultDir = settings.lastExportDir || settings.directories.outputDir;
      const defaultExt = fmt === 'all' ? 'pdf' : fmt;
      const defaultFilename = sanitizeExportFilename(activeDoc.title, defaultExt);

      const allFilesLabel = settings.language === 'zh-CN' ? '所有文件' : 'All Files';
      const filters: FileFilterSpec[] =
        fmt === 'pdf'
          ? [
              { name: settings.language === 'zh-CN' ? 'PDF 文档' : 'PDF Document', extensions: ['pdf'] },
              { name: allFilesLabel, extensions: ['*'] },
            ]
          : fmt === 'png'
            ? [
                { name: settings.language === 'zh-CN' ? 'PNG 图片' : 'PNG Image', extensions: ['png'] },
                { name: allFilesLabel, extensions: ['*'] },
              ]
            : fmt === 'jpg'
              ? [
                  { name: settings.language === 'zh-CN' ? 'JPEG 图片' : 'JPEG Image', extensions: ['jpg', 'jpeg'] },
                  { name: allFilesLabel, extensions: ['*'] },
                ]
              : [
                  { name: settings.language === 'zh-CN' ? 'PDF / 图片文件' : 'PDF / Images', extensions: ['pdf', 'png', 'jpg'] },
                  { name: allFilesLabel, extensions: ['*'] },
                ];

      // Path A: Native Word-style OS Save As Dialog in Tauri desktop shell
      if (isTauriRuntime()) {
        const chosenPath = await tauriBridge.saveFileDialog({
          title: tr.preview.saveAsTitle,
          defaultDir,
          defaultName: defaultFilename,
          filters,
        });
        if (!chosenPath) return; // User cancelled Save As
        await executeExportToPath(fmt, chosenPath);
        return;
      }

      // Path B1: Browser File System Access API (when supported for single-file live artifact)
      const winAny = window as unknown as {
        showSaveFilePicker?: (opts: {
          suggestedName: string;
          types?: Array<{ description: string; accept: Record<string, string[]> }>;
        }) => Promise<{
          createWritable: () => Promise<{ write: (data: Blob) => Promise<void>; close: () => Promise<void> }>;
          name?: string;
        }>;
      };
      if (typeof winAny.showSaveFilePicker === 'function' && fmt !== 'all' && renderMode === 'live') {
        try {
          const mime = fmt === 'pdf' ? 'application/pdf' : fmt === 'png' ? 'image/png' : 'image/jpeg';
          const handle = await winAny.showSaveFilePicker({
            suggestedName: defaultFilename,
            types: [{ description: filters[0].name, accept: { [mime]: filters[0].extensions.map((e) => `.${e}`) } }],
          });
          const blob = await holographApi.fetchRenderedArtifactBlob(lastJobId, fmt, options.look, 1);
          if (blob) {
            const writable = await handle.createWritable();
            await writable.write(blob);
            await writable.close();
            showToast(`${tr.preview.exportedToast}: ${handle.name || defaultFilename}`);
            return;
          }
        } catch (err) {
          if (err instanceof DOMException && err.name === 'AbortError') return;
        }
      }

      // Path B2: Clean in-app Save As modal fallback
      setSaveAsModal({
        open: true,
        format: fmt,
        defaultFilename,
        defaultDir,
      });
    },
    [
      activeDoc.title,
      executeExportToPath,
      lastJobId,
      options.look,
      renderMode,
      settings.directories.outputDir,
      settings.language,
      settings.lastExportDir,
      showToast,
    ],
  );

  const confirmBrowserSaveAs = useCallback(
    async (fileName: string, dirPath: string) => {
      if (!saveAsModal) return;
      const fmt = saveAsModal.format;
      setSaveAsModal(null);
      const sep = dirPath.includes('/') && !dirPath.includes('\\') ? '/' : '\\';
      const cleanDir = dirPath.replace(/[\\/]+$/, '');
      const targetPath = cleanDir ? `${cleanDir}${sep}${fileName}` : fileName;

      // In live mode, write via sidecar targetPath; in browser offline mode, also trigger download if blob exists
      if (health?.connection === 'live') {
        await executeExportToPath(fmt, targetPath);
        return;
      }
      // Offline browser fallback: download text/preview summary or notify
      const blob = new Blob([activeDoc.content], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = fileName;
      a.click();
      URL.revokeObjectURL(url);
      if (cleanDir) {
        setSettings((prev) => ({ ...prev, lastExportDir: cleanDir }));
      }
      showToast(`${TRANSLATIONS[settings.language].preview.exportedToast}: ${targetPath}`);
    },
    [activeDoc.content, executeExportToPath, health?.connection, saveAsModal, settings.language, showToast],
  );

  const closeSaveAsModal = useCallback(() => {
    setSaveAsModal(null);
  }, []);

  const cancelAssetJob = useCallback(async () => {
    const jid = activeAssetJobIdRef.current;
    activeAssetAbortRef.current?.abort();
    if (jid) {
      await holographApi.cancelJob(jid);
    }
    setAssetJobRunning(false);
    setActiveInstallTarget(null);
    setAssetJobStage(settings.language === 'zh-CN' ? '已取消安装任务' : 'Installation cancelled');
    showToast(settings.language === 'zh-CN' ? '已取消当前安装任务' : 'Installation cancelled');
  }, [settings.language, showToast]);

  const installPythonRuntime = useCallback(
    async (mirror?: string): Promise<boolean> => {
      const isZh = settings.language === 'zh-CN';
      if (!tauriBridge.isDesktopRuntime()) {
        const msg = isZh
          ? '一键下载 Python 运行时需在桌面端应用内执行。'
          : 'One-click Python runtime install requires the desktop application.';
        setAssetJobError(msg);
        showToast(msg);
        return false;
      }
      setActiveInstallTarget('python');
      setLastInstallTarget('python');
      setAssetJobRunning(true);
      setAssetJobError(null);
      setAssetJobProgress(5);
      setAssetJobSpeedMb(null);
      setAssetJobStage(isZh ? '正在下载并安装独立 Python 3.12 本地引擎…' : 'Installing standalone Python 3.12 engine…');
      const normalizedMirror = mirror === 'custom' ? 'cn' : mirror;
      setAssetJobLogs([`[python] Starting runtime install (mirror=${normalizedMirror || 'auto'})…`]);

      try {
        const info = await tauriBridge.installPythonRuntime(normalizedMirror);
        if (info) {
          holographApi.applySidecarInfo(info);
        }
        setAssetJobProgress(100);
        setAssetJobStage(isZh ? 'Python 本地引擎安装并启动完成' : 'Python sidecar engine ready');
        showToast(isZh ? 'Python 本地引擎已安装并启动！' : 'Python sidecar engine installed & started!');
        await refreshHealth(true);
        return true;
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        setAssetJobError(msg);
        setAssetJobLogs((prev) => [...prev.slice(-150), `[python:error] ${msg}`]);
        showToast(msg);
        await refreshHealth(true);
        return false;
      } finally {
        setAssetJobRunning(false);
        setActiveInstallTarget(null);
      }
    },
    [refreshHealth, settings.language, showToast],
  );

  const installTinytexRuntime = useCallback(
    async (mirrorMode: MirrorPreset = 'cn', customMirror?: string): Promise<boolean> => {
      const isZh = settings.language === 'zh-CN';
      const controller = new AbortController();
      activeAssetAbortRef.current = controller;
      activeAssetJobIdRef.current = null;

      setActiveInstallTarget('tinytex');
      setLastInstallTarget('tinytex');
      setAssetJobRunning(true);
      setAssetJobError(null);
      setAssetJobProgress(5);
      setAssetJobSpeedMb(null);
      setAssetJobStage(isZh ? '正在下载并配置内置 TinyTeX (XeLaTeX + 常用宏包)…' : 'Downloading & configuring bundled TinyTeX…');
      setAssetJobLogs([`[tinytex] Starting install (mirrorMode=${mirrorMode}, custom=${customMirror || 'auto'})…`]);

      try {
        if (tauriBridge.isDesktopRuntime()) {
          const mirrorArg =
            mirrorMode === 'custom'
              ? customMirror?.trim() || 'cn'
              : mirrorMode === 'official'
                ? 'official'
                : 'cn';
          const res = await tauriBridge.installTinytexRuntime(mirrorArg);
          if (res.sidecar) {
            holographApi.applySidecarInfo(res.sidecar);
          }
        } else {
          await holographApi.installTinytexViaSidecar(
            { mirrorMode, mirror: customMirror?.trim() || undefined },
            {
              signal: controller.signal,
              onJobStart: (jid) => {
                activeAssetJobIdRef.current = jid;
              },
              onProgress: (pct, stage, speed) => {
                setAssetJobProgress(pct);
                setAssetJobStage(stage);
                if (speed !== undefined) setAssetJobSpeedMb(speed);
              },
              onLog: (ln) => setAssetJobLogs((prev) => [...prev.slice(-150), ln]),
            },
          );
        }
        setAssetJobProgress(100);
        setAssetJobStage(isZh ? '内置 TinyTeX (XeLaTeX) 安装完成' : 'TinyTeX (XeLaTeX) installed');
        showToast(isZh ? '内置 TinyTeX (XeLaTeX) 安装成功！' : 'Bundled TinyTeX installed!');
        await refreshHealth(true);
        return true;
      } catch (err) {
        const msg = err instanceof SidecarApiError && err.hint ? `${err.message} ${err.hint}` : err instanceof Error ? err.message : String(err);
        if (!(err instanceof SidecarApiError && err.code === 'JOB_CANCELLED')) {
          setAssetJobError(msg);
          setAssetJobLogs((prev) => [...prev.slice(-150), `[tinytex:error] ${msg}`]);
          showToast(msg);
        }
        return false;
      } finally {
        activeAssetAbortRef.current = null;
        activeAssetJobIdRef.current = null;
        setAssetJobRunning(false);
        setActiveInstallTarget(null);
      }
    },
    [refreshHealth, settings.language, showToast],
  );

  const startPresetPackDownload = useCallback(
    async (mirrorUrl?: string, mirrorMode: MirrorPreset = 'cn'): Promise<boolean> => {
      const isZh = settings.language === 'zh-CN';
      const controller = new AbortController();
      activeAssetAbortRef.current = controller;
      activeAssetJobIdRef.current = null;

      setActiveInstallTarget('preset');
      setLastInstallTarget('preset');
      setAssetJobRunning(true);
      setAssetJobError(null);
      setAssetJobProgress(5);
      setAssetJobSpeedMb(null);
      setAssetJobStage(isZh ? '正在连接下载预设数据包 (~202 MB)…' : 'Connecting to download preset pack (~202 MB)…');
      setAssetJobLogs([`[preset-pack] action=download mirrorMode=${mirrorMode} url=${mirrorUrl || 'auto'}`]);

      try {
        await holographApi.installPresetPack(
          { action: 'download', url: mirrorUrl, mirrorMode },
          {
            signal: controller.signal,
            onJobStart: (jid) => {
              activeAssetJobIdRef.current = jid;
            },
            onProgress: (pct, stage, speed) => {
              setAssetJobProgress(pct);
              setAssetJobStage(stage);
              if (speed !== undefined) setAssetJobSpeedMb(speed);
            },
            onLog: (ln) => setAssetJobLogs((prev) => [...prev.slice(-150), ln]),
          },
        );
        setAssetJobProgress(100);
        showToast(isZh ? '预设数据包已下载并校验完成！' : 'Preset pack installed & SHA-256 verified!');
        await refreshHealth(true);
        return true;
      } catch (err) {
        const msg = err instanceof SidecarApiError && err.hint ? `${err.message} ${err.hint}` : err instanceof Error ? err.message : String(err);
        if (!(err instanceof SidecarApiError && err.code === 'JOB_CANCELLED')) {
          setAssetJobError(msg);
          setAssetJobLogs((prev) => [...prev.slice(-150), `[preset-pack:error] ${msg}`]);
          showToast(msg);
        }
        return false;
      } finally {
        activeAssetAbortRef.current = null;
        activeAssetJobIdRef.current = null;
        setAssetJobRunning(false);
        setActiveInstallTarget(null);
      }
    },
    [refreshHealth, settings.language, showToast],
  );

  const importPresetPackFile = useCallback(
    async (explicitPath?: string): Promise<boolean> => {
      const isZh = settings.language === 'zh-CN';
      let path = explicitPath;
      if (!path) {
        const picked = await tauriBridge.pickFiles({
          title: isZh ? '选择 holograph-data-v1.tar.gz' : 'Select holograph-data-v1.tar.gz',
          multiple: false,
          filters: [{ name: 'Gzip Tar Archive', extensions: ['gz', 'tgz', 'tar'] }],
        });
        path = picked?.[0];
      }
      if (!path) return false;

      const controller = new AbortController();
      activeAssetAbortRef.current = controller;
      activeAssetJobIdRef.current = null;

      setActiveInstallTarget('preset');
      setLastInstallTarget('preset');
      setAssetJobRunning(true);
      setAssetJobError(null);
      setAssetJobProgress(10);
      setAssetJobSpeedMb(null);
      setAssetJobStage(isZh ? '正在校验并解压离线数据包…' : 'Verifying & extracting offline tarball…');
      setAssetJobLogs([`[preset-pack] action=import_file path=${path}`]);

      try {
        await holographApi.installPresetPack(
          { action: 'import_file', filePath: path },
          {
            signal: controller.signal,
            onJobStart: (jid) => {
              activeAssetJobIdRef.current = jid;
            },
            onProgress: (pct, stage) => {
              setAssetJobProgress(pct);
              setAssetJobStage(stage);
            },
            onLog: (ln) => setAssetJobLogs((prev) => [...prev.slice(-150), ln]),
          },
        );
        setAssetJobProgress(100);
        showToast(isZh ? '离线数据包导入成功！' : 'Offline preset pack imported!');
        await refreshHealth(true);
        return true;
      } catch (err) {
        const msg = err instanceof SidecarApiError && err.hint ? `${err.message} ${err.hint}` : err instanceof Error ? err.message : String(err);
        if (!(err instanceof SidecarApiError && err.code === 'JOB_CANCELLED')) {
          setAssetJobError(msg);
          setAssetJobLogs((prev) => [...prev.slice(-150), `[preset-pack:error] ${msg}`]);
          showToast(msg);
        }
        return false;
      } finally {
        activeAssetAbortRef.current = null;
        activeAssetJobIdRef.current = null;
        setAssetJobRunning(false);
        setActiveInstallTarget(null);
      }
    },
    [refreshHealth, settings.language, showToast],
  );

  const installMlExtensionPack = useCallback(
    async (opts?: {
      action?: 'install_all' | 'download_models' | 'install_torch_cuda';
      mirrorMode?: MirrorPreset;
      pypiIndexUrl?: string;
      cudaIndexUrl?: string;
      modelsUrl?: string;
    }): Promise<boolean> => {
      const isZh = settings.language === 'zh-CN';
      const action = opts?.action ?? 'install_all';
      const mirrorMode = opts?.mirrorMode ?? 'cn';

      if (health?.connection !== 'live') {
        const msg = isZh
          ? 'Python 本地引擎尚未运行，请先点击上方“立即启动”或“一键下载安装 / 修复引擎”。'
          : 'Local Python Sidecar is offline. Start or install the Python engine above first.';
        setAssetJobError(msg);
        showToast(msg);
        return false;
      }

      const controller = new AbortController();
      activeAssetAbortRef.current = controller;
      activeAssetJobIdRef.current = null;

      setActiveInstallTarget('ml');
      setLastInstallTarget('ml');
      setAssetJobRunning(true);
      setAssetJobError(null);
      setAssetJobProgress(4);
      setAssetJobSpeedMb(null);
      setAssetJobStage(isZh ? '正在准备安装个人字迹训练扩展包 (PyTorch CUDA + SDT)…' : 'Preparing ML extension pack install (PyTorch CUDA + SDT)…');
      setAssetJobLogs([`[ml-pack] action=${action} mirrorMode=${mirrorMode}`]);

      try {
        await holographApi.manageMlPack(
          {
            action,
            mirrorMode,
            pypiIndexUrl: opts?.pypiIndexUrl,
            cudaIndexUrl: opts?.cudaIndexUrl,
            modelsUrl: opts?.modelsUrl,
          },
          {
            signal: controller.signal,
            onJobStart: (jid) => {
              activeAssetJobIdRef.current = jid;
            },
            onProgress: (pct, stage, speed) => {
              setAssetJobProgress(pct);
              setAssetJobStage(stage);
              if (speed !== undefined) setAssetJobSpeedMb(speed);
            },
            onLog: (ln) => setAssetJobLogs((prev) => [...prev.slice(-180), ln]),
          },
        );
        setAssetJobProgress(100);
        setAssetJobStage(isZh ? '个人字迹训练扩展包已就绪！' : 'Personal handwriting ML pack ready!');
        showToast(isZh ? '个人字迹训练扩展包安装完成！' : 'ML extension pack installed successfully!');
        await refreshHealth(true);
        return true;
      } catch (err) {
        const msg = err instanceof SidecarApiError && err.hint ? `${err.message} ${err.hint}` : err instanceof Error ? err.message : String(err);
        if (!(err instanceof SidecarApiError && err.code === 'JOB_CANCELLED')) {
          setAssetJobError(msg);
          setAssetJobLogs((prev) => [...prev.slice(-180), `[ml-pack:error] ${msg}`]);
          showToast(msg);
        }
        return false;
      } finally {
        activeAssetAbortRef.current = null;
        activeAssetJobIdRef.current = null;
        setAssetJobRunning(false);
        setActiveInstallTarget(null);
      }
    },
    [health?.connection, refreshHealth, settings.language, showToast],
  );

  const installAllMissingComponents = useCallback(
    async (mirrorMode: MirrorPreset = 'cn') => {
      const isZh = settings.language === 'zh-CN';
      const safeRuntimeMirror = mirrorMode === 'official' ? 'official' : 'cn';
      let current = await refreshHealth(true);

      if (current.connection !== 'live') {
        const okPy = await installPythonRuntime(safeRuntimeMirror);
        if (!okPy) return;
        current = await refreshHealth(true);
      }
      if (!current.xelatex.healthy) {
        const okTex = await installTinytexRuntime(safeRuntimeMirror);
        if (!okTex) return;
        current = await refreshHealth(true);
      }
      if (!current.presetPack.installed) {
        const okData = await startPresetPackDownload(undefined, mirrorMode);
        if (!okData) return;
      }
      showToast(isZh ? '全部核心运行组件已安装就绪！' : 'All core runtime components are ready!');
    },
    [installPythonRuntime, installTinytexRuntime, refreshHealth, settings.language, showToast, startPresetPackDownload],
  );

  const t = TRANSLATIONS[settings.language];

  const value: StudioContextValue = {
    view,
    setView,
    sidebarOpen,
    setSidebarOpen,
    inspectorOpen,
    setInspectorOpen,
    settings,
    updateSettings,
    resolvedTheme,
    t,
    documents,
    activeDoc,
    templates,
    papers,
    selectDocument,
    updateActiveContent,
    updateActiveTitle,
    saveActiveDocumentNow,
    createDocument,
    createFromTemplate,
    importFiles,
    deleteDocument,
    diagnostics,
    options,
    updateOptions,
    randomizeSeed,
    headerBox,
    headerAnchors,
    presets,
    personalProfiles,
    addPersonalProfile,
    renamePersonalProfile,
    deletePersonalProfile,
    isRendering,
    renderProgress,
    renderStageLabel,
    lastJobId,
    renderedPages,
    renderMode,
    lastRenderDuration,
    history,
    triggerRender,
    cancelRender,
    quickExportActive,
    saveAsModal,
    confirmBrowserSaveAs,
    closeSaveAsModal,
    health,
    sidecarState,
    sidecarDiagnostics,
    refreshHealth,
    restartSidecarEngine,
    settingsFocusTarget,
    openSettingsFocus,
    clearSettingsFocus,
    firstRunDismissed,
    dismissFirstRunBanner: () => setFirstRunDismissed(true),
    activeInstallTarget,
    lastInstallTarget,
    assetJobRunning,
    assetJobProgress,
    assetJobStage,
    assetJobSpeedMb,
    assetJobLogs,
    assetJobError,
    cancelAssetJob,
    installPythonRuntime,
    installTinytexRuntime,
    startPresetPackDownload,
    importPresetPackFile,
    installMlExtensionPack,
    installAllMissingComponents,
    toast,
    showToast,
  };

  return <StudioContext.Provider value={value}>{children}</StudioContext.Provider>;
};

export function useStudio(): StudioContextValue {
  const ctx = useContext(StudioContext);
  if (!ctx) throw new Error('useStudio must be used inside StudioProvider');
  return ctx;
}
