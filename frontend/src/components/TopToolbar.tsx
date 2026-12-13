import React from 'react';
import {
  Feather,
  Moon,
  PanelLeft,
  PanelRight,
  Play,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Loader2,
} from 'lucide-react';
import { useStudio } from '../state/StudioContext';

export const TopToolbar: React.FC = () => {
  const {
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
    health,
    sidecarState,
    isRendering,
    triggerRender,
  } = useStudio();

  const isLive = health?.connection === 'live';
  const isStarting = !isLive && (sidecarState === 'starting' || health?.connection === 'starting');
  const isError = !isLive && sidecarState === 'error';

  const toggleTheme = () => {
    updateSettings({ theme: resolvedTheme === 'dark' ? 'light' : 'dark' });
  };

  const toggleLang = () => {
    updateSettings({ language: settings.language === 'zh-CN' ? 'en-US' : 'zh-CN' });
  };

  return (
    <header className="top-toolbar">
      <div className="toolbar-left">
        <div className="brand-mark">
          <div className="brand-icon" aria-hidden="true">
            <Feather size={15} strokeWidth={2.2} />
          </div>
          <span className="brand-title">{t.app.name}</span>
        </div>

        {view === 'studio' && (
          <button
            type="button"
            className={`icon-btn ${sidebarOpen ? 'active' : ''}`}
            onClick={() => setSidebarOpen((v) => !v)}
            title={t.app.toggleSidebar}
            aria-label={t.app.toggleSidebar}
          >
            <PanelLeft size={16} />
          </button>
        )}
      </div>

      <nav className="segmented-nav" aria-label="Primary Views">
        <button
          type="button"
          className={`segmented-nav-btn ${view === 'studio' ? 'active' : ''}`}
          onClick={() => setView('studio')}
        >
          <Sparkles size={14} />
          <span>{t.app.navStudio}</span>
        </button>
        <button
          type="button"
          className={`segmented-nav-btn ${view === 'handwriting' ? 'active' : ''}`}
          onClick={() => setView('handwriting')}
        >
          <Feather size={14} />
          <span>{t.app.navHandwriting}</span>
        </button>
        <button
          type="button"
          className={`segmented-nav-btn ${view === 'settings' ? 'active' : ''}`}
          onClick={() => setView('settings')}
        >
          <Settings size={14} />
          <span>{t.app.navSettings}</span>
        </button>
      </nav>

      <div className="toolbar-right">
        <button
          type="button"
          className="status-pill"
          onClick={() => setView('settings')}
          title={health?.endpoint || undefined}
        >
          {isStarting ? (
            <Loader2 size={12} className="spin-icon" style={{ color: 'var(--accent)' }} />
          ) : (
            <span className={`status-dot ${isLive ? 'live' : isError ? 'error' : 'offline'}`} />
          )}
          <span>
            {isLive
              ? t.app.statusLive
              : isStarting
                ? t.app.statusStarting
                : isError
                  ? t.app.statusError
                  : t.app.statusOffline}
          </span>
        </button>

        {view === 'studio' && (
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void triggerRender()}
            disabled={isRendering}
            title="Ctrl+Enter"
          >
            {isRendering ? <Loader2 size={14} className="spin-icon" /> : <Play size={13} fill="currentColor" />}
            <span>{isRendering ? t.app.rendering : t.app.renderAction}</span>
          </button>
        )}

        <button type="button" className="lang-chip" onClick={toggleLang} title="Switch Language">
          {settings.language === 'zh-CN' ? '中 / EN' : 'EN / 中'}
        </button>

        <button
          type="button"
          className="icon-btn"
          onClick={toggleTheme}
          title={t.app.toggleTheme}
          aria-label={t.app.toggleTheme}
        >
          {resolvedTheme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
        </button>

        {view === 'studio' && (
          <button
            type="button"
            className={`icon-btn ${inspectorOpen ? 'active' : ''}`}
            onClick={() => setInspectorOpen((v) => !v)}
            title={t.app.toggleInspector}
            aria-label={t.app.toggleInspector}
          >
            {inspectorOpen ? <PanelRight size={16} /> : <SlidersHorizontal size={16} />}
          </button>
        )}
      </div>
    </header>
  );
};
