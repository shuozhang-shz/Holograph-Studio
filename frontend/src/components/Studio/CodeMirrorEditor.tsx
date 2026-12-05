import React, { useEffect, useImperativeHandle, useRef } from 'react';
import { EditorState, Compartment } from '@codemirror/state';
import {
  EditorView,
  keymap,
  lineNumbers,
  highlightActiveLine,
  highlightActiveLineGutter,
  drawSelection,
} from '@codemirror/view';
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands';
import { markdown } from '@codemirror/lang-markdown';
import {
  HighlightStyle,
  syntaxHighlighting,
  bracketMatching,
  indentOnInput,
} from '@codemirror/language';
import { searchKeymap, highlightSelectionMatches } from '@codemirror/search';
import { tags as t } from '@lezer/highlight';
import type { ResolvedTheme } from '../../types/holograph';

export interface CodeMirrorHandle {
  insertSnippet: (snippet: string) => void;
}

interface CodeMirrorEditorProps {
  value: string;
  onChange: (next: string) => void;
  theme: ResolvedTheme;
  fontSize: number;
  wordWrap: boolean;
  onTriggerRender?: () => void;
}

const lightHighlight = HighlightStyle.define([
  { tag: t.heading, color: '#0052A3', fontWeight: '600' },
  { tag: t.strong, fontWeight: '600', color: '#1D1D1F' },
  { tag: t.emphasis, fontStyle: 'italic', color: '#4B5563' },
  { tag: t.monospace, color: '#6E40C9' },
  { tag: [t.keyword, t.operator], color: '#B25000' },
  { tag: [t.string, t.link, t.url], color: '#1A7F37' },
  { tag: t.comment, color: '#86868B', fontStyle: 'italic' },
]);

const darkHighlight = HighlightStyle.define([
  { tag: t.heading, color: '#58A6FF', fontWeight: '600' },
  { tag: t.strong, fontWeight: '600', color: '#F5F5F7' },
  { tag: t.emphasis, fontStyle: 'italic', color: '#C9D1D9' },
  { tag: t.monospace, color: '#D2A8FF' },
  { tag: [t.keyword, t.operator], color: '#FFA657' },
  { tag: [t.string, t.link, t.url], color: '#7EE787' },
  { tag: t.comment, color: '#6E7681', fontStyle: 'italic' },
]);

function createThemeExtension(theme: ResolvedTheme, fontSize: number) {
  const isDark = theme === 'dark';
  return [
    EditorView.theme(
      {
        '&': {
          backgroundColor: 'var(--bg-editor)',
          color: 'var(--text-primary)',
          fontSize: `${fontSize}px`,
          height: '100%',
        },
        '.cm-content': {
          padding: '14px 10px 48px 6px',
          caretColor: 'var(--accent)',
          lineHeight: '1.68',
        },
        '.cm-gutters': {
          backgroundColor: 'var(--bg-editor)',
          color: 'var(--text-tertiary)',
          borderRight: '1px solid var(--border-subtle)',
          paddingRight: '4px',
          fontVariantNumeric: 'tabular-nums',
        },
        '.cm-activeLine': {
          backgroundColor: isDark ? 'rgba(255, 255, 255, 0.035)' : 'rgba(0, 102, 204, 0.04)',
        },
        '.cm-activeLineGutter': {
          backgroundColor: 'transparent',
          color: 'var(--text-primary)',
          fontWeight: '600',
        },
        '&.cm-focused .cm-selectionBackground, ::selection': {
          backgroundColor: isDark ? 'rgba(41, 151, 255, 0.28)' : 'rgba(0, 102, 204, 0.18)',
        },
      },
      { dark: isDark },
    ),
    syntaxHighlighting(isDark ? darkHighlight : lightHighlight),
  ];
}

export const CodeMirrorEditor = React.forwardRef<CodeMirrorHandle, CodeMirrorEditorProps>(
  ({ value, onChange, theme, fontSize, wordWrap, onTriggerRender }, ref) => {
    const hostRef = useRef<HTMLDivElement>(null);
    const viewRef = useRef<EditorView | null>(null);
    const themeCompartment = useRef(new Compartment());
    const wrapCompartment = useRef(new Compartment());
    const onChangeRef = useRef(onChange);
    const onRenderRef = useRef(onTriggerRender);

    onChangeRef.current = onChange;
    onRenderRef.current = onTriggerRender;

    useImperativeHandle(ref, () => ({
      insertSnippet(snippet: string) {
        const view = viewRef.current;
        if (!view) return;
        const { from, to } = view.state.selection.main;
        view.dispatch({
          changes: { from, to, insert: snippet },
          selection: { anchor: from + snippet.length },
        });
        view.focus();
      },
    }));

    useEffect(() => {
      if (!hostRef.current) return;
      const state = EditorState.create({
        doc: value,
        extensions: [
          lineNumbers(),
          highlightActiveLineGutter(),
          highlightActiveLine(),
          history(),
          drawSelection(),
          indentOnInput(),
          bracketMatching(),
          highlightSelectionMatches(),
          markdown(),
          themeCompartment.current.of(createThemeExtension(theme, fontSize)),
          wrapCompartment.current.of(wordWrap ? EditorView.lineWrapping : []),
          keymap.of([
            {
              key: 'Mod-Enter',
              run: () => {
                onRenderRef.current?.();
                return true;
              },
            },
            indentWithTab,
            ...defaultKeymap,
            ...historyKeymap,
            ...searchKeymap,
          ]),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              onChangeRef.current(update.state.doc.toString());
            }
          }),
        ],
      });

      const view = new EditorView({ state, parent: hostRef.current });
      viewRef.current = view;

      return () => {
        view.destroy();
        viewRef.current = null;
      };
      // Initialize once on mount; external value / theme / wrap sync via effects below
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // Sync document switches / external changes
    useEffect(() => {
      const view = viewRef.current;
      if (!view) return;
      const current = view.state.doc.toString();
      if (current !== value) {
        view.dispatch({
          changes: { from: 0, to: current.length, insert: value },
        });
      }
    }, [value]);

    // Sync theme & fontSize
    useEffect(() => {
      const view = viewRef.current;
      if (!view) return;
      view.dispatch({
        effects: themeCompartment.current.reconfigure(createThemeExtension(theme, fontSize)),
      });
    }, [theme, fontSize]);

    // Sync wordWrap
    useEffect(() => {
      const view = viewRef.current;
      if (!view) return;
      view.dispatch({
        effects: wrapCompartment.current.reconfigure(wordWrap ? EditorView.lineWrapping : []),
      });
    }, [wordWrap]);

    return <div className="cm-wrapper" ref={hostRef} />;
  },
);

CodeMirrorEditor.displayName = 'CodeMirrorEditor';
