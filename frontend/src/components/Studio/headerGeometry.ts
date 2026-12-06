import type { HeaderAlign, HeaderBox, HeaderPosition } from '../../types/holograph';

export const DEFAULT_HEADER_ANCHORS: Record<Exclude<HeaderAlign, 'custom'>, HeaderPosition> = {
  left: { x: 0.14, y: 0.055 },
  center: { x: 0.5, y: 0.055 },
  right: { x: 0.84, y: 0.055 },
};

export interface SnapGuide {
  axis: 'x' | 'y';
  pos: number; // normalized [0, 1]
  labelKey: 'left' | 'center' | 'right' | 'top';
}

export interface SnapResult {
  pos: HeaderPosition;
  guides: SnapGuide[];
}

export const HEADER_BOUNDS = {
  minX: 0.025,
  maxX: 0.975,
  minY: 0.018,
  maxY: 0.96,
} as const;

export function clampHeaderPosition(pos: HeaderPosition): HeaderPosition {
  return {
    x: Number(Math.max(HEADER_BOUNDS.minX, Math.min(HEADER_BOUNDS.maxX, pos.x)).toFixed(4)),
    y: Number(Math.max(HEADER_BOUNDS.minY, Math.min(HEADER_BOUNDS.maxY, pos.y)).toFixed(4)),
  };
}

/**
 * Computes gentle Keynote-style alignment snapping within threshold (default 1.5% of page).
 * Snaps center/anchor X against left margin, horizontal center (0.5), and right margin,
 * and Y against the default top header baseline.
 */
export function snapHeaderPosition(
  raw: HeaderPosition,
  anchors: Record<Exclude<HeaderAlign, 'custom'>, HeaderPosition> = DEFAULT_HEADER_ANCHORS,
  threshold = 0.015,
): SnapResult {
  let { x, y } = clampHeaderPosition(raw);
  const guides: SnapGuide[] = [];

  const xTargets: Array<{ pos: number; labelKey: SnapGuide['labelKey'] }> = [
    { pos: anchors.left.x, labelKey: 'left' },
    { pos: anchors.center.x, labelKey: 'center' },
    { pos: anchors.right.x, labelKey: 'right' },
  ];

  let bestX: { pos: number; labelKey: SnapGuide['labelKey']; dist: number } | null = null;
  for (const t of xTargets) {
    const dist = Math.abs(x - t.pos);
    if (dist <= threshold && (!bestX || dist < bestX.dist)) {
      bestX = { ...t, dist };
    }
  }
  if (bestX) {
    x = bestX.pos;
    guides.push({ axis: 'x', pos: bestX.pos, labelKey: bestX.labelKey });
  }

  const topY = anchors.center.y;
  if (Math.abs(y - topY) <= threshold) {
    y = topY;
    guides.push({ axis: 'y', pos: topY, labelKey: 'top' });
  }

  return {
    pos: clampHeaderPosition({ x, y }),
    guides,
  };
}

/**
 * Computes overlay box percentages on Page 1.
 * Prefers backend-reported `headerBox` when available and not actively dragging;
 * otherwise derives a well-proportioned box from `headerAlign`, `headerPos`, and anchors.
 */
export function resolveHeaderOverlayBox(
  headerText: string,
  align: HeaderAlign,
  customPos: HeaderPosition,
  backendBox: HeaderBox | null,
  anchors: Record<Exclude<HeaderAlign, 'custom'>, HeaderPosition> = DEFAULT_HEADER_ANCHORS,
  isDragging = false,
): HeaderBox {
  if (!isDragging && backendBox && backendBox.w > 0 && backendBox.h > 0) {
    return backendBox;
  }
  const charLen = Math.max(4, Math.min(36, headerText.trim().length));
  const estW =
    backendBox && backendBox.w > 0
      ? backendBox.w
      : Math.min(0.68, Math.max(0.16, charLen * 0.02 + 0.05));
  const estH = backendBox && backendBox.h > 0 ? backendBox.h : 0.042;

  const anchor = align === 'custom' ? customPos : anchors[align];
  const leftX = anchor.x - estW * 0.5;
  const topY = anchor.y - estH * 0.5;

  return {
    x: Math.max(0.01, Math.min(0.99 - estW, leftX)),
    y: Math.max(0.01, Math.min(0.99 - estH, topY)),
    w: estW,
    h: estH,
    cx: anchor.x,
    cy: anchor.y,
  };
}

export function sanitizeExportFilename(title: string, extension: string): string {
  const cleaned = title
    .trim()
    .replace(/[<>:"/\\|?*\x00-\x1f]+/g, '_')
    .replace(/\s+/g, '_')
    .replace(/_+/g, '_')
    .replace(/^_+|_+$/g, '');
  const stem = cleaned || 'holograph_homework';
  const ext = extension.replace(/^\./, '').toLowerCase();
  if (!ext || ext === 'all') return stem;
  return stem.toLowerCase().endsWith(`.${ext}`) ? stem : `${stem}.${ext}`;
}

export function extractParentDir(filePath: string): string {
  const trimmed = filePath.trim();
  const lastSlash = Math.max(trimmed.lastIndexOf('/'), trimmed.lastIndexOf('\\'));
  if (lastSlash <= 0) return '';
  // Preserve drive root like "D:\" on Windows
  if (lastSlash === 2 && trimmed[1] === ':') {
    return trimmed.slice(0, 3);
  }
  return trimmed.slice(0, lastSlash);
}
