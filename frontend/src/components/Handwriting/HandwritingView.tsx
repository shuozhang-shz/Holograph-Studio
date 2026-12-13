import React, { useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Cpu,
  Download,
  Edit3,
  Feather,
  FileText,
  FileUp,
  Globe,
  HardDriveUpload,
  Languages,
  Loader2,
  Play,
  Printer,
  ShieldCheck,
  Sparkles,
  Square,
  Tablet,
  Trash2,
  Upload,
} from 'lucide-react';
import { SHEET_OPTIONS } from '../../data/catalog';
import { holographApi, SidecarApiError } from '../../services/holographApi';
import { isTauriRuntime, tauriBridge } from '../../services/tauriBridge';
import { useStudio } from '../../state/StudioContext';
import type { ProfileBuildJob, ProfileBuildMode, SheetKind } from '../../types/holograph';

type CaptureFlow = 'pdfs' | 'sheet_paper' | 'sheet_digital';

export const HandwritingView: React.FC = () => {
  const {
    t,
    settings,
    health,
    personalProfiles,
    addPersonalProfile,
    renamePersonalProfile,
    deletePersonalProfile,
    updateOptions,
    setView,
    openSettingsFocus,
    triggerRender,
    refreshHealth,
    showToast,
  } = useStudio();

  const isZh = settings.language === 'zh-CN';
  const gpuReady = Boolean(health?.gpu.available);
  const torchCudaReady = Boolean(health?.mlPack.torchCudaReady);
  const modelsReady = Boolean(health?.mlPack.sdtWeightsReady && health?.mlPack.recognisersReady);
  const allPrereqsReady = gpuReady && torchCudaReady && modelsReady;

  const [flow, setFlow] = useState<CaptureFlow>('pdfs');
  const [sheetKind, setSheetKind] = useState<SheetKind>('short_zh');
  const [profileName, setProfileName] = useState('');
  const [buildMode, setBuildMode] = useState<ProfileBuildMode>('fast');
  const [selectedFiles, setSelectedFiles] = useState<string[]>([]);
  const [selectedPaths, setSelectedPaths] = useState<string[]>([]);
  const [rawFiles, setRawFiles] = useState<File[]>([]);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState('');
  const [pregenTarget, setPregenTarget] = useState<string | null>(null);
  const [pregenPct, setPregenPct] = useState(0);
  const [lastBuiltProfileKey, setLastBuiltProfileKey] = useState<string | null>(null);

  const buildAbortRef = useRef<AbortController | null>(null);
  const activeBuildJobIdRef = useRef<string | null>(null);

  const [job, setJob] = useState<ProfileBuildJob>({
    id: '',
    profileName: '',
    sourceType: 'pdfs',
    mode: 'fast',
    status: 'idle',
    stageIndex: 0,
    progress: 0,
    logs: [],
  });

  const bundleInputRef = useRef<HTMLInputElement>(null);
  const captureInputRef = useRef<HTMLInputElement>(null);

  const handleImportBundleClick = async () => {
    if (isTauriRuntime()) {
      const picked = await tauriBridge.pickFiles({
        title: isZh ? '选择 .holograph-hand 字迹档案包' : 'Select .holograph-hand Profile Bundle',
        multiple: false,
        filters: [{ name: 'Holograph Hand Bundle', extensions: ['holograph-hand', 'zip'] }],
      });
      const bundlePath = picked?.[0];
      if (!bundlePath) return;
      try {
        const res = await holographApi.importProfileBundle({ bundlePath, overwrite: true });
        addPersonalProfile(res.profile);
        showToast(isZh ? `已导入字迹档案：${res.profile.name}` : `Imported profile: ${res.profile.name}`);
        await refreshHealth();
      } catch (err) {
        showToast(err instanceof Error ? err.message : String(err));
      }
      return;
    }
    bundleInputRef.current?.click();
  };

  const handleImportBundleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await holographApi.importProfileBundle({ file, overwrite: true });
      addPersonalProfile(res.profile);
      showToast(isZh ? `已导入字迹档案：${res.profile.name}` : `Imported profile: ${res.profile.name}`);
    } catch (err) {
      showToast(err instanceof Error ? err.message : String(err));
    } finally {
      e.target.value = '';
    }
  };

  const handleExportBundle = async (name: string) => {
    let targetPath: string | undefined;
    if (isTauriRuntime()) {
      const picked = await tauriBridge.saveFileDialog({
        title: isZh ? '导出个人字迹迁移包' : 'Export Personal Hand Bundle',
        defaultName: `${name}.holograph-hand`,
        filters: [{ name: 'Holograph Hand Bundle', extensions: ['holograph-hand'] }],
      });
      if (!picked) return;
      targetPath = picked;
    }
    try {
      const res = await holographApi.exportProfileBundle(name, targetPath, false);
      showToast(isZh ? `已导出迁移包：${res.bundlePath}` : `Exported bundle: ${res.bundlePath}`);
    } catch (err) {
      showToast(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePregen = async (name: string) => {
    setPregenTarget(name);
    setPregenPct(5);
    try {
      const res = await holographApi.pregenProfile(name, 3500, {
        onProgress: (pct) => setPregenPct(pct),
      });
      showToast(
        isZh
          ? `已为「${name}」预生成 ${res.generatedCount} 个常用汉字，可直接导出到 Mac 离线渲染`
          : `Pre-generated ${res.generatedCount} common CJK chars for "${name}" (Mac-ready)`,
      );
      await refreshHealth();
    } catch (err) {
      showToast(err instanceof Error ? err.message : String(err));
    } finally {
      setPregenTarget(null);
      setPregenPct(0);
    }
  };

  const handleGenerateSheet = async (format: 'pdf' | 'html') => {
    try {
      const res = await holographApi.generateSheet([sheetKind], format);
      const firstPath = res.files[0]?.path ?? res.outDir;
      showToast(isZh ? `收集单已生成：${firstPath}` : `Sheet generated: ${firstPath}`);
      if (format === 'html') {
        const blobUrl = await holographApi.fetchWebSheetBlobUrl();
        if (blobUrl) {
          window.open(blobUrl, '_blank', 'noopener');
        }
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePickCaptureInputs = async () => {
    if (isTauriRuntime()) {
      const filters =
        flow === 'pdfs'
          ? [{ name: 'Homework PDFs', extensions: ['pdf'] }]
          : flow === 'sheet_paper'
            ? [{ name: 'Sheet Photos/Scans', extensions: ['jpg', 'jpeg', 'png', 'heic', 'tif', 'tiff', 'webp'] }]
            : [{ name: 'Filled PDF or JSON', extensions: ['pdf', 'json'] }];
      const picked = await tauriBridge.pickFiles({
        title: isZh ? '选择手写样本文件' : 'Select Handwriting Input Files',
        multiple: flow !== 'sheet_digital',
        filters,
      });
      if (picked && picked.length > 0) {
        setSelectedPaths(picked);
        setSelectedFiles(picked.map((p) => p.split(/[\\/]/).pop() || p));
        setRawFiles([]);
      }
      return;
    }
    captureInputRef.current?.click();
  };

  const handleSelectCaptureFiles = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || e.target.files.length === 0) return;
    const files = Array.from(e.target.files);
    setRawFiles(files);
    setSelectedFiles(files.map((f) => f.name));
    setSelectedPaths([]);
    e.target.value = '';
  };

  const handleCancelBuild = async () => {
    const jid = activeBuildJobIdRef.current;
    buildAbortRef.current?.abort();
    if (jid) {
      await holographApi.cancelJob(jid);
    }
    setJob((prev) => ({
      ...prev,
      status: 'failed',
      error: isZh ? '已手动取消训练任务' : 'Training job cancelled by user',
      logs: [...prev.logs, '[cancelled] Training cancelled by user.'],
    }));
  };

  const handleStartBuild = async () => {
    const cleanName = profileName.trim();
    if (!cleanName || cleanName.includes('/') || cleanName.includes('\\') || cleanName.startsWith('preset_')) {
      showToast(
        isZh
          ? '请输入有效的档案名（不要包含 / \\ 或以 preset_ 开头）'
          : 'Enter a valid profile name (no / \\ or preset_ prefix)',
      );
      return;
    }

    const controller = new AbortController();
    buildAbortRef.current = controller;
    activeBuildJobIdRef.current = null;
    setLastBuiltProfileKey(null);

    setJob({
      id: `build-${Date.now()}`,
      profileName: cleanName,
      sourceType: flow,
      mode: buildMode,
      status: 'running',
      stageIndex: 0,
      progress: 6,
      logs: [`[init] Preparing workspace for "${cleanName}" (${buildMode} mode)…`],
    });

    try {
      let inputPaths = selectedPaths;
      if (inputPaths.length === 0 && rawFiles.length > 0 && health?.connection === 'live') {
        setJob((prev) => ({ ...prev, logs: [...prev.logs, '[upload] Staging input files to sidecar…'] }));
        inputPaths = await holographApi.uploadFiles(rawFiles);
      }

      const built = await holographApi.startProfileBuild(
        {
          name: cleanName,
          sourceType: flow,
          mode: buildMode,
          sheetKind: flow === 'pdfs' ? undefined : sheetKind,
          inputPaths,
          fileNames: selectedFiles.length > 0 ? selectedFiles : ['sample_input.pdf'],
          force: true,
        },
        {
          signal: controller.signal,
          onJobStart: (jid) => {
            activeBuildJobIdRef.current = jid;
            setJob((prev) => ({ ...prev, id: jid }));
          },
          onProgress: (stageIndex, progress, logLine) => {
            setJob((prev) => ({
              ...prev,
              stageIndex: progress >= 0 ? stageIndex : prev.stageIndex,
              progress: progress >= 0 ? progress : prev.progress,
              logs: [...prev.logs.slice(-180), logLine],
            }));
          },
        },
      );
      addPersonalProfile(built);
      setLastBuiltProfileKey(built.handKey);
      setJob((prev) => ({
        ...prev,
        status: 'completed',
        progress: 100,
        logs: [...prev.logs, `[done] Profile "${built.name}" ready (${built.glyphCount} glyphs).`],
      }));
      showToast(isZh ? `个人字迹 “${built.name}” 构建完成` : `Profile "${built.name}" built`);
      await refreshHealth();
    } catch (err) {
      if (err instanceof SidecarApiError && err.code === 'JOB_CANCELLED') {
        return;
      }
      const msg = err instanceof SidecarApiError && err.hint ? `${err.message} (${err.hint})` : err instanceof Error ? err.message : String(err);
      setJob((prev) => ({
        ...prev,
        status: 'failed',
        error: msg,
        logs: [...prev.logs, `[error] ${msg}`],
      }));
      showToast(msg);
    } finally {
      buildAbortRef.current = null;
      activeBuildJobIdRef.current = null;
    }
  };

  const handleTestBuiltInStudio = (handKey: string) => {
    updateOptions({ hand: handKey });
    setView('studio');
    void triggerRender({ hand: handKey });
  };

  const acceptForFlow =
    flow === 'pdfs'
      ? '.pdf'
      : flow === 'sheet_paper'
        ? '.jpg,.jpeg,.png,.heic,.tif,.tiff,.webp'
        : '.pdf,.json';

  return (
    <main className="page-view">
      <div className="page-container">
        <div className="page-header">
          <div>
            <h1 className="page-title">{t.handwriting.title}</h1>
            <p className="page-subtitle">{t.handwriting.subtitle}</p>
          </div>
          <div>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void handleImportBundleClick()}
            >
              <HardDriveUpload size={14} />
              <span>{t.handwriting.importBundle}</span>
            </button>
            <input
              ref={bundleInputRef}
              type="file"
              accept=".holograph-hand,.zip,.tar.gz"
              hidden
              onChange={(e) => void handleImportBundleFile(e)}
            />
          </div>
        </div>

        {/* GPU / Cross-platform Capability Banner */}
        <div className={`capability-banner ${gpuReady ? 'cuda' : 'cpu'}`}>
          <div style={{ marginTop: 2 }}>
            {gpuReady ? (
              <Sparkles size={20} style={{ color: 'var(--gpu)' }} />
            ) : (
              <Cpu size={20} style={{ color: 'var(--warning)' }} />
            )}
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <strong style={{ fontSize: 13.5 }}>
                {gpuReady ? t.handwriting.gpuReadyTitle : t.handwriting.gpuUnavailableTitle}
              </strong>
              <span className={`badge ${gpuReady ? 'badge-gpu' : 'badge-warning'}`}>
                {gpuReady
                  ? `${health?.gpu.name ?? 'NVIDIA CUDA'} · ${health?.gpu.vramGb ?? 8} GB`
                  : 'CPU / Apple Silicon Render-Only'}
              </span>
            </div>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--text-secondary)' }}>
              {gpuReady ? t.handwriting.gpuReadyDesc : t.handwriting.gpuUnavailableDesc}
            </p>
          </div>
        </div>

        {/* Training Prerequisite Readiness Checklist */}
        <div className="prereq-bar">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)' }}>
              {t.handwriting.prereqTitle}
            </div>
            <div className="prereq-items">
              <span className="prereq-chip">
                {gpuReady ? (
                  <CheckCircle2 size={13} style={{ color: 'var(--success)' }} />
                ) : (
                  <AlertCircle size={13} style={{ color: 'var(--warning)' }} />
                )}
                <span>{t.handwriting.prereqGpu}</span>
                <strong style={{ color: gpuReady ? 'var(--success)' : 'var(--warning)' }}>
                  {gpuReady ? t.handwriting.prereqReady : t.handwriting.prereqMissing}
                </strong>
              </span>
              <span className="prereq-chip">
                {torchCudaReady ? (
                  <CheckCircle2 size={13} style={{ color: 'var(--success)' }} />
                ) : (
                  <AlertCircle size={13} style={{ color: 'var(--warning)' }} />
                )}
                <span>{t.handwriting.prereqTorch}</span>
                <strong style={{ color: torchCudaReady ? 'var(--success)' : 'var(--warning)' }}>
                  {torchCudaReady ? t.handwriting.prereqReady : t.handwriting.prereqMissing}
                </strong>
              </span>
              <span className="prereq-chip">
                {modelsReady ? (
                  <CheckCircle2 size={13} style={{ color: 'var(--success)' }} />
                ) : (
                  <AlertCircle size={13} style={{ color: 'var(--warning)' }} />
                )}
                <span>{t.handwriting.prereqModels}</span>
                <strong style={{ color: modelsReady ? 'var(--success)' : 'var(--warning)' }}>
                  {modelsReady ? t.handwriting.prereqReady : t.handwriting.prereqMissing}
                </strong>
              </span>
            </div>
          </div>

          {!allPrereqsReady && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => openSettingsFocus('ml-pack')}
            >
              <Download size={13} />
              <span>{t.handwriting.goInstallMlPack}</span>
            </button>
          )}
        </div>

        <div className="handwriting-grid">
          {/* Left Column: Saved Personal Profiles */}
          <section className="card">
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
              <h2 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>
                {t.handwriting.profilesHeading} ({personalProfiles.length})
              </h2>
              <Feather size={15} style={{ color: 'var(--accent)' }} />
            </div>

            {personalProfiles.length === 0 ? (
              <div
                style={{
                  padding: '24px 16px',
                  textAlign: 'center',
                  borderRadius: 'var(--radius-md)',
                  border: '1px dashed var(--border-medium)',
                  color: 'var(--text-secondary)',
                  fontSize: 12.5,
                }}
              >
                {t.handwriting.noProfiles}
              </div>
            ) : (
              personalProfiles.map((prof) => {
                const isPregen = pregenTarget === prof.name;
                return (
                  <div key={prof.name} className="profile-card">
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                      {renaming === prof.name ? (
                        <form
                          style={{ display: 'flex', gap: 6, flex: 1 }}
                          onSubmit={(e) => {
                            e.preventDefault();
                            void renamePersonalProfile(prof.name, renameDraft);
                            setRenaming(null);
                          }}
                        >
                          <input
                            type="text"
                            className="studio-input"
                            style={{ height: 26 }}
                            value={renameDraft}
                            onChange={(e) => setRenameDraft(e.target.value)}
                            autoFocus
                          />
                          <button type="submit" className="btn btn-primary btn-sm">
                            OK
                          </button>
                        </form>
                      ) : (
                        <div style={{ fontWeight: 600, fontSize: 13.5 }}>{prof.name}</div>
                      )}
                      <span className={`badge ${prof.calibrated ? 'badge-success' : 'badge-warning'}`}>
                        {prof.calibrated ? t.handwriting.calibrated : t.handwriting.uncalibrated}
                      </span>
                    </div>

                    <div className="profile-sample-strip">{prof.sampleChars}</div>

                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        fontSize: 11.5,
                        color: 'var(--text-tertiary)',
                        marginBottom: 10,
                      }}
                    >
                      <span>
                        {prof.mode.toUpperCase()} · {prof.glyphCount} glyphs
                      </span>
                      <span>{prof.sizeMb.toFixed(1)} MB</span>
                    </div>

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() => handleTestBuiltInStudio(prof.handKey)}
                      >
                        {t.handwriting.useInStudio}
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={pregenTarget !== null}
                        onClick={() => void handlePregen(prof.name)}
                        title={t.handwriting.pregenCjk}
                      >
                        {isPregen ? <Loader2 size={12} className="spin-icon" /> : <Languages size={12} />}
                        <span>{isPregen ? `${t.handwriting.pregenBusy} ${pregenPct}%` : t.handwriting.pregenCjk}</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => void handleExportBundle(prof.name)}
                      >
                        <Download size={12} />
                        <span>{t.handwriting.exportBundle}</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => {
                          setRenaming(prof.name);
                          setRenameDraft(prof.name);
                        }}
                        title={t.handwriting.rename}
                      >
                        <Edit3 size={12} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger-ghost btn-sm"
                        onClick={() => void deletePersonalProfile(prof.name)}
                        title={t.handwriting.deleteProfile}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                );
              })
            )}

            <div
              style={{
                marginTop: 14,
                padding: '10px 12px',
                borderRadius: 'var(--radius-md)',
                background: 'var(--bg-app)',
                fontSize: 11.5,
                color: 'var(--text-secondary)',
                display: 'flex',
                gap: 8,
                alignItems: 'flex-start',
              }}
            >
              <ShieldCheck size={15} style={{ color: 'var(--success)', flexShrink: 0, marginTop: 1 }} />
              <span>{t.handwriting.privacyNote}</span>
            </div>
          </section>

          {/* Right Column: 3-Flow Capture & Profile Builder */}
          <section className="card">
            <h2 style={{ margin: '0 0 12px', fontSize: 15, fontWeight: 600 }}>
              {t.handwriting.createHeading}
            </h2>

            {/* 3 Capture Flow Tabs */}
            <div className="flow-tabs">
              <button
                type="button"
                className={`flow-tab-card ${flow === 'pdfs' ? 'active' : ''}`}
                onClick={() => {
                  setFlow('pdfs');
                  setSelectedFiles([]);
                  setSelectedPaths([]);
                  setRawFiles([]);
                }}
              >
                <FileText size={16} style={{ color: 'var(--accent)', marginBottom: 6 }} />
                <div style={{ fontWeight: 600, fontSize: 12.5 }}>{t.handwriting.flowPdfTitle}</div>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 4 }}>
                  {t.handwriting.flowPdfDesc}
                </div>
              </button>

              <button
                type="button"
                className={`flow-tab-card ${flow === 'sheet_paper' ? 'active' : ''}`}
                onClick={() => {
                  setFlow('sheet_paper');
                  setSelectedFiles([]);
                  setSelectedPaths([]);
                  setRawFiles([]);
                }}
              >
                <Printer size={16} style={{ color: 'var(--accent)', marginBottom: 6 }} />
                <div style={{ fontWeight: 600, fontSize: 12.5 }}>{t.handwriting.flowPaperTitle}</div>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 4 }}>
                  {t.handwriting.flowPaperDesc}
                </div>
              </button>

              <button
                type="button"
                className={`flow-tab-card ${flow === 'sheet_digital' ? 'active' : ''}`}
                onClick={() => {
                  setFlow('sheet_digital');
                  setSelectedFiles([]);
                  setSelectedPaths([]);
                  setRawFiles([]);
                }}
              >
                <Tablet size={16} style={{ color: 'var(--accent)', marginBottom: 6 }} />
                <div style={{ fontWeight: 600, fontSize: 12.5 }}>{t.handwriting.flowDigitalTitle}</div>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 4 }}>
                  {t.handwriting.flowDigitalDesc}
                </div>
              </button>
            </div>

            {/* All 6 Sheet Selector (Flows 2 & 3) */}
            {flow !== 'pdfs' && (
              <div
                style={{
                  padding: 14,
                  borderRadius: 'var(--radius-md)',
                  background: 'var(--bg-app)',
                  border: '1px solid var(--border-subtle)',
                  marginBottom: 14,
                }}
              >
                <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>
                  {t.handwriting.sheetSelectLabel} ({SHEET_OPTIONS.length})
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 10 }}>
                  {SHEET_OPTIONS.map((sh) => (
                    <button
                      key={sh.id}
                      type="button"
                      className={`mode-card ${sheetKind === sh.id ? 'active' : ''}`}
                      style={{ background: 'var(--bg-surface)', padding: 10 }}
                      onClick={() => setSheetKind(sh.id)}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <strong style={{ fontSize: 12.5 }}>{isZh ? sh.zh : sh.en}</strong>
                        <span className="badge badge-neutral">~{sh.mins} min</span>
                      </div>
                      <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 3 }}>
                        {isZh ? sh.detailZh : sh.detailEn}
                      </div>
                    </button>
                  ))}
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => void handleGenerateSheet('pdf')}
                  >
                    <Download size={13} />
                    <span>{t.handwriting.exportSheetPdf}</span>
                  </button>
                  {flow === 'sheet_digital' && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => void handleGenerateSheet('html')}
                    >
                      <Globe size={13} />
                      <span>{t.handwriting.exportSheetWeb}</span>
                    </button>
                  )}
                </div>
              </div>
            )}

            {/* File Upload Zone */}
            <div
              className="upload-zone"
              role="button"
              tabIndex={0}
              onClick={() => void handlePickCaptureInputs()}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') void handlePickCaptureInputs();
              }}
            >
              <Upload size={20} style={{ color: 'var(--accent)', marginBottom: 6 }} />
              <div style={{ fontSize: 12.5, fontWeight: 500 }}>
                {flow === 'pdfs'
                  ? t.handwriting.uploadPdfHint
                  : flow === 'sheet_paper'
                    ? t.handwriting.uploadPhotoHint
                    : t.handwriting.uploadDigitalHint}
              </div>
              {selectedFiles.length > 0 && (
                <div style={{ marginTop: 8, fontSize: 11.5, color: 'var(--accent)' }}>
                  <FileUp size={12} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                  {t.handwriting.selectedFiles}: {selectedFiles.join(', ')}
                </div>
              )}
              <input
                ref={captureInputRef}
                type="file"
                accept={acceptForFlow}
                multiple={flow !== 'sheet_digital'}
                hidden
                onChange={handleSelectCaptureFiles}
              />
            </div>

            {/* Name & Build Mode */}
            <div style={{ marginTop: 14 }}>
              <div className="inspector-label" style={{ marginTop: 0 }}>
                <span>{t.handwriting.profileNameLabel}</span>
              </div>
              <input
                type="text"
                className="studio-input"
                value={profileName}
                placeholder={t.handwriting.profileNamePlaceholder}
                onChange={(e) => setProfileName(e.target.value)}
              />
            </div>

            <div style={{ marginTop: 12 }}>
              <div className="inspector-label" style={{ marginTop: 0 }}>
                <span>{t.handwriting.buildModeLabel}</span>
              </div>
              <div className="mode-cards">
                <button
                  type="button"
                  className={`mode-card ${buildMode === 'fast' ? 'active' : ''}`}
                  onClick={() => setBuildMode('fast')}
                >
                  <div style={{ fontWeight: 600, fontSize: 12.5 }}>{t.handwriting.modeFastTitle}</div>
                  <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 3 }}>
                    {t.handwriting.modeFastDesc}
                  </div>
                </button>
                <button
                  type="button"
                  className={`mode-card ${buildMode === 'quality' ? 'active' : ''}`}
                  onClick={() => setBuildMode('quality')}
                >
                  <div style={{ fontWeight: 600, fontSize: 12.5 }}>{t.handwriting.modeQualityTitle}</div>
                  <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 3 }}>
                    {t.handwriting.modeQualityDesc}
                  </div>
                </button>
              </div>
            </div>

            <div style={{ marginTop: 16, display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-primary"
                disabled={job.status === 'running'}
                onClick={() => void handleStartBuild()}
              >
                {job.status === 'running' ? (
                  <Loader2 size={14} className="spin-icon" />
                ) : (
                  <Play size={13} fill="currentColor" />
                )}
                <span>{job.status === 'running' ? t.handwriting.building : t.handwriting.startBuild}</span>
              </button>

              {job.status === 'running' && (
                <button
                  type="button"
                  className="btn btn-danger-ghost btn-sm"
                  onClick={() => void handleCancelBuild()}
                >
                  <Square size={11} fill="currentColor" />
                  <span>{t.handwriting.cancelBuild}</span>
                </button>
              )}

              {job.status === 'completed' && lastBuiltProfileKey && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => handleTestBuiltInStudio(lastBuiltProfileKey)}
                >
                  <Sparkles size={13} style={{ color: 'var(--accent)' }} />
                  <span>{t.handwriting.testInStudioCta}</span>
                </button>
              )}
            </div>

            {job.error && (
              <div className="error-callout">
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <AlertCircle size={14} />
                  <span>{job.error}</span>
                </div>
              </div>
            )}

            {job.logs.length > 0 && (
              <div style={{ marginTop: 16 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 6 }}>
                  <strong>{t.handwriting.progressHeading}</strong>
                  <span style={{ fontVariantNumeric: 'tabular-nums' }}>{job.progress}%</span>
                </div>
                <div className="render-progress-track" style={{ width: '100%', height: 6 }}>
                  <div className="render-progress-bar" style={{ width: `${job.progress}%` }} />
                </div>
                <div className="log-console" style={{ maxHeight: 180 }}>
                  {job.logs.map((ln, idx) => (
                    <div key={idx}>{ln}</div>
                  ))}
                </div>
              </div>
            )}
          </section>
        </div>
      </div>
    </main>
  );
};
