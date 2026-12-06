import React, { useMemo, useState } from 'react';
import {
  Camera,
  ChevronDown,
  ChevronRight,
  Dices,
  Feather,
  FileSpreadsheet,
  Move,
  PenTool,
  RotateCcw,
  Sliders,
} from 'lucide-react';
import {
  DEFORM_OPTIONS,
  DESK_OPTIONS,
  INK_PRESETS,
  LIGHT_OPTIONS,
  PEN_TYPES,
  STOCK_OPTIONS,
} from '../../data/catalog';
import { useStudio } from '../../state/StudioContext';
import type { PaperCategory, PaperTemplate } from '../../types/holograph';

function renderMiniPaperStyle(p: PaperTemplate): React.CSSProperties {
  const s: React.CSSProperties = { backgroundColor: p.bgHex };
  if (p.pattern === 'ruled' || p.pattern === 'two_column' || p.pattern === 'answer_sheet' || p.pattern === 'lab_report' || p.pattern === 'cornell') {
    s.backgroundImage = `repeating-linear-gradient(to bottom, transparent 0, transparent 4px, ${p.ruleHex} 4px, ${p.ruleHex} 5px)`;
  } else if (p.pattern === 'grid' || p.pattern === 'graph' || p.pattern === 'engineering') {
    s.backgroundImage = `linear-gradient(to right, ${p.ruleHex} 1px, transparent 1px), linear-gradient(to bottom, ${p.ruleHex} 1px, transparent 1px)`;
    s.backgroundSize = '5px 5px';
  } else if (p.pattern === 'dots') {
    s.backgroundImage = `radial-gradient(${p.ruleHex} 0.9px, transparent 0.9px)`;
    s.backgroundSize = '5px 5px';
  }
  return s;
}

export const InspectorPanel: React.FC = () => {
  const {
    t,
    settings,
    papers,
    options,
    updateOptions,
    randomizeSeed,
    headerAnchors,
    health,
    renderMode,
    triggerRender,
    presets,
    personalProfiles,
    setView,
  } = useStudio();

  const [handTab, setHandTab] = useState<'presets' | 'personal'>('presets');
  const [paperCategory, setPaperCategory] = useState<'all' | PaperCategory>('all');
  const [openSections, setOpenSections] = useState({
    hand: true,
    paper: true,
    pen: true,
    realism: true,
    photo: true,
  });

  const isZh = settings.language === 'zh-CN';

  const toggleSection = (key: keyof typeof openSections) => {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const filteredPapers = useMemo(
    () =>
      paperCategory === 'all'
        ? papers
        : papers.filter((p) => p.category === paperCategory),
    [paperCategory, papers],
  );

  const customHexValue = options.ink.startsWith('#') ? options.ink : '#1e2c6e';

  return (
    <aside className="inspector-pane">
      {/* 1. Handwriting Section */}
      <div className="inspector-section">
        <button
          type="button"
          className="inspector-section-header"
          onClick={() => toggleSection('hand')}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Feather size={14} style={{ color: 'var(--accent)' }} />
            <span>{t.inspector.handSection}</span>
          </span>
          {openSections.hand ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>

        {openSections.hand && (
          <>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
              <div className="look-tabs">
                <button
                  type="button"
                  className={`look-tab ${handTab === 'presets' ? 'active' : ''}`}
                  onClick={() => setHandTab('presets')}
                >
                  {t.inspector.presetsTab}
                </button>
                <button
                  type="button"
                  className={`look-tab ${handTab === 'personal' ? 'active' : ''}`}
                  onClick={() => setHandTab('personal')}
                >
                  {t.inspector.personalTab} ({personalProfiles.length})
                </button>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ fontSize: 11, padding: '0 4px', color: 'var(--accent)' }}
                onClick={() => setView('handwriting')}
              >
                {t.inspector.managePersonal}
              </button>
            </div>

            {handTab === 'presets' ? (
              <div className="hand-grid">
                {presets.map((h) => {
                  const active = options.hand === h.handKey;
                  return (
                    <button
                      key={h.id}
                      type="button"
                      className={`hand-chip ${active ? 'active' : ''}`}
                      onClick={() => updateOptions({ hand: h.handKey })}
                      title={h.handKey}
                    >
                      <div className="hand-chip-name">{isZh ? h.zh : h.en}</div>
                      <div className="hand-chip-tag">{isZh ? h.tagZh : h.tagEn}</div>
                    </button>
                  );
                })}
              </div>
            ) : personalProfiles.length === 0 ? (
              <div
                style={{
                  padding: 12,
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--bg-surface)',
                  border: '1px dashed var(--border-medium)',
                  fontSize: 11.5,
                  color: 'var(--text-secondary)',
                }}
              >
                {t.inspector.noPersonalHands}
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {personalProfiles.map((prof) => {
                  const active = options.hand === prof.handKey;
                  return (
                    <button
                      key={prof.name}
                      type="button"
                      className={`hand-chip ${active ? 'active' : ''}`}
                      style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 10px' }}
                      onClick={() => updateOptions({ hand: prof.handKey })}
                    >
                      <div>
                        <div className="hand-chip-name">{prof.name}</div>
                        <div className="hand-chip-tag">
                          {prof.glyphCount} glyphs · {prof.mode}
                        </div>
                      </div>
                      <span className="badge badge-success">{prof.calibrated ? 'Calib' : 'Raw'}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </>
        )}
      </div>

      {/* 2. Paper Templates Section (26+ templates) */}
      <div className="inspector-section">
        <button
          type="button"
          className="inspector-section-header"
          onClick={() => toggleSection('paper')}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <FileSpreadsheet size={14} style={{ color: 'var(--accent)' }} />
            <span>
              {t.inspector.paperSection} ({papers.length})
            </span>
          </span>
          {openSections.paper ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>

        {openSections.paper && (
          <>
            <div className="pill-filter-row">
              {(
                [
                  ['all', t.inspector.catAll],
                  ['ruled', t.inspector.catRuled],
                  ['grid', t.inspector.catGrid],
                  ['school', t.inspector.catSchool],
                  ['blank_dark', t.inspector.catBlankDark],
                ] as const
              ).map(([cat, label]) => (
                <button
                  key={cat}
                  type="button"
                  className={`pill-filter ${paperCategory === cat ? 'active' : ''}`}
                  onClick={() => setPaperCategory(cat)}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="paper-grid">
              {filteredPapers.map((p) => {
                const active = options.paper === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    className={`paper-card ${active ? 'active' : ''}`}
                    onClick={() => updateOptions({ paper: p.id })}
                    title={p.id}
                  >
                    <div className="paper-mini-swatch" style={renderMiniPaperStyle(p)}>
                      {p.marginHex && (
                        <div
                          style={{
                            position: 'absolute',
                            top: 0,
                            bottom: 0,
                            left: 5,
                            width: 1,
                            background: p.marginHex,
                          }}
                        />
                      )}
                    </div>
                    <div className="paper-card-label">
                      <div className="paper-card-name">{isZh ? p.zh : p.en}</div>
                      <div className="paper-card-sub">
                        {p.screenOnly ? t.inspector.screenOnlyTag : p.id}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </div>

      {/* 3. Pen & Ink Section */}
      <div className="inspector-section">
        <button
          type="button"
          className="inspector-section-header"
          onClick={() => toggleSection('pen')}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <PenTool size={14} style={{ color: 'var(--accent)' }} />
            <span>{t.inspector.penSection}</span>
          </span>
          {openSections.pen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>

        {openSections.pen && (
          <>
            <div className="pen-grid">
              {PEN_TYPES.map((pen) => (
                <button
                  key={pen.id}
                  type="button"
                  className={`pen-card ${options.pen === pen.id ? 'active' : ''}`}
                  onClick={() => updateOptions({ pen: pen.id })}
                >
                  <div className="hand-chip-name">{isZh ? pen.zh : pen.en}</div>
                  <div className="hand-chip-tag">{isZh ? pen.descZh : pen.descEn}</div>
                </button>
              ))}
            </div>

            <div className="inspector-label">
              <span>{t.inspector.inkColor}</span>
              <span className="inspector-value">{options.ink}</span>
            </div>
            <div className="ink-row">
              {INK_PRESETS.map((ink) => (
                <button
                  key={ink.id}
                  type="button"
                  className={`ink-swatch ${options.ink === ink.id ? 'active' : ''}`}
                  style={{ backgroundColor: ink.hex }}
                  title={isZh ? ink.zh : ink.en}
                  onClick={() => updateOptions({ ink: ink.id })}
                />
              ))}
              <input
                type="color"
                className="color-input-swatch"
                value={customHexValue}
                title={t.inspector.customColor}
                onChange={(e) => updateOptions({ ink: e.target.value })}
              />
            </div>

            <div className="inspector-label">
              <span>{t.inspector.penWidth}</span>
              <span className="inspector-value">{options.penWidth.toFixed(2)}×</span>
            </div>
            <input
              type="range"
              className="studio-range"
              min={0.5}
              max={2.0}
              step={0.05}
              value={options.penWidth}
              onChange={(e) => updateOptions({ penWidth: Number(e.target.value) })}
            />
          </>
        )}
      </div>

      {/* 4. Realism & Layout Section */}
      <div className="inspector-section">
        <button
          type="button"
          className="inspector-section-header"
          onClick={() => toggleSection('realism')}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Sliders size={14} style={{ color: 'var(--accent)' }} />
            <span>{t.inspector.realismSection}</span>
          </span>
          {openSections.realism ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>

        {openSections.realism && (
          <>
            <div className="inspector-label">
              <span>{t.inspector.messyLabel}</span>
              <span className="inspector-value">{options.messy.toFixed(1)}</span>
            </div>
            <input
              type="range"
              className="studio-range"
              min={0}
              max={3}
              step={0.1}
              value={options.messy}
              onChange={(e) => updateOptions({ messy: Number(e.target.value) })}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10, color: 'var(--text-tertiary)' }}>
              <span>{t.inspector.messyTidy}</span>
              <span>{t.inspector.messyNatural}</span>
              <span>{t.inspector.messyHurried}</span>
            </div>

            <div className="toggle-row">
              <span>{t.inspector.splitMessy}</span>
              <button
                type="button"
                role="switch"
                aria-checked={options.useSplitMessy}
                className={`switch ${options.useSplitMessy ? 'on' : ''}`}
                onClick={() => updateOptions({ useSplitMessy: !options.useSplitMessy })}
              >
                <span className="switch-thumb" />
              </button>
            </div>

            {options.useSplitMessy && (
              <div style={{ paddingLeft: 8, borderLeft: '2px solid var(--border-subtle)', marginTop: 6 }}>
                <div className="inspector-label">
                  <span>{t.inspector.messyText}</span>
                  <span className="inspector-value">{options.messyText.toFixed(1)}</span>
                </div>
                <input
                  type="range"
                  className="studio-range"
                  min={0}
                  max={3}
                  step={0.1}
                  value={options.messyText}
                  onChange={(e) => updateOptions({ messyText: Number(e.target.value) })}
                />
                <div className="inspector-label">
                  <span>{t.inspector.messyMath}</span>
                  <span className="inspector-value">{options.messyMath.toFixed(1)}</span>
                </div>
                <input
                  type="range"
                  className="studio-range"
                  min={0}
                  max={3}
                  step={0.1}
                  value={options.messyMath}
                  onChange={(e) => updateOptions({ messyMath: Number(e.target.value) })}
                />
              </div>
            )}

            <div className="inspector-label">
              <span>{t.inspector.strikeouts}</span>
              <span className="inspector-value">{Math.round(options.strikeouts * 100)}%</span>
            </div>
            <input
              type="range"
              className="studio-range"
              min={0}
              max={0.15}
              step={0.01}
              value={options.strikeouts}
              onChange={(e) => updateOptions({ strikeouts: Number(e.target.value) })}
            />

            <div className="inspector-label">
              <span>{t.inspector.figureStyle}</span>
            </div>
            <div className="look-tabs" style={{ width: '100%' }}>
              <button
                type="button"
                className={`look-tab ${options.figureStyle === 'freehand' ? 'active' : ''}`}
                style={{ flex: 1 }}
                onClick={() => updateOptions({ figureStyle: 'freehand' })}
              >
                {t.inspector.figureFreehand}
              </button>
              <button
                type="button"
                className={`look-tab ${options.figureStyle === 'ruler' ? 'active' : ''}`}
                style={{ flex: 1 }}
                onClick={() => updateOptions({ figureStyle: 'ruler' })}
              >
                {t.inspector.figureRuler}
              </button>
            </div>

            <div className="inspector-label">
              <span>{t.inspector.headerLabel}</span>
            </div>
            <input
              type="text"
              className="studio-input"
              value={options.header}
              placeholder={t.inspector.headerPlaceholder}
              onChange={(e) => updateOptions({ header: e.target.value })}
            />

            <div className="inspector-label" style={{ marginTop: 8 }}>
              <span>{t.inspector.headerPositionLabel}</span>
            </div>
            <div className="look-tabs" style={{ width: '100%' }} role="radiogroup" aria-label={t.inspector.headerPositionLabel}>
              {(
                [
                  ['left', t.inspector.headerAlignLeft],
                  ['center', t.inspector.headerAlignCenter],
                  ['right', t.inspector.headerAlignRight],
                  ['custom', t.inspector.headerAlignCustom],
                ] as const
              ).map(([alignKey, label]) => (
                <button
                  key={alignKey}
                  type="button"
                  role="radio"
                  aria-checked={options.headerAlign === alignKey}
                  className={`look-tab ${options.headerAlign === alignKey ? 'active' : ''}`}
                  style={{ flex: 1, padding: '3px 4px', fontSize: 11 }}
                  onClick={() => {
                    if (alignKey === 'custom') {
                      updateOptions({ headerAlign: 'custom' });
                    } else {
                      const nextPatch = {
                        headerAlign: alignKey,
                        headerPos: headerAnchors[alignKey],
                      };
                      updateOptions(nextPatch);
                      if (health?.connection === 'live' && renderMode === 'live' && options.header.trim()) {
                        void triggerRender(nextPatch);
                      }
                    }
                  }}
                >
                  {label}
                </button>
              ))}
            </div>

            {options.header.trim().length > 0 && (
              <div className="header-hint-row">
                <Move size={11} style={{ flexShrink: 0, color: 'var(--accent)' }} />
                <span>{t.inspector.headerDragHint}</span>
              </div>
            )}

            {options.headerAlign === 'custom' && (
              <div className="header-coords-bar">
                <div className="header-coord-pills">
                  <span>X {Math.round(options.headerPos.x * 100)}%</span>
                  <span>·</span>
                  <span>Y {Math.round(options.headerPos.y * 100)}%</span>
                </div>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ height: 22, padding: '0 6px', fontSize: 11 }}
                  onClick={() => {
                    const resetPatch = {
                      headerAlign: 'right' as const,
                      headerPos: headerAnchors.right,
                    };
                    updateOptions(resetPatch);
                    if (health?.connection === 'live' && renderMode === 'live' && options.header.trim()) {
                      void triggerRender(resetPatch);
                    }
                  }}
                >
                  <RotateCcw size={11} />
                  <span>{t.inspector.headerResetDefault}</span>
                </button>
              </div>
            )}

            <div className="toggle-row">
              <span>{t.inspector.pageNumbers}</span>
              <button
                type="button"
                role="switch"
                aria-checked={options.pageNumbers}
                className={`switch ${options.pageNumbers ? 'on' : ''}`}
                onClick={() => updateOptions({ pageNumbers: !options.pageNumbers })}
              >
                <span className="switch-thumb" />
              </button>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginTop: 8 }}>
              <div>
                <div className="inspector-label" style={{ marginTop: 0 }}>
                  <span>{t.inspector.seedLabel}</span>
                </div>
                <div style={{ display: 'flex', gap: 4 }}>
                  <input
                    type="number"
                    className="studio-input"
                    value={options.seed}
                    onChange={(e) => updateOptions({ seed: Number(e.target.value) || 0 })}
                  />
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ width: 32, padding: 0, flexShrink: 0 }}
                    title={t.inspector.randomizeSeed}
                    onClick={randomizeSeed}
                  >
                    <Dices size={14} />
                  </button>
                </div>
              </div>
              <div>
                <div className="inspector-label" style={{ marginTop: 0 }}>
                  <span>{t.inspector.maxPages}</span>
                </div>
                <input
                  type="number"
                  min={1}
                  max={50}
                  className="studio-input"
                  value={options.maxPages ?? ''}
                  placeholder={t.inspector.maxPagesUnlimited}
                  onChange={(e) =>
                    updateOptions({ maxPages: e.target.value ? Math.max(1, Number(e.target.value)) : null })
                  }
                />
              </div>
            </div>
          </>
        )}
      </div>

      {/* 5. Photo & Scan Studio Section */}
      <div className="inspector-section">
        <button
          type="button"
          className="inspector-section-header"
          onClick={() => toggleSection('photo')}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <Camera size={14} style={{ color: 'var(--accent)' }} />
            <span>{t.inspector.photoSection}</span>
          </span>
          {openSections.photo ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>

        {openSections.photo && (
          <>
            <div style={{ fontSize: 11, color: 'var(--text-tertiary)', marginBottom: 6 }}>
              {t.inspector.photoHint}
            </div>

            <div className="inspector-label">
              <span>{t.inspector.deskLabel}</span>
            </div>
            <div className="desk-grid">
              {DESK_OPTIONS.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  className={`desk-swatch-btn ${options.desk === d.id ? 'active' : ''}`}
                  onClick={() => updateOptions({ desk: d.id })}
                >
                  <span className="desk-swatch-circle" style={{ background: d.swatch }} />
                  <span>{isZh ? d.zh.slice(0, 2) : d.en.split(' ')[0]}</span>
                </button>
              ))}
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginTop: 8 }}>
              <div>
                <div className="inspector-label" style={{ marginTop: 0 }}>
                  <span>{t.inspector.stockLabel}</span>
                </div>
                <select
                  className="studio-select"
                  value={options.stock}
                  onChange={(e) => updateOptions({ stock: e.target.value as typeof options.stock })}
                >
                  {STOCK_OPTIONS.map((st) => (
                    <option key={st.id} value={st.id}>
                      {isZh ? st.zh : st.en}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <div className="inspector-label" style={{ marginTop: 0 }}>
                  <span>{t.inspector.deformLabel}</span>
                </div>
                <select
                  className="studio-select"
                  value={options.deform}
                  onChange={(e) => updateOptions({ deform: e.target.value as typeof options.deform })}
                >
                  {DEFORM_OPTIONS.map((df) => (
                    <option key={df.id} value={df.id}>
                      {isZh ? df.zh : df.en}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginTop: 8 }}>
              <div>
                <div className="inspector-label" style={{ marginTop: 0 }}>
                  <span>{t.inspector.lightLabel}</span>
                </div>
                <select
                  className="studio-select"
                  value={options.light}
                  onChange={(e) => updateOptions({ light: e.target.value as typeof options.light })}
                >
                  {LIGHT_OPTIONS.map((lt) => (
                    <option key={lt.id} value={lt.id}>
                      {isZh ? lt.zh : lt.en}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <div className="inspector-label" style={{ marginTop: 0 }}>
                  <span>{t.inspector.scanFilterLabel}</span>
                </div>
                <select
                  className="studio-select"
                  value={options.scanMode}
                  onChange={(e) => updateOptions({ scanMode: e.target.value as typeof options.scanMode })}
                >
                  <option value="color">{t.inspector.scanColor}</option>
                  <option value="gray">{t.inspector.scanGray}</option>
                  <option value="bw">{t.inspector.scanBw}</option>
                </select>
              </div>
            </div>
          </>
        )}
      </div>
    </aside>
  );
};
