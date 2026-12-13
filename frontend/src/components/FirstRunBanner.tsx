import React from 'react';
import { AlertTriangle, Download, FolderOpen, Settings, X } from 'lucide-react';
import { useStudio } from '../state/StudioContext';

export const FirstRunBanner: React.FC = () => {
  const {
    t,
    settings,
    health,
    setView,
    firstRunDismissed,
    dismissFirstRunBanner,
    installTinytexRuntime,
    startPresetPackDownload,
    importPresetPackFile,
    assetJobRunning,
  } = useStudio();

  if (firstRunDismissed) return null;
  if (!health || health.connection !== 'live') return null;

  const missingPresets = !health.presetPack.installed;
  const missingTex = !health.xelatex.installed;
  if (!missingPresets && !missingTex) return null;

  const isZh = settings.language === 'zh-CN';
  const headline = missingPresets && missingTex
    ? isZh
      ? '首次使用向导：缺少预设字迹包 (~202 MB) 且未检测到 XeLaTeX'
      : 'First-Run Setup: Preset Data Pack (~202 MB) & XeLaTeX Required'
    : missingPresets
      ? isZh
        ? '首次使用向导：尚未安装 15 套预设字迹与符号数据包 (~202 MB, CC BY-NC-SA 4.0)'
        : 'First-Run Setup: 15 Preset Hands & Math Symbols Pack (~202 MB, CC BY-NC-SA 4.0) Missing'
      : isZh
        ? '运行环境提示：未检测到内置 XeLaTeX / TinyTeX，公式与 TikZ 排版暂不可用'
        : 'Runtime Notice: Bundled XeLaTeX / TinyTeX not detected for formula & TikZ typesetting';

  return (
    <div
      className="preview-banner warning"
      style={{
        padding: '8px 14px',
        borderBottom: '1px solid var(--border-subtle)',
        background: 'var(--warning-soft)',
      }}
      role="region"
      aria-label="First-Run Setup"
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0, flex: 1 }}>
        <AlertTriangle size={15} style={{ flexShrink: 0 }} />
        <span style={{ fontSize: 12, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis' }}>
          {headline}
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
        {missingTex && (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={assetJobRunning}
            onClick={() => {
              setView('settings');
              void installTinytexRuntime('cn');
            }}
          >
            <Download size={12} />
            <span>{t.settings.installTinytexBtn}</span>
          </button>
        )}
        {missingPresets && (
          <>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={assetJobRunning}
              onClick={() => {
                setView('settings');
                void startPresetPackDownload(undefined, 'cn');
              }}
            >
              <Download size={12} />
              <span>{t.settings.downloadOnline}</span>
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={assetJobRunning}
              onClick={() => {
                setView('settings');
                void importPresetPackFile();
              }}
            >
              <FolderOpen size={12} />
              <span>{t.settings.importOffline}</span>
            </button>
          </>
        )}
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => setView('settings')}
        >
          <Settings size={12} />
          <span>{t.app.navSettings}</span>
        </button>
        <button
          type="button"
          className="icon-btn"
          style={{ width: 24, height: 24 }}
          onClick={dismissFirstRunBanner}
          aria-label="Dismiss setup banner"
        >
          <X size={14} />
        </button>
      </div>
    </div>
  );
};
