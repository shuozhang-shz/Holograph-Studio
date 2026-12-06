import { describe, expect, it } from 'vitest';
import {
  clampHeaderPosition,
  DEFAULT_HEADER_ANCHORS,
  extractParentDir,
  resolveHeaderOverlayBox,
  sanitizeExportFilename,
  snapHeaderPosition,
} from '../headerGeometry';

describe('headerGeometry', () => {
  it('clamps normalized header coordinates within safe page margins', () => {
    expect(clampHeaderPosition({ x: -0.2, y: 1.5 })).toEqual({ x: 0.025, y: 0.96 });
    expect(clampHeaderPosition({ x: 1.2, y: 0.0 })).toEqual({ x: 0.975, y: 0.018 });
    expect(clampHeaderPosition({ x: 0.325, y: 0.185 })).toEqual({ x: 0.325, y: 0.185 });
  });

  it('snaps gently to left/center/right and top baseline guides within 1.5% threshold', () => {
    const snappedCenter = snapHeaderPosition({ x: 0.509, y: 0.062 }, DEFAULT_HEADER_ANCHORS, 0.015);
    expect(snappedCenter.pos).toEqual({ x: 0.5, y: 0.055 });
    expect(snappedCenter.guides.map((g) => g.labelKey)).toEqual(['center', 'top']);

    const freePos = snapHeaderPosition({ x: 0.31, y: 0.22 }, DEFAULT_HEADER_ANCHORS, 0.015);
    expect(freePos.pos).toEqual({ x: 0.31, y: 0.22 });
    expect(freePos.guides).toHaveLength(0);
  });

  it('uses backend headerBox directly when idle and preserves its dimensions while dragging', () => {
    const backendBox = { x: 0.62, y: 0.04, w: 0.28, h: 0.036, cx: 0.76, cy: 0.058 };

    const idleBox = resolveHeaderOverlayBox(
      '李明 理论力学',
      'right',
      { x: 0.84, y: 0.055 },
      backendBox,
      DEFAULT_HEADER_ANCHORS,
      false,
    );
    expect(idleBox).toEqual(backendBox);

    const draggedBox = resolveHeaderOverlayBox(
      '李明 理论力学',
      'custom',
      { x: 0.3, y: 0.2 },
      backendBox,
      DEFAULT_HEADER_ANCHORS,
      true,
    );
    expect(draggedBox.w).toBeCloseTo(0.28, 4);
    expect(draggedBox.h).toBeCloseTo(0.036, 4);
    expect(draggedBox.x).toBeCloseTo(0.3 - 0.14, 4);
    expect(draggedBox.y).toBeCloseTo(0.2 - 0.018, 4);
  });

  it('sanitizes export filenames and extracts parent directories across Windows and macOS', () => {
    expect(sanitizeExportFilename('连续介质力学: 作业/3?', 'pdf')).toBe('连续介质力学_作业_3.pdf');
    expect(sanitizeExportFilename('hw3.pdf', 'pdf')).toBe('hw3.pdf');
    expect(sanitizeExportFilename('   ', 'png')).toBe('holograph_homework.png');
    expect(sanitizeExportFilename('力学作业', 'all')).toBe('力学作业');

    expect(extractParentDir('D:\\Homework\\作业3_最终版.pdf')).toBe('D:\\Homework');
    expect(extractParentDir('D:\\作业3.pdf')).toBe('D:\\');
    expect(extractParentDir('/Users/alice/Documents/hw3.pdf')).toBe('/Users/alice/Documents');
  });
});
