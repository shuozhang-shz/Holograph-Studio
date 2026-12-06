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
import { holographApi, SidecarApiError } from '../services/holographApi';
import { isTauriRuntime, tauriBridge, type FileFilterSpec } from '../services/tauriBridge';
import type {
  AppSettings,
  AppView,
  EditorDiagnostic,
  ExportFormat,
  HeaderAnchors,
  HeaderBox,
  PaperTemplate,
  PersonalHandProfile,
  PresetHandInfo,
  RenderedPage,
  RenderHistoryItem,
  RenderOptions,
  ResolvedTheme,
  RuntimeHealth,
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
  refreshHealth: () => Promise<void>;
  restartSidecarEngine: () => Promise<void>;

  firstRunDismissed: boolean;
  dismissFirstRunBanner: () => void;
  assetJobRunning: boolean;
  assetJobProgress: number;
  assetJobStage: string;
  assetJobSpeedMb: number | null;
  assetJobLogs: string[];
  startPresetPackDownload: (mirrorUrl?: string) => Promise<void>;
  importPresetPackFile: (explicitPath?: string) => Promise<void>;
  installMlExtensionPack: (action?: 'download_models' | 'install_torch_cuda') => Promise<void>;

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
  const blobUrlsRef = useRef<string[]>([]);

  const [health, setHealth] = useState<RuntimeHealth | null>(null);
  const [firstRunDismissed, setFirstRunDismissed] = useState(false);

  const [assetJobRunning, setAssetJobRunning] = useState(false);
  const [assetJobProgress, setAssetJobProgress] = useState(0);
  const [assetJobStage, setAssetJobStage] = useState('');
  const [assetJobSpeedMb, setAssetJobSpeedMb] = useState<number | null>(null);
  const [assetJobLogs, setAssetJobLogs] = useState<string[]>([]);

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

  const refreshHealth = useCallback(async () => {
    const [h, bootstrap] = await Promise.all([
      holographApi.checkHealth(),
      tauriBridge.getBootstrapConfig(),
    ]);
    setHealth(h);

    if (h.connection === 'live') {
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
    } else if (bootstrap?.dataRoot) {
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
  }, []);

  useEffect(() => {
    let active = true;
    let unlisten: (() => void) | null = null;
    let retryTimer: number | null = null;
    let retryCount = 0;

    const scheduleColdBootRetry = () => {
      if (!active || !tauriBridge.isDesktopRuntime() || retryCount >= 25) return;
      retryCount += 1;
      retryTimer = window.setTimeout(async () => {
        if (!active) return;
        const info = await tauriBridge.getSidecarInfo();
        if (!active) return;
        if (info) {
          holographApi.applySidecarInfo(info);
          await refreshHealth();
        } else {
          scheduleColdBootRetry();
        }
      }, 600);
    };

    void (async () => {
      unlisten = await tauriBridge.onSidecarStatus((info, status) => {
        if (!active) return;
        if (info && (status === 'running' || info.running)) {
          if (retryTimer !== null) {
            window.clearTimeout(retryTimer);
            retryTimer = null;
          }
          holographApi.applySidecarInfo(info);
          void refreshHealth();
        }
      });

      const initialInfo = await tauriBridge.getSidecarInfo();
      if (!active) return;
      if (initialInfo) {
        holographApi.applySidecarInfo(initialInfo);
        await refreshHealth();
      } else {
        await refreshHealth();
        scheduleColdBootRetry();
      }
    })();

    return () => {
      active = false;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      unlisten?.();
    };
  }, [refreshHealth]);

  const restartSidecarEngine = useCallback(async () => {
    const isZh = settings.language === 'zh-CN';
    showToast(isZh ? '正在重启 Python Sidecar 引擎…' : 'Restarting Python sidecar…');
    await holographApi.restartSidecar();
    await refreshHealth();
    showToast(isZh ? 'Sidecar 状态已刷新' : 'Sidecar status refreshed');
  }, [refreshHealth, settings.language, showToast]);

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

  const startPresetPackDownload = useCallback(
    async (mirrorUrl?: string) => {
      const isZh = settings.language === 'zh-CN';
      setAssetJobRunning(true);
      setAssetJobProgress(5);
      setAssetJobSpeedMb(null);
      setAssetJobStage(isZh ? '正在连接下载预设数据包…' : 'Connecting to download preset pack…');
      setAssetJobLogs([`[preset-pack] action=download url=${mirrorUrl || 'default GitHub Releases'}`]);

      try {
        const res = await holographApi.installPresetPack(
          { action: 'download', url: mirrorUrl },
          {
            onProgress: (pct, stage, speed) => {
              setAssetJobProgress(pct);
              setAssetJobStage(stage);
              if (speed !== undefined) setAssetJobSpeedMb(speed);
            },
            onLog: (ln) => setAssetJobLogs((prev) => [...prev.slice(-80), ln]),
          },
        );
        if (res.simulated) {
          showToast(
            isZh
              ? '当前为离线模拟模式，请先启动 Python Sidecar 后下载 202 MB 数据包'
              : 'Offline mode: start Python sidecar to download the 202 MB preset pack',
          );
        } else {
          setAssetJobProgress(100);
          showToast(isZh ? '预设数据包已下载并校验完成！' : 'Preset pack installed & SHA-256 verified!');
          await refreshHealth();
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : String(err));
      } finally {
        setAssetJobRunning(false);
      }
    },
    [refreshHealth, settings.language, showToast],
  );

  const importPresetPackFile = useCallback(
    async (explicitPath?: string) => {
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
      if (!path) return;

      setAssetJobRunning(true);
      setAssetJobProgress(10);
      setAssetJobStage(isZh ? '正在校验并解压离线数据包…' : 'Verifying & extracting offline tarball…');
      setAssetJobLogs([`[preset-pack] action=import_file path=${path}`]);

      try {
        const res = await holographApi.installPresetPack(
          { action: 'import_file', filePath: path },
          {
            onProgress: (pct, stage) => {
              setAssetJobProgress(pct);
              setAssetJobStage(stage);
            },
            onLog: (ln) => setAssetJobLogs((prev) => [...prev.slice(-80), ln]),
          },
        );
        if (res.simulated) {
          showToast(isZh ? `已选中离线包：${path}` : `Selected archive: ${path}`);
        } else {
          setAssetJobProgress(100);
          showToast(isZh ? '离线数据包导入成功！' : 'Offline preset pack imported!');
          await refreshHealth();
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : String(err));
      } finally {
        setAssetJobRunning(false);
      }
    },
    [refreshHealth, settings.language, showToast],
  );

  const installMlExtensionPack = useCallback(
    async (action: 'download_models' | 'install_torch_cuda' = 'install_torch_cuda') => {
      const isZh = settings.language === 'zh-CN';
      setAssetJobRunning(true);
      setAssetJobProgress(8);
      setAssetJobStage(isZh ? '正在配置个人字迹训练扩展包…' : 'Installing optional ML extension pack…');
      setAssetJobLogs([`[ml-pack] action=${action}`]);

      try {
        const res = await holographApi.manageMlPack(
          { action },
          {
            onProgress: (pct, stage) => {
              setAssetJobProgress(pct);
              setAssetJobStage(stage);
            },
            onLog: (ln) => setAssetJobLogs((prev) => [...prev.slice(-80), ln]),
          },
        );
        if (res.simulated) {
          showToast(
            isZh
              ? '按需训练扩展包将安装至自定义数据目录（连接 Sidecar 后执行）'
              : 'Optional ML pack installs into your custom Data Root once sidecar is live',
          );
        } else {
          setAssetJobProgress(100);
          showToast(isZh ? '训练扩展包配置完成' : 'ML extension pack ready');
          await refreshHealth();
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : String(err));
      } finally {
        setAssetJobRunning(false);
      }
    },
    [refreshHealth, settings.language, showToast],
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
    refreshHealth,
    restartSidecarEngine,
    firstRunDismissed,
    dismissFirstRunBanner: () => setFirstRunDismissed(true),
    assetJobRunning,
    assetJobProgress,
    assetJobStage,
    assetJobSpeedMb,
    assetJobLogs,
    startPresetPackDownload,
    importPresetPackFile,
    installMlExtensionPack,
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
