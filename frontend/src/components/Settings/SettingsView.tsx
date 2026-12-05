import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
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
  RefreshCw,
  RotateCcw,
  Scale,
  Server,
  Sun,
  Terminal,
  Trash2,
} from 'lucide-react';
import { holographApi } from '../../services/holographApi';
import { isTauriRuntime, tauriBridge } from '../../services/tauriBridge';
import { useStudio } from '../../state/StudioContext';
import type { StorageDirectories, ThemePreference } from '../../types/holograph';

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
    refreshHealth,
    restartSidecarEngine,
    assetJobRunning,
    assetJobProgress,
    assetJobStage,
    assetJobSpeedMb,
    assetJobLogs,
    startPresetPackDownload,
    importPresetPackFile,
    installMlExtensionPack,
    showToast,
  } = useStudio();
  const isZh = settings.language === 'zh-CN';

  const [tab, setTab] = useState<SettingsTab>('runtime');
  const [mirrorUrl, setMirrorUrl] = useState('');
  const [dirs, setDirs] = useState<StorageDirectories>(settings.directories);
  const [copiedBib, setCopiedBib] = useState(false);

  const tarInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setDirs(settings.directories);
  }, [settings.directories]);

  const handleBrowse = async (field: keyof Pick<StorageDirectories, 'dataRoot' | 'modelsDir' | 'cacheDir' | 'outputDir'>) => {
    const picked = await tauriBridge.pickDirectory(dirs[field]);
    if (picked) {
      setDirs((prev) => ({ ...prev, [field]: picked }));
    } else if (!isTauriRuntime()) {
      showToast(isZh ? '浏览器预览模式下请直接编辑路径框' : 'Edit path directly when running outside Tauri desktop shell');
    }
  };

  const handleOpenInOs = async (path: string) => {
    const opened = await tauriBridge.openPathInOs(path);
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
        <div className="page-container" style={{ maxWidth: 920 }}>
          {/* TAB 1: RUNTIME & ASSETS */}
          {tab === 'runtime' && (
            <>
              <div className="page-header">
                <div>
                  <h1 className="page-title">{t.settings.runtimeHeading}</h1>
                  <p className="page-subtitle">{t.settings.runtimeSubtitle}</p>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => void restartSidecarEngine()}
                  >
                    <RotateCcw size={14} />
                    <span>{t.settings.restartSidecar}</span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => {
                      void refreshHealth();
                      showToast(isZh ? '已刷新运行环境状态' : 'Runtime health refreshed');
                    }}
                  >
                    <RefreshCw size={14} />
                    <span>{t.settings.recheckHealth}</span>
                  </button>
                </div>
              </div>

              <div className="health-grid">
                {/* Python Sidecar */}
                <div className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                      <Server size={16} style={{ color: 'var(--accent)' }} />
                      <span>{t.settings.cardSidecar}</span>
                    </div>
                    <span className={`badge ${health?.sidecar.healthy ? 'badge-success' : 'badge-warning'}`}>
                      {health?.sidecar.healthy ? t.settings.statusHealthy : t.settings.statusMissing}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 8 }}>
                    {isZh ? health?.sidecar.detailZh : health?.sidecar.detailEn}
                  </div>
                  <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-tertiary)' }}>
                    <div>Endpoint: {health?.endpoint ?? 'http://127.0.0.1:8765/api/v1'}</div>
                    <div>Runtime: {health?.sidecar.version}</div>
                  </div>
                </div>

                {/* Bundled XeLaTeX / TinyTeX */}
                <div className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                      <Terminal size={16} style={{ color: 'var(--accent)' }} />
                      <span>{t.settings.cardTex}</span>
                    </div>
                    <span className={`badge ${health?.xelatex.healthy ? 'badge-success' : 'badge-warning'}`}>
                      {health?.xelatex.healthy ? t.settings.statusHealthy : t.settings.statusMissing}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 8 }}>
                    {isZh ? health?.xelatex.detailZh : health?.xelatex.detailEn}
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {(health?.xelatex.packagesVerified ?? ['amsmath', 'ctex', 'tikz', 'circuitikz']).map((pkg) => (
                      <span key={pkg} className="format-badge">
                        {pkg}
                      </span>
                    ))}
                  </div>
                </div>

                {/* 202 MB Preset Data Pack */}
                <div className="card" style={{ gridColumn: '1 / -1' }}>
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
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                    <input
                      type="text"
                      className="studio-input"
                      style={{ flex: 1, minWidth: 240 }}
                      value={mirrorUrl}
                      placeholder={t.settings.mirrorPlaceholder}
                      onChange={(e) => setMirrorUrl(e.target.value)}
                    />
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={assetJobRunning}
                      onClick={() => void startPresetPackDownload(mirrorUrl.trim() || undefined)}
                    >
                      {assetJobRunning ? <Loader2 size={14} className="spin-icon" /> : <Download size={14} />}
                      <span>{t.settings.downloadOnline}</span>
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={assetJobRunning}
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

                  {(assetJobRunning || assetJobLogs.length > 0) && (
                    <div style={{ marginTop: 12 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
                        <span>{assetJobStage}</span>
                        <span style={{ fontVariantNumeric: 'tabular-nums' }}>
                          {assetJobProgress}%
                          {assetJobSpeedMb !== null ? ` · ${assetJobSpeedMb.toFixed(1)} MB/s` : ''}
                        </span>
                      </div>
                      <div className="render-progress-track" style={{ width: '100%', height: 6 }}>
                        <div className="render-progress-bar" style={{ width: `${assetJobProgress}%` }} />
                      </div>
                      {assetJobLogs.length > 0 && (
                        <div className="log-console" style={{ maxHeight: 110 }}>
                          {assetJobLogs.map((ln, idx) => (
                            <div key={idx}>{ln}</div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Optional ML / PyTorch CUDA Extension Pack */}
                <div className="card" style={{ gridColumn: '1 / -1' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
                      <Cpu size={16} style={{ color: 'var(--gpu)' }} />
                      <span>{t.settings.cardMlPack}</span>
                    </div>
                    <span className={`badge ${health?.mlPack.installed ? 'badge-success' : 'badge-gpu'}`}>
                      {health?.mlPack.installed ? t.settings.statusHealthy : t.settings.statusOptional}
                    </span>
                  </div>
                  <p style={{ margin: '0 0 10px', fontSize: 12.5, color: 'var(--text-secondary)' }}>
                    {isZh ? health?.mlPack.detailZh : health?.mlPack.detailEn}
                  </p>
                  <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' }}>
                    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                      <span className="badge badge-neutral">
                        GPU: {health?.gpu.available ? health.gpu.name : 'Not detected'}
                      </span>
                      <span className="badge badge-neutral">
                        PyTorch CUDA: {health?.mlPack.torchCudaReady ? 'OK' : 'Pending'}
                      </span>
                      <span className="badge badge-neutral">
                        SDT Checkpoints: {health?.mlPack.sdtWeightsReady ? 'OK' : 'Pending'}
                      </span>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={assetJobRunning}
                      onClick={() => void installMlExtensionPack('install_torch_cuda')}
                    >
                      <Download size={14} />
                      <span>{t.settings.installMlPack}</span>
                    </button>
                  </div>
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
