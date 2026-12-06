import React, { useEffect } from 'react';
import { FirstRunBanner } from './components/FirstRunBanner';
import { HandwritingView } from './components/Handwriting/HandwritingView';
import { SettingsView } from './components/Settings/SettingsView';
import { SaveAsModal } from './components/Studio/SaveAsModal';
import { StudioView } from './components/Studio/StudioView';
import { TopToolbar } from './components/TopToolbar';
import { StudioProvider, useStudio } from './state/StudioContext';

const AppShell: React.FC = () => {
  const {
    t,
    view,
    setView,
    toast,
    triggerRender,
    saveActiveDocumentNow,
    quickExportActive,
    saveAsModal,
    confirmBrowserSaveAs,
    closeSaveAsModal,
    setSidebarOpen,
  } = useStudio();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return;
      const key = e.key.toLowerCase();

      if (key === '1') {
        e.preventDefault();
        setView('studio');
      } else if (key === '2') {
        e.preventDefault();
        setView('handwriting');
      } else if (key === '3') {
        e.preventDefault();
        setView('settings');
      } else if (key === 's') {
        e.preventDefault();
        saveActiveDocumentNow();
      } else if (key === 'e' && view === 'studio') {
        e.preventDefault();
        void quickExportActive();
      } else if (key === 'b' && view === 'studio') {
        e.preventDefault();
        setSidebarOpen((v) => !v);
      } else if (e.key === 'Enter' && view === 'studio') {
        e.preventDefault();
        void triggerRender();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [quickExportActive, saveActiveDocumentNow, setSidebarOpen, setView, triggerRender, view]);

  return (
    <div className="app-shell">
      <TopToolbar />
      <FirstRunBanner />
      <div className="app-body">
        {view === 'studio' && <StudioView />}
        {view === 'handwriting' && <HandwritingView />}
        {view === 'settings' && <SettingsView />}
      </div>
      <SaveAsModal
        open={Boolean(saveAsModal?.open)}
        title={t.preview.saveAsTitle}
        format={saveAsModal?.format ?? 'pdf'}
        defaultFilename={saveAsModal?.defaultFilename ?? 'homework.pdf'}
        defaultDir={saveAsModal?.defaultDir ?? ''}
        filenameLabel={t.preview.saveAsFilenameLabel}
        dirLabel={t.preview.saveAsDirLabel}
        confirmLabel={t.preview.saveAsConfirm}
        cancelLabel={t.preview.saveAsCancel}
        onConfirm={(name, dir) => void confirmBrowserSaveAs(name, dir)}
        onCancel={closeSaveAsModal}
      />
      {toast && (
        <div className="toast-float" role="status" aria-live="polite">
          <span className="toast-text">{toast.message}</span>
          {toast.action && (
            <button
              type="button"
              className="toast-action-btn"
              onClick={toast.action.onClick}
            >
              {toast.action.label}
            </button>
          )}
        </div>
      )}
    </div>
  );
};

export const App: React.FC = () => (
  <StudioProvider>
    <AppShell />
  </StudioProvider>
);

export default App;
