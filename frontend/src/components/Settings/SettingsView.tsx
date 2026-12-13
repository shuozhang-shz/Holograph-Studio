import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Cpu,
  Download,
  ExternalLink,
  FileArchive,
  FolderOpen,
  HardDrive,
  Loader2,
  Monitor,
  Moon,
  Palette,
  Play,
  RefreshCw,
  RotateCcw,
  Scale,
  Server,
  Sparkles,
  Square,
  Sun,
  Terminal,
  Trash2,
  Wrench,
} from 'lucide-react';
import { holographApi } from '../../services/holographApi';
import { isTauriRuntime, tauriBridge } from '../../services/tauriBridge';
import { useStudio } from '../../state/StudioContext';
import type { MirrorPreset, StorageDirectories, ThemePreference } from '../../types/holograph';

type SettingsTab = 'runtime' | 'storage' | 'appearance' | 'licenses';

const BIBTEX_CITATION = `@software{holograph2026,
  title  = {Holograph: LaTeX solutions, handwritten},
  author = {Sun, Feynman},
  year   = {2026},
  url    = {https://github.com/Feynman724/holograph}
}`;

export const SettingsView: React.FC = () => {
  const {
    t,
    settings,
    updateSettings,
    health,
    sidecarState,
    sidecarDiagnostics,
    refreshHealth,
    restartSidecarEngine,
    settingsFocusTarget,
    clearSettingsFocus,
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
    showToast,
  } = useStudio();
  const isZh = settings.language === 'zh-CN';

  const [tab, setTab] = useState<SettingsTab>('runtime');
  const [presetMirrorMode, setPresetMirrorMode] = useState<MirrorPreset>('cn');
  const [presetCustomUrl, setPresetCustomUrl] = useState('');
  const [mlMirrorMode, setMlMirrorMode] = useState<MirrorPreset>('cn');
  const [mlCustomPypi, setMlCustomPypi] = useState('');
  const [mlCustomModelsUrl, setMlCustomModelsUrl] = useState('');
  const [showSidecarDiag, setShowSidecarDiag] = useState(false);
  const [showInstallLogs, setShowInstallLogs] = useState(true);
  const [dirs, setDirs] = useState<StorageDirectories>(settings.directories);
  const [copiedBib, setCopiedBib] = useState(false);

  const tarInputRef = useRef<HTMLInputElement>(null);
  const mlCardRef = useRef<HTMLDivElement>(null);
  const presetCardRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setDirs(settings.directories);
  }, [settings.directories]);

  useEffect(() => {
    if (!settingsFocusTarget) return;
    setTab('runtime');
    const timer = window.setTimeout(() => {
      if (settingsFocusTarget === 'ml-pack') {
        mlCardRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      } else if (settingsFocusTarget === 'preset-pack') {
        presetCardRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      clearSettingsFocus();
    }, 120);
    return () => window.clearTimeout(timer);
  }, [clearSettingsFocus, settingsFocusTarget]);

  const isLive = health?.connection === 'live';
  const isStarting = !isLive && (sidecarState === 'starting' || health?.connection === 'starting');
  const isSidecarError = !isLive && (sidecarState === 'error' || Boolean(sidecarDiagnostics?.error));
  const safeRuntimeMirror: 'cn' | 'official' = presetMirrorMode === 'official' ? 'official' : 'cn';
  const hasMissingCore =
    !isStarting &&
    (!isLive || !health?.xelatex.healthy || !health?.presetPack.installed);

  const handleBrowse = async (
    field: keyof Pick<StorageDirectories, 'dataRoot' | 'modelsDir' | 'cacheDir' | 'outputDir'>,
  ) => {
    const picked = await tauriBridge.pickDirectory(dirs[field]);
    if (picked) {
      setDirs((prev) => ({ ...prev, [field]: picked }));
    } else if (!isTauriRuntime()) {
      showToast(isZh ? '浏览器预览模式下请直接编辑路径框' : 'Edit path directly when running outside Tauri desktop shell');
    }
  };

  const handleOpenInOs = async (path: string) => {
    const opened = await tauriBridge.openPathInOs(path, false);
    if (!opened) {
      showToast(isZh ? `目录路径：${path}` : `Path: ${path}`);
    }
  };

  const handleSaveDirs = async () => {
    try {
      await holographApi.saveStorageDirectories(dirs);
      updateSettings({ directories: dirs });
      showToast(t.settings.pathsSaved);
      await refreshHealth();
    } catch (err) {
      showToast(err instanceof Error ? err.message : String(err));
    }
  };

  const handleClearCache = async () => {
    const ok = await holographApi.clearCache(['texmath', 'figures', 'renders']);
    showToast(
      ok
        ? isZh
          ? '已清理 XeLaTeX 公式、图形与渲染缓存'
          : 'Cleared TeX, figure, and render caches'
        : isZh
          ? '当前离线，连接 Sidecar 后可清理磁盘缓存'
          : 'Connect sidecar to clear disk caches',
    );
  };

  const handleOfflineTarClick = async () => {
    if (isTauriRuntime()) {
      await importPresetPackFile();
    } else {
      tarInputRef.current?.click();
    }
  };

  const handleCopyBibtex = async () => {
    try {
      await navigator.clipboard.writeText(BIBTEX_CITATION);
      setCopiedBib(true);
      window.setTimeout(() => setCopiedBib(false), 2000);
    } catch {
      showToast(t.settings.copied);
    }
  };

  const triggerMlInstall = () => {
    setShowInstallLogs(true);
    void installMlExtensionPack({
      action: 'install_all',
      mirrorMode: mlMirrorMode,
      pypiIndexUrl: mlMirrorMode === 'custom' ? mlCustomPypi.trim() || undefined : undefined,
      modelsUrl: mlMirrorMode === 'custom' ? mlCustomModelsUrl.trim() || undefined : undefined,
    });
  };

  const renderInstallProgressPanel = (showRetryFor?: () => void) => {
    if (!assetJobRunning && assetJobLogs.length === 0 && !assetJobError) return null;
    return (
      <div
        style={{
          marginTop: 14,
          padding: 12,
          borderRadius: 'var(--radius-md)',
          background: 'var(--bg-app)',
          border: '1px solid var(--border-subtle)',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 6 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 500 }}>
            {assetJobRunning && <Loader2 size={13} className="spin-icon" style={{ color: 'var(--accent)' }} />}
            <span>{assetJobStage || (isZh ? '正在执行安装任务…' : 'Running installer…')}</span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontVariantNumeric: 'tabular-nums', fontSize: 12 }}>
              {assetJobProgress}%
              {assetJobSpeedMb !== null ? ` · ${assetJobSpeedMb.toFixed(1)} MB/s` : ''}
            </span>
            {assetJobRunning && (
              <button
                type="button"
                className="btn btn-danger-ghost btn-sm"
                style={{ height: 22, padding: '0 7px', fontSize: 11 }}
                onClick={() => void cancelAssetJob()}
              >
                <Square size={10} fill="currentColor" />
                <span>{t.settings.cancelInstall}</span>
              </button>
            )}
          </div>
        </div>

        <div className="render-progress-track" style={{ width: '100%', height: 6 }}>
          <div className="render-progress-bar" style={{ width: `${assetJobProgress}%` }} />
        </div>

        {assetJobError && (
          <div className="error-callout">
            <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6 }}>
                <AlertTriangle size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                <span>{assetJobError}</span>
              </div>
              {showRetryFor && !assetJobRunning && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={showRetryFor}>
                  <RotateCcw size={12} />
                  <span>{t.settings.retryInstall}</span>
                </button>
              )}
            </div>
          </div>
        )}

        {assetJobLogs.length > 0 && (
          <div style={{ marginTop: 8 }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ padding: '0 4px', fontSize: 11 }}
              onClick={() => setShowInstallLogs((v) => !v)}
            >
              {showInstallLogs ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
              <span>{showInstallLogs ? t.settings.hideInstallLogs : t.settings.showInstallLogs}</span>
            </button>
            {showInstallLogs && (
              <div className="log-console" style={{ maxHeight: 150, marginTop: 4 }}>
                {assetJobLogs.map((ln, idx) => (
                  <div key={idx}>{ln}</div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="settings-shell">
      <aside className="settings-nav">
        <div style={{ padding: '4px 12px 12px', fontSize: 15, fontWeight: 650 }}>
          {t.settings.title}
        </div>
        <button
          type="button"
          className={`settings-nav-btn ${tab === 'runtime' ? 'active' : ''}`}
          onClick={() => setTab('runtime')}
        >
          <Activity size={15} />
          <span>{t.settings.tabRuntime}</span>
        </button>
        <button
          type="button"
          className={`settings-nav-btn ${tab === 'storage' ? 'active' : ''}`}
          onClick={() => setTab('storage')}
        >
          <HardDrive size={15} />
          <span>{t.settings.tabStorage}</span>
        </button>
        <button
          type="button"
          className={`settings-nav-btn ${tab === 'appearance' ? 'active' : ''}`}
          onClick={() => setTab('appearance')}
        >
          <Palette size={15} />
          <span>{t.settings.tabAppearance}</span>
        </button>
        <button
          type="button"
          className={`settings-nav-btn ${tab === 'licenses' ? 'active' : ''}`}
          onClick={() => setTab('licenses')}
        >
          <Scale size={15} />
          <span>{t.settings.tabLicenses}</span>
        </button>
      </aside>

      <main className="page-view">
        <div className="page-container" style={{ maxWidth: 940 }}>
          {/* TAB 1: RUNTIME & ASSETS */}
          {tab === 'runtime' && (
            <>
              <div className="page-header">
                <div>
                  <h1 className="page-title">{t.settings.runtimeHeading}</h1>
                  <p className="page-subtitle">{t.settings.runtimeSubtitle}</p>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {hasMissingCore && (
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={assetJobRunning}
                      onClick={() => void installAllMissingComponents(presetMirrorMode)}
                    >
                      {assetJobRunning ? <Loader2 size={14} className="spin-icon" /> : <Sparkles size={14} />}
                      <span>{assetJobRunning ? t.settings.installingAll : t.settings.installAllMissing}</span>
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={assetJobRunning}
                    onClick={() => void restartSidecarEngine()}
                  >
                    <RotateCcw size={14} />
                    <span>{t.settings.restartSidecar}</span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => {
                      void refreshHealth(true);
                      showToast(isZh ? '已刷新运行环境状态' : 'Runtime health refreshed');
                    }}
                  >
                    <RefreshCw size={14} />
                    <span>{t.settings.recheckHealth}</span>
                  </button>
                </div>
              </div>

              <div className="health-grid">
                {/* 1. Python Sidecar Card */}
                <div className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                      <Server size={16} style={{ color: 'var(--accent)' }} />
                      <span>{t.settings.cardSidecar}</span>
                    </div>
                    {isLive ? (
                      <span className="badge badge-success">{t.settings.statusHealthy}</span>
                    ) : isStarting ? (
                      <span className="badge badge-info">
                        <Loader2 size={11} className="spin-icon" />
                        <span>{t.settings.statusStarting}</span>
                      </span>
                    ) : isSidecarError ? (
                      <span className="badge badge-danger">{t.settings.statusError}</span>
                    ) : (
                      <span className="badge badge-warning">{t.settings.statusMissing}</span>
                    )}
                  </div>

                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 8 }}>
                    {isZh ? health?.sidecar.detailZh : health?.sidecar.detailEn}
                  </div>

                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-tertiary)', marginBottom: 10 }}>
                    {isLive && health?.endpoint && <div>Endpoint: {health.endpoint}</div>}
                    <div>Runtime: {health?.sidecar.version || 'Python 3.12'}</div>
                    {(health?.sidecar.path || sidecarDiagnostics?.pythonPath) && (
                      <div style={{ wordBreak: 'break-all' }}>
                        Path: {health?.sidecar.path || sidecarDiagnostics?.pythonPath}
                      </div>
                    )}
                  </div>

                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {!isLive && (
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={assetJobRunning || isStarting}
                        onClick={() => void restartSidecarEngine()}
                      >
                        <Play size={12} fill="currentColor" />
                        <span>{t.settings.startEngineNow}</span>
                      </button>
                    )}
                    {isTauriRuntime() && (!isLive || isSidecarError) && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={assetJobRunning}
                        onClick={() => void installPythonRuntime(safeRuntimeMirror)}
                      >
                        <Wrench size={12} />
                        <span>{t.settings.installRepairPython}</span>
                      </button>
                    )}
                    {(sidecarDiagnostics?.error || (sidecarDiagnostics?.lastStderr?.length ?? 0) > 0) && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => setShowSidecarDiag((v) => !v)}
                      >
                        {showSidecarDiag ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                        <span>{showSidecarDiag ? t.settings.hideDiagnostics : t.settings.viewDiagnostics}</span>
                      </button>
                    )}
                  </div>

                  {showSidecarDiag && sidecarDiagnostics && (
                    <div className="log-console" style={{ maxHeight: 130, marginTop: 8 }}>
                      {sidecarDiagnostics.error && (
                        <div style={{ color: '#f87171' }}>[error] {sidecarDiagnostics.error}</div>
                      )}
                      {sidecarDiagnostics.resourceDir && <div>resourceDir: {sidecarDiagnostics.resourceDir}</div>}
                      {sidecarDiagnostics.dataRoot && <div>dataRoot: {sidecarDiagnostics.dataRoot}</div>}
                      {sidecarDiagnostics.lastStderr.map((ln, i) => (
                        <div key={i}>{ln}</div>
                      ))}
                    </div>
                  )}

                  {(activeInstallTarget === 'python' || (!activeInstallTarget && lastInstallTarget === 'python')) &&
                    renderInstallProgressPanel(() => void installPythonRuntime(safeRuntimeMirror))}
                </div>

                {/* 2. Bundled XeLaTeX / TinyTeX Card */}
                <div className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                      <Terminal size={16} style={{ color: 'var(--accent)' }} />
                      <span>{t.settings.cardTex}</span>
                    </div>
                    {health?.xelatex.healthy ? (
                      <span className="badge badge-success">{t.settings.statusHealthy}</span>
                    ) : isStarting ? (
                      <span className="badge badge-info">
                        <Loader2 size={11} className="spin-icon" />
                        <span>{t.settings.statusStarting}</span>
                      </span>
                    ) : (
                      <span className="badge badge-warning">{t.settings.statusMissing}</span>
                    )}
                  </div>

                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 8 }}>
                    {isZh ? health?.xelatex.detailZh : health?.xelatex.detailEn}
                  </div>

                  {health?.xelatex.path && (
                    <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-tertiary)', marginBottom: 8, wordBreak: 'break-all' }}>
                      FN_TEXBIN: {health.xelatex.path}
                    </div>
                  )}

                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 10 }}>
                    {(health?.xelatex.packagesVerified ?? ['amsmath', 'ctex', 'tikz', 'circuitikz']).map((pkg) => (
                      <span key={pkg} className="format-badge">
                        {pkg}
                      </span>
                    ))}
                  </div>

                  {!health?.xelatex.healthy && !isStarting && (
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={assetJobRunning}
                      onClick={() => void installTinytexRuntime(safeRuntimeMirror)}
                    >
                      {assetJobRunning && activeInstallTarget === 'tinytex' ? (
                        <Loader2 size={12} className="spin-icon" />
                      ) : (
                        <Download size={12} />
                      )}
                      <span>{t.settings.installTinytexBtn}</span>
                    </button>
                  )}

                  {(activeInstallTarget === 'tinytex' || (!activeInstallTarget && lastInstallTarget === 'tinytex')) &&
                    renderInstallProgressPanel(() => void installTinytexRuntime(safeRuntimeMirror))}
                </div>

                {/* 3. 202 MB Preset Data Pack Card */}
                <div
                  ref={presetCardRef}
                  className={`card ${settingsFocusTarget === 'preset-pack' ? 'card-highlight-ring' : ''}`}
                  style={{ gridColumn: '1 / -1' }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                      <FileArchive size={16} style={{ color: 'var(--accent)' }} />
                      <span>{t.settings.cardPresetPack}</span>
                    </div>
                    <span className={`badge ${health?.presetPack.installed ? 'badge-success' : 'badge-warning'}`}>
                      {health?.presetPack.installed
                        ? `${health.presetPack.presetsInstalled}/${health.presetPack.presetsTotal} Ready`
                        : t.settings.statusMissing}
                    </span>
                  </div>
                  <p style={{ margin: '0 0 10px', fontSize: 12.5, color: 'var(--text-secondary)' }}>
                    {isZh ? health?.presetPack.detailZh : health?.presetPack.detailEn}
                  </p>

                  {!isLive && (
                    <div
                      style={{
                        marginBottom: 10,
                        padding: '8px 10px',
                        borderRadius: 'var(--radius-sm)',
                        background: 'var(--warning-soft)',
                        color: 'var(--warning)',
                        fontSize: 12,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                      }}
                    >
                      <span>{t.settings.sidecarRequiredHint}</span>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={assetJobRunning}
                        onClick={() => void restartSidecarEngine()}
                      >
                        {t.settings.startEngineNow}
                      </button>
                    </div>
                  )}

                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                    <select
                      className="studio-select"
                      style={{ width: 200 }}
                      value={presetMirrorMode}
                      onChange={(e) => setPresetMirrorMode(e.target.value as MirrorPreset)}
                      aria-label={t.settings.mirrorLabel}
                    >
                      <option value="cn">{t.settings.mirrorCn}</option>
                      <option value="official">{t.settings.mirrorOfficial}</option>
                      <option value="custom">{t.settings.mirrorCustom}</option>
                    </select>

                    {presetMirrorMode === 'custom' && (
                      <input
                        type="text"
                        className="studio-input"
                        style={{ flex: 1, minWidth: 220 }}
                        value={presetCustomUrl}
                        placeholder={t.settings.mirrorPlaceholder}
                        onChange={(e) => setPresetCustomUrl(e.target.value)}
                      />
                    )}

                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={assetJobRunning || !isLive}
                      onClick={() =>
                        void startPresetPackDownload(
                          presetMirrorMode === 'custom' ? presetCustomUrl.trim() || undefined : undefined,
                          presetMirrorMode,
                        )
                      }
                    >
                      {assetJobRunning && activeInstallTarget === 'preset' ? (
                        <Loader2 size={14} className="spin-icon" />
                      ) : (
                        <Download size={14} />
                      )}
                      <span>{t.settings.downloadOnline}</span>
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={assetJobRunning || !isLive}
                      onClick={() => void handleOfflineTarClick()}
                    >
                      <FolderOpen size={14} />
                      <span>{t.settings.importOffline}</span>
                    </button>
                    <input
                      ref={tarInputRef}
                      type="file"
                      accept=".tar.gz,.tgz"
                      hidden
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) {
                          void importPresetPackFile(f.name);
                        }
                        e.target.value = '';
                      }}
                    />
                  </div>

                  {(activeInstallTarget === 'preset' || (!activeInstallTarget && lastInstallTarget === 'preset')) &&
                    renderInstallProgressPanel(() =>
                      void startPresetPackDownload(
                        presetMirrorMode === 'custom' ? presetCustomUrl.trim() || undefined : undefined,
                        presetMirrorMode,
                      ),
                    )}
                </div>

                {/* 4. Optional ML / PyTorch CUDA Extension Pack Card */}
                <div
                  ref={mlCardRef}
                  className={`card ${settingsFocusTarget === 'ml-pack' ? 'card-highlight-ring' : ''}`}
                  style={{ gridColumn: '1 / -1' }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                      <Cpu size={16} style={{ color: 'var(--gpu)' }} />
                      <span>{t.settings.cardMlPack}</span>
                    </div>
                    <span className={`badge ${health?.mlPack.ready ? 'badge-success' : 'badge-gpu'}`}>
                      {health?.mlPack.ready ? t.settings.statusHealthy : t.settings.statusOptional}
                    </span>
                  </div>
                  <p style={{ margin: '0 0 10px', fontSize: 12.5, color: 'var(--text-secondary)' }}>
                    {isZh ? health?.mlPack.detailZh : health?.mlPack.detailEn}
                  </p>

                  {/* Real Granular Diagnostic Badges */}
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
                    <span className={`badge ${health?.gpu.available ? 'badge-success' : 'badge-neutral'}`}>
                      GPU:{' '}
                      {isStarting
                        ? t.settings.statusStarting
                        : !isLive
                          ? isZh
                            ? '引擎未运行'
                            : 'Engine offline'
                          : health.gpu.available
                            ? `${health.gpu.name}${health.gpu.vramGb ? ` (${health.gpu.vramGb} GB)` : ''}`
                            : isZh
                              ? '未检测到 NVIDIA 显卡'
                              : 'No NVIDIA GPU'}
                    </span>

                    <span className={`badge ${health?.mlPack.torchCudaReady ? 'badge-success' : 'badge-warning'}`}>
                      PyTorch CUDA:{' '}
                      {isStarting
                        ? t.settings.statusStarting
                        : !isLive
                          ? isZh
                            ? '需启动引擎'
                            : 'Needs engine'
                          : health.mlPack.torchCudaReady
                            ? `${isZh ? '已就绪' : 'Ready'}${health.mlPack.torchVersion ? ` (${health.mlPack.torchVersion})` : ''}`
                            : health.mlPack.torchInstalled
                              ? isZh
                                ? '仅 CPU 版'
                                : 'CPU-only'
                              : isZh
                                ? '未安装'
                                : 'Not installed'}
                    </span>

                    <span className={`badge ${health?.mlPack.sdtWeightsReady ? 'badge-success' : 'badge-warning'}`}>
                      SDT 权重:{' '}
                      {isStarting
                        ? t.settings.statusStarting
                        : !isLive
                          ? isZh
                            ? '需启动引擎'
                            : 'Needs engine'
                          : health.mlPack.sdtWeightsReady
                            ? isZh
                              ? '已就绪'
                              : 'Ready'
                            : isZh
                              ? '未安装'
                              : 'Missing'}
                    </span>

                    <span className={`badge ${health?.mlPack.recognisersReady ? 'badge-success' : 'badge-warning'}`}>
                      OCR 识别模型:{' '}
                      {isStarting
                        ? t.settings.statusStarting
                        : !isLive
                          ? isZh
                            ? '需启动引擎'
                            : 'Needs engine'
                          : health.mlPack.recognisersReady
                            ? isZh
                              ? '已就绪'
                              : 'Ready'
                            : isZh
                              ? '未安装'
                              : 'Missing'}
                    </span>
                  </div>

                  {isLive &&
                    ((health?.mlPack.missingPackages?.length ?? 0) > 0 ||
                      (health?.mlPack.missingCheckpoints?.length ?? 0) > 0) && (
                      <div
                        style={{
                          marginBottom: 10,
                          fontSize: 11.5,
                          color: 'var(--text-tertiary)',
                          fontFamily: 'var(--font-mono)',
                        }}
                      >
                        {health.mlPack.missingPackages.length > 0 && (
                          <div>Missing packages: {health.mlPack.missingPackages.join(', ')}</div>
                        )}
                        {health.mlPack.missingCheckpoints.length > 0 && (
                          <div>Missing checkpoints: {health.mlPack.missingCheckpoints.join(', ')}</div>
                        )}
                      </div>
                    )}

                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                    <select
                      className="studio-select"
                      style={{ width: 210 }}
                      value={mlMirrorMode}
                      onChange={(e) => setMlMirrorMode(e.target.value as MirrorPreset)}
                      aria-label={t.settings.mirrorLabel}
                    >
                      <option value="cn">{t.settings.mirrorCn}</option>
                      <option value="official">{t.settings.mirrorOfficial}</option>
                      <option value="custom">{t.settings.mirrorCustom}</option>
                    </select>

                    {mlMirrorMode === 'custom' && (
                      <>
                        <input
                          type="text"
                          className="studio-input"
                          style={{ flex: 1, minWidth: 180 }}
                          value={mlCustomPypi}
                          placeholder="PyPI / CUDA Wheel Index URL"
                          onChange={(e) => setMlCustomPypi(e.target.value)}
                        />
                        <input
                          type="text"
                          className="studio-input"
                          style={{ flex: 1, minWidth: 180 }}
                          value={mlCustomModelsUrl}
                          placeholder="Models Mirror URL (optional)"
                          onChange={(e) => setMlCustomModelsUrl(e.target.value)}
                        />
                      </>
                    )}

                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={assetJobRunning || !isLive}
                      onClick={triggerMlInstall}
                    >
                      {assetJobRunning && activeInstallTarget === 'ml' ? (
                        <Loader2 size={14} className="spin-icon" />
                      ) : (
                        <Download size={14} />
                      )}
                      <span>{t.settings.installMlPack}</span>
                    </button>
                  </div>

                  {(activeInstallTarget === 'ml' || (!activeInstallTarget && lastInstallTarget === 'ml')) &&
                    renderInstallProgressPanel(triggerMlInstall)}
                </div>
              </div>
            </>
          )}

          {/* TAB 2: STORAGE & PATHS */}
          {tab === 'storage' && (
            <>
              <div className="page-header">
                <div>
                  <h1 className="page-title">{t.settings.storageHeading}</h1>
                  <p className="page-subtitle">{t.settings.storageSubtitle}</p>
                </div>
                <button type="button" className="btn btn-secondary" onClick={() => void handleClearCache()}>
                  <Trash2 size={14} />
                  <span>{t.settings.clearCache}</span>
                </button>
              </div>

              <div className="card">
                {(
                  [
                    ['dataRoot', t.settings.dataRootLabel],
                    ['modelsDir', t.settings.modelsDirLabel],
                    ['cacheDir', t.settings.cacheDirLabel],
                    ['outputDir', t.settings.outputDirLabel],
                  ] as const
                ).map(([field, label]) => (
                  <div key={field} style={{ marginBottom: 14 }}>
                    <div className="inspector-label" style={{ marginTop: 0 }}>
                      <span>{label}</span>
                    </div>
                    <div style={{ display: 'flex', gap: 8 }}>
                      <input
                        type="text"
                        className="studio-input"
                        style={{ fontFamily: 'var(--font-mono)', fontSize: 12 }}
                        value={dirs[field]}
                        onChange={(e) => setDirs((prev) => ({ ...prev, [field]: e.target.value }))}
                      />
                      <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => void handleBrowse(field)}
                      >
                        <FolderOpen size={14} />
                        <span>{t.settings.browseBtn}</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost"
                        title={t.settings.openInOs}
                        onClick={() => void handleOpenInOs(dirs[field])}
                      >
                        <ExternalLink size={14} />
                      </button>
                    </div>
                  </div>
                ))}

                <div
                  style={{
                    marginTop: 18,
                    padding: 12,
                    borderRadius: 'var(--radius-md)',
                    background: 'var(--bg-app)',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: 10,
                  }}
                >
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                    <strong>{t.settings.diskSummary}:</strong>{' '}
                    {isZh
                      ? `已占用 ${dirs.usedByAppGb} GB · 目标盘可用 ${dirs.freeSpaceGb} GB`
                      : `Used ${dirs.usedByAppGb} GB · Free on target drive ${dirs.freeSpaceGb} GB`}
                  </div>
                  <button type="button" className="btn btn-primary" onClick={() => void handleSaveDirs()}>
                    <CheckCircle2 size={14} />
                    <span>{t.settings.savePathsBtn}</span>
                  </button>
                </div>
              </div>
            </>
          )}

          {/* TAB 3: APPEARANCE & LANGUAGE */}
          {tab === 'appearance' && (
            <>
              <div className="page-header">
                <div>
                  <h1 className="page-title">{t.settings.appearanceHeading}</h1>
                </div>
              </div>

              <div className="card" style={{ marginBottom: 16 }}>
                <div style={{ fontWeight: 600, marginBottom: 10 }}>{t.settings.themeLabel}</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10, marginBottom: 20 }}>
                  {(
                    [
                      ['light', t.settings.themeLight, Sun],
                      ['dark', t.settings.themeDark, Moon],
                      ['system', t.settings.themeSystem, Monitor],
                    ] as [ThemePreference, string, React.FC<{ size?: number }>][]
                  ).map(([val, label, Icon]) => (
                    <button
                      key={val}
                      type="button"
                      className={`mode-card ${settings.theme === val ? 'active' : ''}`}
                      style={{ display: 'flex', alignItems: 'center', gap: 10 }}
                      onClick={() => updateSettings({ theme: val })}
                    >
                      <Icon size={17} />
                      <span style={{ fontWeight: 500 }}>{label}</span>
                    </button>
                  ))}
                </div>

                <div style={{ fontWeight: 600, marginBottom: 10 }}>{t.settings.languageLabel}</div>
                <div className="look-tabs" style={{ marginBottom: 20 }}>
                  <button
                    type="button"
                    className={`look-tab ${settings.language === 'zh-CN' ? 'active' : ''}`}
                    style={{ padding: '6px 16px' }}
                    onClick={() => updateSettings({ language: 'zh-CN' })}
                  >
                    简体中文
                  </button>
                  <button
                    type="button"
                    className={`look-tab ${settings.language === 'en-US' ? 'active' : ''}`}
                    style={{ padding: '6px 16px' }}
                    onClick={() => updateSettings({ language: 'en-US' })}
                  >
                    English
                  </button>
                </div>

                <div style={{ fontWeight: 600, marginBottom: 8 }}>{t.settings.editorPrefsLabel}</div>
                <div className="inspector-label">
                  <span>{t.settings.fontSizeLabel}</span>
                  <span className="inspector-value">{settings.editorFontSize} px</span>
                </div>
                <input
                  type="range"
                  className="studio-range"
                  min={11}
                  max={18}
                  step={0.5}
                  value={settings.editorFontSize}
                  onChange={(e) => updateSettings({ editorFontSize: Number(e.target.value) })}
                />

                <div className="toggle-row" style={{ marginTop: 12 }}>
                  <span>{t.settings.wordWrapLabel}</span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={settings.editorWordWrap}
                    className={`switch ${settings.editorWordWrap ? 'on' : ''}`}
                    onClick={() => updateSettings({ editorWordWrap: !settings.editorWordWrap })}
                  >
                    <span className="switch-thumb" />
                  </button>
                </div>
                <div className="toggle-row">
                  <span>{t.settings.autoRenderLabel}</span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={settings.autoRenderPreview}
                    className={`switch ${settings.autoRenderPreview ? 'on' : ''}`}
                    onClick={() => updateSettings({ autoRenderPreview: !settings.autoRenderPreview })}
                  >
                    <span className="switch-thumb" />
                  </button>
                </div>
              </div>
            </>
          )}

          {/* TAB 4: LICENSES & ATTRIBUTION */}
          {tab === 'licenses' && (
            <>
              <div className="page-header">
                <div>
                  <h1 className="page-title">{t.settings.licensesHeading}</h1>
                  <p className="page-subtitle">{t.settings.licensesSubtitle}</p>
                </div>
                <button type="button" className="btn btn-secondary" onClick={() => void handleCopyBibtex()}>
                  <Copy size={14} />
                  <span>{copiedBib ? t.settings.copied : t.settings.copyBibtex}</span>
                </button>
              </div>

              <div
                className="capability-banner cpu"
                style={{ marginBottom: 16, alignItems: 'center' }}
              >
                <AlertTriangle size={18} style={{ color: 'var(--warning)', flexShrink: 0 }} />
                <div style={{ fontSize: 12.5 }}>{t.settings.nonCommercialAlert}</div>
              </div>

              <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
                <table className="license-table">
                  <thead>
                    <tr>
                      <th>{isZh ? '组件 / 数据集' : 'Component / Dataset'}</th>
                      <th>{isZh ? '许可协议' : 'License'}</th>
                      <th>{isZh ? '用途与合规说明' : 'Role & Compliance Note'}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td><strong>Holograph Core (Feynman724)</strong></td>
                      <td><span className="badge badge-success">MIT</span></td>
                      <td>{isZh ? '核心排版与手写合成代码' : 'Core handwriting pipeline code'}</td>
                    </tr>
                    <tr>
                      <td><strong>Preset Hands & MathWriting</strong></td>
                      <td><span className="badge badge-warning">CC BY-NC-SA 4.0</span></td>
                      <td>{isZh ? '15 套预设与数学符号笔迹，仅限非商业使用，不含 CASIA 原图' : '15 presets & math symbols; non-commercial with attribution, no CASIA raw data'}</td>
                    </tr>
                    <tr>
                      <td><strong>SDT (CVPR 2023)</strong></td>
                      <td><span className="badge badge-success">MIT</span></td>
                      <td>{isZh ? 'Transformer 笔画生成模型（个人建档按需加载）' : 'Transformer handwriting trajectory generator'}</td>
                    </tr>
                    <tr>
                      <td><strong>PyMuPDF (fitz)</strong></td>
                      <td><span className="badge badge-warning">AGPL-3.0</span></td>
                      <td>{isZh ? '读取 XeLaTeX/手写 PDF 与矢量 PDF 输出' : 'PDF parsing & vector PDF composition'}</td>
                    </tr>
                    <tr>
                      <td><strong>Pandoc (pypandoc_binary)</strong></td>
                      <td><span className="badge badge-neutral">GPL-2.0+</span></td>
                      <td>{isZh ? '解析 Markdown 与 LaTeX 源文档' : 'Markdown & LaTeX AST parser'}</td>
                    </tr>
                    <tr>
                      <td><strong>TinyTeX / XeLaTeX & Packages</strong></td>
                      <td><span className="badge badge-neutral">LPPL / TeX</span></td>
                      <td>{isZh ? '本地公式、TikZ/circuitikz 与中文排版' : 'Local formula, TikZ & CJK typesetting'}</td>
                    </tr>
                    <tr>
                      <td><strong>CASIA-OLHWDB & Make Me a Hanzi</strong></td>
                      <td><span className="badge badge-neutral">Research / Ack</span></td>
                      <td>{isZh ? '仅作为上游训练/参考致谢，本软件不分发原始数据' : 'Upstream research acknowledgement only; raw data not redistributed'}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </main>
    </div>
  );
};
