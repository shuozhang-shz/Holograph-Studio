import React, { useEffect, useState } from 'react';
import { Download, X } from 'lucide-react';
import type { ExportFormat } from '../../types/holograph';

export interface SaveAsModalProps {
  open: boolean;
  title: string;
  format: ExportFormat;
  defaultFilename: string;
  defaultDir: string;
  filenameLabel: string;
  dirLabel: string;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: (fileName: string, dirPath: string) => void;
  onCancel: () => void;
}

export const SaveAsModal: React.FC<SaveAsModalProps> = ({
  open,
  title,
  format,
  defaultFilename,
  defaultDir,
  filenameLabel,
  dirLabel,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
}) => {
  const [fileName, setFileName] = useState(defaultFilename);
  const [dirPath, setDirPath] = useState(defaultDir);

  useEffect(() => {
    if (open) {
      setFileName(defaultFilename);
      setDirPath(defaultDir);
    }
  }, [open, defaultFilename, defaultDir]);

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedName = fileName.trim() || defaultFilename;
    const trimmedDir = dirPath.trim() || defaultDir;
    onConfirm(trimmedName, trimmedDir);
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="save-as-modal-title"
      onClick={onCancel}
    >
      <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Download size={16} style={{ color: 'var(--accent)' }} />
            <h2 id="save-as-modal-title" style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>
              {title}
            </h2>
            <span className="format-badge">{format.toUpperCase()}</span>
          </div>
          <button type="button" className="icon-btn" onClick={onCancel} aria-label={cancelLabel}>
            <X size={15} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div style={{ marginBottom: 12 }}>
            <div className="inspector-label" style={{ marginTop: 0 }}>
              <span>{filenameLabel}</span>
            </div>
            <input
              type="text"
              className="studio-input"
              value={fileName}
              onChange={(e) => setFileName(e.target.value)}
              autoFocus
            />
          </div>

          <div style={{ marginBottom: 16 }}>
            <div className="inspector-label" style={{ marginTop: 0 }}>
              <span>{dirLabel}</span>
            </div>
            <input
              type="text"
              className="studio-input"
              style={{ fontFamily: 'var(--font-mono)', fontSize: 12 }}
              value={dirPath}
              onChange={(e) => setDirPath(e.target.value)}
            />
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" className="btn btn-secondary" onClick={onCancel}>
              {cancelLabel}
            </button>
            <button type="submit" className="btn btn-primary">
              <Download size={13} />
              <span>{confirmLabel}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
