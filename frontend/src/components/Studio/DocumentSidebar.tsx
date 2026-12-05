import React, { useRef, useState } from 'react';
import {
  BookOpen,
  Clock,
  FileCode2,
  FilePlus2,
  FileText,
  FolderUp,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { useStudio } from '../../state/StudioContext';

export const DocumentSidebar: React.FC = () => {
  const {
    t,
    settings,
    documents,
    activeDoc,
    templates,
    selectDocument,
    createDocument,
    createFromTemplate,
    importFiles,
    deleteDocument,
    history,
    showToast,
  } = useStudio();

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      await importFiles(e.target.files);
      showToast(settings.language === 'zh-CN' ? '已导入文档' : 'Document imported');
      e.target.value = '';
    }
  };

  const handleDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      await importFiles(e.dataTransfer.files);
      showToast(settings.language === 'zh-CN' ? '已导入拖入文档' : 'Imported dropped file(s)');
    }
  };

  return (
    <aside className="studio-sidebar">
      <div className="sidebar-actions">
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => createDocument()}>
          <FilePlus2 size={13} />
          <span>{t.sidebar.newDoc}</span>
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => fileInputRef.current?.click()}
        >
          <FolderUp size={13} />
          <span>{t.sidebar.importFile}</span>
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".md,.markdown,.tex,.txt"
          multiple
          hidden
          onChange={(e) => void handleFileChange(e)}
        />
      </div>

      <div
        className={`sidebar-dropzone ${dragging ? 'dragging' : ''}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => void handleDrop(e)}
      >
        <UploadCloud size={14} />
        <span>{t.sidebar.dropHint}</span>
      </div>

      <div className="sidebar-scroll">
        <div className="sidebar-section-title">
          <span>{t.sidebar.documents}</span>
          <span>{documents.length}</span>
        </div>

        {documents.map((doc) => {
          const isActive = doc.id === activeDoc.id;
          return (
            <div
              key={doc.id}
              className={`doc-item ${isActive ? 'active' : ''}`}
              role="button"
              tabIndex={0}
              onClick={() => selectDocument(doc.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') selectDocument(doc.id);
              }}
            >
              {doc.format === 'tex' ? <FileCode2 size={14} /> : <FileText size={14} />}
              <div className="doc-item-main">
                <div className="doc-item-title">{doc.title}</div>
                <div className="doc-item-meta">
                  <span className="format-badge">.{doc.format}</span>
                  <span>{doc.saved ? t.sidebar.saved : t.sidebar.saving}</span>
                </div>
              </div>
              {documents.length > 1 && (
                <button
                  type="button"
                  className="doc-delete-btn"
                  title={t.sidebar.deleteDoc}
                  onClick={(e) => {
                    e.stopPropagation();
                    deleteDocument(doc.id);
                  }}
                >
                  <Trash2 size={13} />
                </button>
              )}
            </div>
          );
        })}

        <div className="sidebar-section-title" style={{ marginTop: 10 }}>
          <span>{t.sidebar.templates}</span>
          <BookOpen size={12} />
        </div>

        {templates.map((tpl) => (
          <button
            key={tpl.id}
            type="button"
            className="template-card"
            onClick={() => createFromTemplate(tpl.id)}
            title={t.sidebar.useTemplate}
          >
            <div className="template-card-title">
              {settings.language === 'zh-CN' ? tpl.titleZh : tpl.titleEn}
            </div>
            <div className="template-card-meta">
              <span>{settings.language === 'zh-CN' ? tpl.courseZh : tpl.courseEn}</span>
              <span className="format-badge">{tpl.recommendedPaper}</span>
            </div>
          </button>
        ))}

        <div className="sidebar-section-title" style={{ marginTop: 10 }}>
          <span>{t.sidebar.history}</span>
          <Clock size={12} />
        </div>

        {history.length === 0 ? (
          <div style={{ padding: '4px 8px', fontSize: 11.5, color: 'var(--text-tertiary)' }}>
            {t.sidebar.noHistory}
          </div>
        ) : (
          history.slice(0, 6).map((item) => (
            <div key={item.id} className="history-row">
              <div style={{ fontWeight: 500, color: 'var(--text-primary)' }}>{item.docTitle}</div>
              <div style={{ color: 'var(--text-tertiary)', display: 'flex', justifyContent: 'space-between', marginTop: 2 }}>
                <span>
                  {item.hand.replace('preset:', '')} · {item.look}
                </span>
                <span>{item.timestamp}</span>
              </div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
};
