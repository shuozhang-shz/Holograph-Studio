import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useStudio } from '../../state/StudioContext';
import { DocumentSidebar } from './DocumentSidebar';
import { EditorPane } from './EditorPane';
import { InspectorPanel } from './InspectorPanel';
import { PreviewPane } from './PreviewPane';

export const StudioView: React.FC = () => {
  const { sidebarOpen, inspectorOpen } = useStudio();
  const centerRef = useRef<HTMLDivElement>(null);
  const [editorPct, setEditorPct] = useState(46);
  const [dragging, setDragging] = useState(false);

  const onPointerMove = useCallback((e: MouseEvent) => {
    if (!centerRef.current) return;
    const rect = centerRef.current.getBoundingClientRect();
    const raw = ((e.clientX - rect.left) / rect.width) * 100;
    setEditorPct(Math.max(28, Math.min(70, raw)));
  }, []);

  const onPointerUp = useCallback(() => {
    setDragging(false);
  }, []);

  useEffect(() => {
    if (!dragging) return;
    window.addEventListener('mousemove', onPointerMove);
    window.addEventListener('mouseup', onPointerUp);
    return () => {
      window.removeEventListener('mousemove', onPointerMove);
      window.removeEventListener('mouseup', onPointerUp);
    };
  }, [dragging, onPointerMove, onPointerUp]);

  return (
    <main className="studio-workspace">
      {sidebarOpen && <DocumentSidebar />}

      <div className="studio-center" ref={centerRef}>
        <EditorPane widthPercent={editorPct} />
        <div
          className={`split-divider ${dragging ? 'dragging' : ''}`}
          role="separator"
          aria-orientation="vertical"
          onMouseDown={() => setDragging(true)}
        />
        <PreviewPane />
      </div>

      {inspectorOpen && <InspectorPanel />}
    </main>
  );
};
