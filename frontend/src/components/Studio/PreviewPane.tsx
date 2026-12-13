import React, { useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Download,
  FileImage,
  FileText,
  FolderArchive,
  GripHorizontal,
  Info,
  Maximize2,
  Minimize2,
  Square,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import {
  DESK_OPTIONS,
  LOOK_MODES,
  PRESET_HANDS,
  resolveInkHex,
} from '../../data/catalog';
import { useStudio } from '../../state/StudioContext';
import type { ExportFormat, HeaderPosition, PaperTemplate } from '../../types/holograph';
import {
  clampHeaderPosition,
  resolveHeaderOverlayBox,
  snapHeaderPosition,
  type SnapGuide,
} from './headerGeometry';

interface ParsedLine {
  kind: 'heading' | 'math' | 'tikz' | 'text';
  text: string;
}

function parsePreviewLines(markdown: string): ParsedLine[] {
  const lines = markdown.split('\n');
  const out: ParsedLine[] = [];
  let inCode = false;
  let inMath = false;
  let mathBuf: string[] = [];

  for (const raw of lines) {
    const trimmed = raw.trim();
    if (trimmed.startsWith('```tikz') || trimmed.startsWith('```circuitikz')) {
      inCode = true;
      out.push({ kind: 'tikz', text: trimmed.includes('circuit') ? 'circuitikz' : 'tikz' });
      continue;
    }
    if (trimmed.startsWith('```')) {
      inCode = !inCode;
      continue;
    }
    if (inCode) continue;

    if (trimmed === '$$' || trimmed.startsWith('\\begin{align') || trimmed.startsWith('\\end{align')) {
      if (trimmed.startsWith('\\end{align') || (trimmed === '$$' && inMath)) {
        if (mathBuf.length > 0) {
          out.push({ kind: 'math', text: mathBuf.join('  ') });
          mathBuf = [];
        }
        inMath = false;
      } else {
        inMath = true;
      }
      continue;
    }
    if (inMath) {
      mathBuf.push(trimmed);
      continue;
    }
    if (!trimmed) continue;
    if (trimmed.startsWith('#')) {
      out.push({ kind: 'heading', text: trimmed.replace(/^#+\s*/, '') });
    } else {
      out.push({ kind: 'text', text: trimmed });
    }
  }
  if (mathBuf.length > 0) {
    out.push({ kind: 'math', text: mathBuf.join('  ') });
  }
  return out;
}

function paperBackgroundCss(paperId: string, paperList: PaperTemplate[]): React.CSSProperties {
  const tpl = paperList.find((p) => p.id === paperId) ?? paperList[0];
  const base: React.CSSProperties = {
    backgroundColor: tpl.bgHex,
  };

  if (
    tpl.pattern === 'ruled' ||
    tpl.pattern === 'two_column' ||
    tpl.pattern === 'answer_sheet' ||
    tpl.pattern === 'lab_report' ||
    tpl.pattern === 'cornell'
  ) {
    base.backgroundImage = `repeating-linear-gradient(to bottom, transparent 0px, transparent 27px, ${tpl.ruleHex} 27px, ${tpl.ruleHex} 28px)`;
    base.backgroundPosition = '0 54px';
  } else if (tpl.pattern === 'grid' || tpl.pattern === 'engineering') {
    base.backgroundImage = `linear-gradient(to right, ${tpl.ruleHex} 1px, transparent 1px), linear-gradient(to bottom, ${tpl.ruleHex} 1px, transparent 1px)`;
    base.backgroundSize = tpl.id === 'grid4' ? '15px 15px' : '19px 19px';
  } else if (tpl.pattern === 'graph') {
    base.backgroundImage = `linear-gradient(to right, ${tpl.ruleHex}66 1px, transparent 1px), linear-gradient(to bottom, ${tpl.ruleHex}66 1px, transparent 1px), linear-gradient(to right, ${tpl.ruleHex} 1px, transparent 1px), linear-gradient(to bottom, ${tpl.ruleHex} 1px, transparent 1px)`;
    base.backgroundSize = '8px 8px, 8px 8px, 40px 40px, 40px 40px';
  } else if (tpl.pattern === 'dots') {
    base.backgroundImage = `radial-gradient(${tpl.ruleHex} 1.1px, transparent 1.1px)`;
    base.backgroundSize = '18px 18px';
  }
  return base;
}

interface DragSession {
  pointerId: number;
  startClientX: number;
  startClientY: number;
  startAnchor: HeaderPosition;
  latestPos: HeaderPosition;
  moved: boolean;
  frameWidth: number;
  frameHeight: number;
}

export const PreviewPane: React.FC = () => {
  const {
    t,
    settings,
    activeDoc,
    papers,
    options,
    updateOptions,
    headerBox,
    headerAnchors,
    renderedPages,
    renderMode,
    isRendering,
    renderProgress,
    renderStageLabel,
    lastRenderDuration,
    triggerRender,
    cancelRender,
    quickExportActive,
    health,
  } = useStudio();

  const [zoom, setZoom] = useState(1.0);
  const [currentPage, setCurrentPage] = useState(1);
  const [exportOpen, setExportOpen] = useState(false);

  const paperFrameRef = useRef<HTMLDivElement>(null);
  const dragSessionRef = useRef<DragSession | null>(null);
  const [dragPos, setDragPos] = useState<HeaderPosition | null>(null);
  const [activeGuides, setActiveGuides] = useState<SnapGuide[]>([]);

  const paperTpl = useMemo(
    () => papers.find((p) => p.id === options.paper) ?? papers[0],
    [options.paper, papers],
  );
  const presetInfo = useMemo(
    () => PRESET_HANDS.find((h) => h.handKey === options.hand),
    [options.hand],
  );
  const deskInfo = useMemo(
    () => DESK_OPTIONS.find((d) => d.id === options.desk) ?? DESK_OPTIONS[0],
    [options.desk],
  );

  const parsedLines = useMemo(() => parsePreviewLines(activeDoc.content), [activeDoc.content]);
  const linesPerPage = 16;
  const simTotalPages = Math.max(
    1,
    Math.min(options.maxPages ?? 10, Math.ceil(parsedLines.length / linesPerPage)),
  );
  const totalPages = renderMode === 'live' ? Math.max(1, renderedPages.length) : simTotalPages;
  const safePage = Math.min(currentPage, totalPages);
  const visibleLines = parsedLines.slice((safePage - 1) * linesPerPage, safePage * linesPerPage);

  const activeLivePage = renderMode === 'live' ? renderedPages[safePage - 1] : undefined;
  const isPhotoLook = options.look === 'photo' || options.look === 'scan' || options.look === 'scanapp';
  const inkHex = resolveInkHex(options.ink, options.paper);
  const hasHeaderOnPage1 = safePage === 1 && options.header.trim().length > 0;
  const isDraggingHeader = dragPos !== null;

  const sheetFilter = useMemo(() => {
    if (options.look === 'scanapp') {
      if (options.scanMode === 'bw') return 'grayscale(1) contrast(1.55) brightness(1.06)';
      if (options.scanMode === 'gray') return 'grayscale(1) contrast(1.12)';
      return 'contrast(1.12) saturate(1.08)';
    }
    if (options.look === 'scan') return 'contrast(1.06) brightness(1.02)';
    if (options.look === 'photo') {
      if (options.light === 'lamp') return 'sepia(0.14) contrast(1.04) brightness(0.97)';
      if (options.light === 'shadow') return 'contrast(1.08) brightness(0.93)';
      if (options.light === 'flash') return 'contrast(1.12) brightness(1.07)';
    }
    return 'none';
  }, [options.look, options.scanMode, options.light]);

  const effectiveHeaderPos = dragPos ?? (options.headerAlign === 'custom' ? options.headerPos : headerAnchors[options.headerAlign]);

  const overlayBox = useMemo(
    () =>
      resolveHeaderOverlayBox(
        options.header,
        isDraggingHeader ? 'custom' : options.headerAlign,
        effectiveHeaderPos,
        headerBox,
        headerAnchors,
        isDraggingHeader,
      ),
    [options.header, isDraggingHeader, options.headerAlign, effectiveHeaderPos, headerBox, headerAnchors],
  );

  const handleHeaderPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 || !paperFrameRef.current) return;
    e.preventDefault();
    e.stopPropagation();

    const rect = paperFrameRef.current.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;

    const currentCenter: HeaderPosition =
      overlayBox.cx !== undefined && overlayBox.cy !== undefined
        ? { x: overlayBox.cx, y: overlayBox.cy }
        : {
            x: overlayBox.x + overlayBox.w * 0.5,
            y: overlayBox.y + overlayBox.h * 0.5,
          };
    const clampedStart = clampHeaderPosition(currentCenter);

    dragSessionRef.current = {
      pointerId: e.pointerId,
      startClientX: e.clientX,
      startClientY: e.clientY,
      startAnchor: clampedStart,
      latestPos: clampedStart,
      moved: false,
      frameWidth: rect.width,
      frameHeight: rect.height,
    };
    setDragPos(clampedStart);
    setActiveGuides([]);
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handleHeaderPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const sess = dragSessionRef.current;
    if (!sess || sess.pointerId !== e.pointerId) return;
    e.preventDefault();

    const dxPx = e.clientX - sess.startClientX;
    const dyPx = e.clientY - sess.startClientY;
    if (!sess.moved && Math.hypot(dxPx, dyPx) < 3) {
      return;
    }
    sess.moved = true;

    const dxNorm = dxPx / sess.frameWidth;
    const dyNorm = dyPx / sess.frameHeight;
    const raw: HeaderPosition = {
      x: sess.startAnchor.x + dxNorm,
      y: sess.startAnchor.y + dyNorm,
    };
    const snapped = snapHeaderPosition(raw, headerAnchors, 0.015);
    sess.latestPos = snapped.pos;
    setDragPos(snapped.pos);
    setActiveGuides(snapped.guides);
  };

  const finishHeaderDrag = (e: React.PointerEvent<HTMLDivElement>, cancelled: boolean) => {
    const sess = dragSessionRef.current;
    if (!sess || sess.pointerId !== e.pointerId) return;
    dragSessionRef.current = null;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }

    const finalPos = sess.latestPos;
    const didMove = sess.moved;
    setDragPos(null);
    setActiveGuides([]);

    if (cancelled || !didMove) return;

    const nextPatch = {
      headerAlign: 'custom' as const,
      headerPos: finalPos,
    };
    updateOptions(nextPatch);
    if (health?.connection === 'live') {
      void triggerRender(nextPatch);
    }
  };

  const handleExport = async (fmt: ExportFormat) => {
    setExportOpen(false);
    await quickExportActive(fmt);
  };

  const messyJitter = (idx: number) => {
    const seedMix = Math.sin((idx + 1) * 12.9898 + options.seed * 0.713) * 43758.5453;
    const frac = seedMix - Math.floor(seedMix) - 0.5;
    const scale = options.useSplitMessy ? options.messyText : options.messy;
    return {
      rot: frac * scale * 1.4,
      shiftY: frac * scale * 2.2,
    };
  };

  const snapLabelFor = (k: SnapGuide['labelKey']) => {
    if (k === 'left') return t.preview.snapLeft;
    if (k === 'center') return t.preview.snapCenter;
    if (k === 'right') return t.preview.snapRight;
    return t.preview.snapTop;
  };

  const simHeaderAlign = isDraggingHeader ? 'custom' : options.headerAlign;
  const simHeaderUsesAbsolute =
    hasHeaderOnPage1 &&
    ((paperTpl.pattern !== 'answer_sheet' && paperTpl.pattern !== 'lab_report') ||
      simHeaderAlign !== 'right');

  return (
    <section className="preview-pane">
      <div className="pane-subheader">
        <div className="look-tabs" role="tablist" aria-label="Render Look Mode">
          {LOOK_MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              role="tab"
              aria-selected={options.look === m.id}
              className={`look-tab ${options.look === m.id ? 'active' : ''}`}
              onClick={() => updateOptions({ look: m.id })}
            >
              {settings.language === 'zh-CN' ? m.zh : m.en}
            </button>
          ))}
        </div>

        <div className="preview-controls">
          <div className="zoom-pill">
            <button
              type="button"
              className="icon-btn"
              style={{ width: 24, height: 24 }}
              onClick={() => setZoom((z) => Math.max(0.55, Number((z - 0.1).toFixed(2))))}
              title={t.preview.zoomOut}
            >
              <ZoomOut size={13} />
            </button>
            <span style={{ minWidth: 38, textAlign: 'center' }}>{Math.round(zoom * 100)}%</span>
            <button
              type="button"
              className="icon-btn"
              style={{ width: 24, height: 24 }}
              onClick={() => setZoom((z) => Math.min(1.6, Number((z + 0.1).toFixed(2))))}
              title={t.preview.zoomIn}
            >
              <ZoomIn size={13} />
            </button>
            <button
              type="button"
              className="icon-btn"
              style={{ width: 24, height: 24 }}
              onClick={() => setZoom(1.0)}
              title={t.preview.fitWidth}
            >
              <Maximize2 size={12} />
            </button>
            <button
              type="button"
              className="icon-btn"
              style={{ width: 24, height: 24 }}
              onClick={() => setZoom(0.78)}
              title={t.preview.fitPage}
            >
              <Minimize2 size={12} />
            </button>
          </div>

          <div className="zoom-pill">
            <button
              type="button"
              className="icon-btn"
              style={{ width: 22, height: 24 }}
              disabled={safePage <= 1}
              onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
              title={t.preview.prevPage}
            >
              <ChevronLeft size={13} />
            </button>
            <span style={{ padding: '0 4px' }}>
              {safePage} / {totalPages}
            </span>
            <button
              type="button"
              className="icon-btn"
              style={{ width: 22, height: 24 }}
              disabled={safePage >= totalPages}
              onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
              title={t.preview.nextPage}
            >
              <ChevronRight size={13} />
            </button>
          </div>

          <div className="dropdown-anchor">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setExportOpen((v) => !v)}
            >
              <Download size={13} />
              <span>{t.preview.exportBtn}</span>
            </button>
            {exportOpen && (
              <div className="dropdown-menu">
                <button type="button" className="dropdown-item" onClick={() => void handleExport('pdf')}>
                  <FileText size={14} />
                  <span>{t.preview.exportPdf}</span>
                </button>
                <button type="button" className="dropdown-item" onClick={() => void handleExport('png')}>
                  <FileImage size={14} />
                  <span>{t.preview.exportPng}</span>
                </button>
                <button type="button" className="dropdown-item" onClick={() => void handleExport('jpg')}>
                  <FileImage size={14} />
                  <span>{t.preview.exportJpg}</span>
                </button>
                <button type="button" className="dropdown-item" onClick={() => void handleExport('all')}>
                  <FolderArchive size={14} />
                  <span>{t.preview.exportAll}</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {health?.connection !== 'live' && (
        <div className="preview-banner info">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Info size={14} style={{ color: 'var(--accent)', flexShrink: 0 }} />
            <span>
              {health?.connection === 'starting' ? (
                <>
                  <strong>{t.app.statusStarting}</strong> ·{' '}
                  {settings.language === 'zh-CN'
                    ? '内置 Python 本地引擎正在初始化（首次启动可能需 10–30 秒），就绪后将自动切换为真实手写渲染。'
                    : 'Local Python engine is booting (first launch may take 10–30s); live rendering will activate automatically.'}
                </>
              ) : (
                <>
                  <strong>{t.preview.offlineBannerTitle}</strong> · {t.preview.offlineBannerDesc}
                </>
              )}
            </span>
          </div>
        </div>
      )}

      {paperTpl.screenOnly && isPhotoLook && (
        <div className="preview-banner warning">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <AlertTriangle size={14} style={{ flexShrink: 0 }} />
            <span>{t.preview.screenOnlyWarning}</span>
          </div>
        </div>
      )}

      <div className="preview-stage" onClick={() => exportOpen && setExportOpen(false)}>
        <div
          className="preview-desk-backdrop"
          style={{
            width: zoom > 1 ? 'max-content' : '100%',
            maxWidth: zoom > 1 ? 'none' : '100%',
            background: options.look === 'photo' && !activeLivePage?.url ? deskInfo.swatch : 'transparent',
            padding: options.look === 'photo' && !activeLivePage?.url ? 20 : 0,
            boxShadow: options.look === 'photo' && !activeLivePage?.url ? 'var(--shadow-md)' : 'none',
          }}
        >
          <div className="paper-frame-wrapper" ref={paperFrameRef}>
            {activeLivePage?.url ? (
              <img
                src={activeLivePage.url}
                alt={`Rendered page ${safePage}`}
                className="paper-sheet"
                draggable={false}
                style={{
                  width:
                    zoom > 1
                      ? `${Math.round(560 * zoom)}px`
                      : zoom < 1
                        ? `min(${Math.round(560 * zoom)}px, ${Math.round(100 * zoom)}%)`
                        : 'min(560px, 100%)',
                  maxWidth: zoom > 1 ? 'none' : '100%',
                }}
              />
            ) : (
              <div
                className={`paper-sheet ${options.look === 'photo' ? `deform-${options.deform}` : ''}`}
                style={{
                  ...paperBackgroundCss(paperTpl.id, papers),
                  width:
                    zoom > 1
                      ? `${Math.round(560 * zoom)}px`
                      : zoom < 1
                        ? `min(${Math.round(560 * zoom)}px, ${Math.round(100 * zoom)}%)`
                        : 'min(560px, 100%)',
                  maxWidth: zoom > 1 ? 'none' : '100%',
                  transform: options.look === 'photo' ? 'rotate(-0.6deg)' : 'none',
                  filter: sheetFilter,
                  color: inkHex,
                  opacity: options.pen === 'pencil' ? 0.82 : 0.96,
                }}
              >
                {/* Margin Line */}
                {paperTpl.marginHex && (
                  <div
                    style={{
                      position: 'absolute',
                      top: 0,
                      bottom: 0,
                      left: paperTpl.pattern === 'cornell' ? 142 : 66,
                      width: 1.5,
                      background: paperTpl.marginHex,
                      opacity: 0.75,
                      pointerEvents: 'none',
                    }}
                  />
                )}

                {/* Answer Sheet / Lab Report Printed Header */}
                {(paperTpl.pattern === 'answer_sheet' || paperTpl.pattern === 'lab_report') && (
                  <div
                    style={{
                      padding: '16px 36px 8px',
                      borderBottom: `1.5px solid ${paperTpl.ruleHex}`,
                      fontSize: 11,
                      color: '#6b7280',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'baseline',
                    }}
                  >
                    <span style={{ fontWeight: 600, letterSpacing: '0.2em' }}>
                      {paperTpl.pattern === 'lab_report' ? '实 验 报 告' : '作 业 纸'}
                    </span>
                    <span style={{ fontFamily: 'var(--font-hand-zh)', color: inkHex, fontSize: 13 }}>
                      {options.header || '姓名 ______ 学号 ________'}
                    </span>
                  </div>
                )}

                {/* Standard Positioned Header on Page 1 (Offline Simulation) */}
                {simHeaderUsesAbsolute && (
                  <div
                    style={{
                      position: 'absolute',
                      left:
                        simHeaderAlign === 'custom'
                          ? `${effectiveHeaderPos.x * 100}%`
                          : simHeaderAlign === 'left'
                            ? '7%'
                            : simHeaderAlign === 'center'
                              ? '50%'
                              : 'auto',
                      right: simHeaderAlign === 'right' ? '7%' : 'auto',
                      top:
                        simHeaderAlign === 'custom'
                          ? `${effectiveHeaderPos.y * 100}%`
                          : `${headerAnchors[simHeaderAlign].y * 100}%`,
                      transform:
                        simHeaderAlign === 'custom'
                          ? `translate(-50%, -50%) skewX(${presetInfo?.slantDeg ?? -1.5}deg)`
                          : simHeaderAlign === 'center'
                            ? `translate(-50%, -50%) skewX(${presetInfo?.slantDeg ?? -1.5}deg)`
                            : `translateY(-50%) skewX(${presetInfo?.slantDeg ?? -1.5}deg)`,
                      fontFamily: 'var(--font-hand-zh)',
                      fontSize: 13.5,
                      opacity: 0.9,
                      whiteSpace: 'nowrap',
                      pointerEvents: 'none',
                      zIndex: 3,
                    }}
                  >
                    {options.header}
                  </div>
                )}

                {/* Simulated Handwritten Body */}
                <div
                  style={{
                    padding:
                      paperTpl.pattern === 'cornell'
                        ? '48px 34px 48px 158px'
                        : paperTpl.marginHex
                          ? '48px 38px 48px 80px'
                          : '48px 42px 48px',
                    fontFamily: 'var(--font-hand-zh)',
                    fontSize:
                      options.hand === 'preset:big'
                        ? 17.5
                        : options.hand === 'preset:small'
                          ? 13.5
                          : 15.5,
                    fontWeight: Math.min(700, Math.round((presetInfo?.weight ?? 450) * (0.85 + options.penWidth * 0.15))),
                    letterSpacing: `${presetInfo?.letterSpacing ?? 0.02}em`,
                    lineHeight: '28px',
                  }}
                >
                  {visibleLines.map((ln, idx) => {
                    const j = messyJitter(idx);
                    const slant = presetInfo?.slantDeg ?? -2;
                    if (ln.kind === 'heading') {
                      return (
                        <div
                          key={idx}
                          style={{
                            fontSize: '1.22em',
                            fontWeight: 600,
                            marginBottom: 10,
                            transform: `skewX(${slant}deg) rotate(${j.rot * 0.5}deg)`,
                          }}
                        >
                          {ln.text}
                        </div>
                      );
                    }
                    if (ln.kind === 'tikz') {
                      return (
                        <div
                          key={idx}
                          style={{
                            margin: '12px 0 14px',
                            padding: '12px 14px',
                            borderRadius: 6,
                            border: `1.5px ${options.figureStyle === 'ruler' ? 'solid' : 'dashed'} ${inkHex}66`,
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: 12,
                          }}
                        >
                          <svg width="160" height="72" viewBox="0 0 160 72" fill="none">
                            <path
                              d={
                                options.figureStyle === 'ruler'
                                  ? 'M 14 60 L 130 60 L 130 14 Z'
                                  : 'M 14 60 Q 72 58 130 61 Q 129 37 130 14 Q 70 38 14 60'
                              }
                              stroke={inkHex}
                              strokeWidth={1.6 * options.penWidth}
                              strokeLinecap="round"
                            />
                            <rect
                              x="64"
                              y="26"
                              width="24"
                              height="14"
                              transform="rotate(-22 76 33)"
                              stroke={inkHex}
                              strokeWidth={1.4 * options.penWidth}
                            />
                            <path
                              d="M 76 32 L 76 58 M 72 52 L 76 58 L 80 52"
                              stroke={inkHex}
                              strokeWidth={1.4 * options.penWidth}
                              strokeLinecap="round"
                            />
                          </svg>
                          <div style={{ fontSize: 12, opacity: 0.8 }}>
                            <div>{ln.text.toUpperCase()} Vector → Hand Strokes</div>
                            <div style={{ fontSize: 11, opacity: 0.7 }}>
                              {options.figureStyle === 'ruler' ? 'Ruler Straight Mode' : 'Freehand Stroke Mode'}
                            </div>
                          </div>
                        </div>
                      );
                    }
                    if (ln.kind === 'math') {
                      return (
                        <div
                          key={idx}
                          style={{
                            margin: '8px 0 12px',
                            padding: '4px 14px',
                            fontStyle: 'italic',
                            fontSize: '0.96em',
                            transform: `skewX(${slant - 2}deg) translateY(${j.shiftY}px)`,
                            wordBreak: 'break-word',
                          }}
                        >
                          {ln.text.replace(
                            /\\(frac|dfrac|sqrt|partial|int|sum|cdot|quad|qquad|Rightarrow|approx|in|neq|dots|sin|cos|theta|lambda|sigma|mu|pi|Phi|xi|square)/g,
                            (_, cmd: string) => {
                              const sym: Record<string, string> = {
                                theta: 'θ',
                                lambda: 'λ',
                                sigma: 'σ',
                                mu: 'μ',
                                pi: 'π',
                                Phi: 'Φ',
                                xi: 'ξ',
                                partial: '∂',
                                int: '∫',
                                sum: '∑',
                                cdot: '·',
                                Rightarrow: '⇒',
                                approx: '≈',
                                in: '∈',
                                neq: '≠',
                                dots: '…',
                                square: '□',
                                quad: '  ',
                                qquad: '   ',
                              };
                              return sym[cmd] ?? cmd;
                            },
                          )}
                        </div>
                      );
                    }
                    return (
                      <div
                        key={idx}
                        style={{
                          marginBottom: 4,
                          transform: `skewX(${slant}deg) translateY(${j.shiftY}px) rotate(${j.rot}deg)`,
                        }}
                      >
                        {ln.text}
                      </div>
                    );
                  })}
                </div>

                {/* Page Number */}
                {options.pageNumbers && (
                  <div
                    style={{
                      position: 'absolute',
                      bottom: 16,
                      left: 0,
                      right: 0,
                      textAlign: 'center',
                      fontFamily: 'var(--font-hand-zh)',
                      fontSize: 12.5,
                      opacity: 0.72,
                    }}
                  >
                    - {safePage} -
                  </div>
                )}
              </div>
            )}

            {/* Keynote-style Interactive Page-1 Draggable Header Overlay */}
            {hasHeaderOnPage1 && (
              <div className="header-drag-layer" aria-label={t.preview.dragHeaderPill}>
                {isDraggingHeader &&
                  activeGuides.map((g, idx) =>
                    g.axis === 'x' ? (
                      <div
                        key={`gx-${idx}`}
                        className="snap-guide-v"
                        style={{ left: `${g.pos * 100}%` }}
                      >
                        <span className="snap-guide-tag" style={{ top: 8, left: 4 }}>
                          {snapLabelFor(g.labelKey)}
                        </span>
                      </div>
                    ) : (
                      <div
                        key={`gy-${idx}`}
                        className="snap-guide-h"
                        style={{ top: `${g.pos * 100}%` }}
                      >
                        <span className="snap-guide-tag" style={{ left: 8, top: 4 }}>
                          {snapLabelFor(g.labelKey)}
                        </span>
                      </div>
                    ),
                  )}

                <div
                  role="button"
                  tabIndex={0}
                  className={`header-drag-box ${isDraggingHeader ? 'dragging' : ''} ${
                    overlayBox.y < 0.06 ? 'near-top' : ''
                  }`}
                  style={{
                    left: `${overlayBox.x * 100}%`,
                    top: `${overlayBox.y * 100}%`,
                    width: `${overlayBox.w * 100}%`,
                    height: `${overlayBox.h * 100}%`,
                  }}
                  title={t.inspector.headerDragHint}
                  onPointerDown={handleHeaderPointerDown}
                  onPointerMove={handleHeaderPointerMove}
                  onPointerUp={(e) => finishHeaderDrag(e, false)}
                  onPointerCancel={(e) => finishHeaderDrag(e, true)}
                >
                  <span className="header-drag-pill">
                    <GripHorizontal size={11} />
                    <span>
                      {isDraggingHeader
                        ? `X ${Math.round(effectiveHeaderPos.x * 100)}% · Y ${Math.round(effectiveHeaderPos.y * 100)}%`
                        : t.preview.dragHeaderPill}
                    </span>
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="preview-footer">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span>
            {isRendering ? renderStageLabel || t.preview.renderingStatus : t.preview.readyStatus}
          </span>
          {isRendering && (
            <>
              <div className="render-progress-track">
                <div className="render-progress-bar" style={{ width: `${renderProgress}%` }} />
              </div>
              <button
                type="button"
                className="btn btn-danger-ghost btn-sm"
                style={{ height: 22, padding: '0 7px', fontSize: 11 }}
                onClick={() => void cancelRender()}
              >
                <Square size={10} fill="currentColor" />
                <span>{t.preview.cancelRender}</span>
              </button>
            </>
          )}
          {!isRendering && lastRenderDuration !== null && (
            <span style={{ color: 'var(--text-tertiary)' }}>{lastRenderDuration}s</span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: 'var(--text-tertiary)' }}>
          <span>{options.hand}</span>
          <span>·</span>
          <span>{paperTpl.id}</span>
          <span>·</span>
          <span>seed #{options.seed}</span>
        </div>
      </div>
    </section>
  );
};
