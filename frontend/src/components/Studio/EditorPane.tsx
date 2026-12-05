import React, { useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, ChevronDown, ChevronUp, Sparkles } from 'lucide-react';
import { EDITOR_SNIPPETS } from '../../data/catalog';
import { useStudio } from '../../state/StudioContext';
import { CodeMirrorEditor, type CodeMirrorHandle } from './CodeMirrorEditor';

interface EditorPaneProps {
  widthPercent: number;
}

export const EditorPane: React.FC<EditorPaneProps> = ({ widthPercent }) => {
  const {
    t,
    settings,
    resolvedTheme,
    activeDoc,
    updateActiveContent,
    updateActiveTitle,
    diagnostics,
    triggerRender,
  } = useStudio();

  const cmRef = useRef<CodeMirrorHandle>(null);
  const [diagExpanded, setDiagExpanded] = useState(false);

  const lineCount = activeDoc.content.split('\n').length;
  const charCount = activeDoc.content.length;

  return (
    <section className="editor-pane" style={{ width: `${widthPercent}%` }}>
      <div className="pane-subheader">
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
          <input
            type="text"
            className="doc-title-input"
            value={activeDoc.title}
            onChange={(e) => updateActiveTitle(e.target.value)}
            aria-label="Document Title"
          />
          <span className="format-badge">.{activeDoc.format}</span>
        </div>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            fontSize: 11.5,
            color: 'var(--text-tertiary)',
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          <span>
            {lineCount} {t.editor.lines} · {charCount} {t.editor.chars}
          </span>
          <span style={{ color: activeDoc.saved ? 'var(--success)' : 'var(--warning)' }}>
            {activeDoc.saved ? t.sidebar.saved : t.sidebar.saving}
          </span>
        </div>
      </div>

      <div className="snippet-bar">
        <Sparkles size={12} style={{ color: 'var(--text-tertiary)', flexShrink: 0 }} />
        {EDITOR_SNIPPETS.map((snip) => (
          <button
            key={snip.id}
            type="button"
            className="snippet-chip"
            onClick={() => cmRef.current?.insertSnippet(snip.code)}
          >
            {settings.language === 'zh-CN' ? snip.labelZh : snip.labelEn}
          </button>
        ))}
      </div>

      <CodeMirrorEditor
        ref={cmRef}
        value={activeDoc.content}
        onChange={updateActiveContent}
        theme={resolvedTheme}
        fontSize={settings.editorFontSize}
        wordWrap={settings.editorWordWrap}
        onTriggerRender={() => void triggerRender()}
      />

      <div className="diagnostics-bar">
        <div className="diagnostics-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            {diagnostics.length === 0 ? (
              <>
                <CheckCircle2 size={13} style={{ color: 'var(--success)' }} />
                <span>{t.editor.noErrors}</span>
              </>
            ) : (
              <>
                <AlertCircle size={13} style={{ color: 'var(--danger)' }} />
                <span style={{ color: 'var(--danger)', fontWeight: 500 }}>
                  {t.editor.diagnostics}: {diagnostics.length}
                </span>
              </>
            )}
          </div>
          {diagnostics.length > 0 && (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ height: 20, padding: '0 6px' }}
              onClick={() => setDiagExpanded((v) => !v)}
            >
              {diagExpanded ? <ChevronDown size={13} /> : <ChevronUp size={13} />}
            </button>
          )}
        </div>

        {diagnostics.length > 0 && diagExpanded && (
          <div className="diag-list">
            {diagnostics.map((d) => (
              <div key={d.id} className={`diag-item ${d.severity}`}>
                <span>L{d.line}</span>
                <span>{d.message}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
};
