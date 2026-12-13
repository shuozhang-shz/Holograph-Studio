export type AppView = 'studio' | 'handwriting' | 'settings';
export type ThemePreference = 'light' | 'dark' | 'system';
export type ResolvedTheme = 'light' | 'dark';
export type Language = 'zh-CN' | 'en-US';

export type PresetHandId =
  | 'neatest'
  | 'neat'
  | 'neat_slim'
  | 'neat_round'
  | 'neat_slant'
  | 'neat_square'
  | 'round'
  | 'tall'
  | 'wide'
  | 'upright'
  | 'slanted'
  | 'cursive'
  | 'hurried'
  | 'big'
  | 'small';

export type LookMode = 'pdf' | 'ipad' | 'photo' | 'scan' | 'scanapp';
export type PenType = 'gel' | 'ballpoint' | 'fountain' | 'pencil';
export type InkPreset = 'black' | 'gel' | 'blue' | 'darkblue' | 'red' | 'green' | 'graphite';
export type DeskType = 'wood' | 'white_desk' | 'cloth' | 'book' | 'stack';
export type StockType = 'print' | 'spiral' | 'exercise' | 'notebook' | 'scratch' | 'legal';
export type DeformType = 'flat' | 'curl' | 'crease' | 'wrinkle' | 'corner';
export type LightType = 'daylight' | 'lamp' | 'shadow' | 'flash';
export type ScanFilterMode = 'color' | 'gray' | 'bw';
export type FigureStyle = 'freehand' | 'ruler';
export type HeaderAlign = 'left' | 'center' | 'right' | 'custom';
export type ExportFormat = 'pdf' | 'png' | 'jpg' | 'all';
export type SheetKind = 'short_zh' | 'long_zh' | 'short_en' | 'long_en' | 'supp_zh' | 'supp_en';
export type ProfileBuildMode = 'fast' | 'quality';

export interface HeaderPosition {
  x: number; // normalized [0.0, 1.0]
  y: number; // normalized [0.0, 1.0]
}

export interface HeaderBox {
  x: number; // normalized [0.0, 1.0] left
  y: number; // normalized [0.0, 1.0] top
  w: number; // normalized [0.0, 1.0] width
  h: number; // normalized [0.0, 1.0] height
  cx?: number; // normalized [0.0, 1.0] center X
  cy?: number; // normalized [0.0, 1.0] center Y
}

export interface HeaderAnchors {
  left: HeaderPosition;
  center: HeaderPosition;
  right: HeaderPosition;
}

export interface ToastAction {
  label: string;
  onClick: () => void;
}

export interface ToastNotification {
  message: string;
  action?: ToastAction;
}

export type PaperCategory = 'ruled' | 'grid' | 'school' | 'blank_dark';

export interface PaperTemplate {
  id: string;
  zh: string;
  en: string;
  category: PaperCategory;
  bgHex: string;
  ruleHex: string;
  marginHex?: string;
  pattern: 'ruled' | 'grid' | 'dots' | 'graph' | 'blank' | 'cornell' | 'two_column' | 'answer_sheet' | 'lab_report' | 'engineering';
  screenOnly?: boolean;
  defaultInkHex?: string;
}

export interface PresetHandInfo {
  id: PresetHandId;
  handKey: string; // e.g. "preset:neat"
  zh: string;
  en: string;
  tagZh: string;
  tagEn: string;
  slantDeg: number;
  weight: number;
  letterSpacing: number;
  installed: boolean;
}

export interface PersonalHandProfile {
  name: string;
  handKey: string; // e.g. "alice"
  source: 'pdf' | 'sheet_paper' | 'sheet_digital' | 'imported';
  calibrated: boolean;
  mode: ProfileBuildMode;
  glyphCount: number;
  sizeMb: number;
  createdAt: string;
  sampleChars: string;
}

export interface RenderOptions {
  hand: string; // "preset:neat" or personal profile name
  paper: string; // paper template id
  look: LookMode;
  exportLooks: LookMode[];
  pen: PenType;
  ink: string; // InkPreset or "#rrggbb"
  penWidth: number; // 0.5 - 2.0
  messy: number; // 0.0 - 3.0
  useSplitMessy: boolean;
  messyText: number;
  messyMath: number;
  strikeouts: number; // 0.0 - 0.15
  figureStyle: FigureStyle;
  header: string;
  headerAlign: HeaderAlign;
  headerPos: HeaderPosition;
  pageNumbers: boolean;
  maxPages: number | null;
  seed: number;
  desk: DeskType;
  stock: StockType;
  deform: DeformType;
  light: LightType;
  scanMode: ScanFilterMode;
}

export interface StudioDocument {
  id: string;
  title: string;
  format: 'md' | 'tex' | 'txt';
  content: string;
  updatedAt: string;
  saved: boolean;
  sourcePath?: string;
}

export interface EditorDiagnostic {
  id: string;
  severity: 'error' | 'warning' | 'info';
  line: number;
  column?: number;
  message: string;
  hint?: string;
}

export interface RenderedPage {
  pageNumber: number;
  look: LookMode;
  url?: string; // Live sidecar image/pdf URL
  mimeType?: string;
  widthPx?: number;
  heightPx?: number;
}

export interface RenderHistoryItem {
  id: string;
  docTitle: string;
  hand: string;
  paper: string;
  look: LookMode;
  pages: number;
  durationSec: number;
  timestamp: string;
  mode: 'live' | 'simulation';
  outputFiles: string[];
}

export interface RuntimeComponentStatus {
  installed: boolean;
  healthy: boolean;
  version: string;
  path: string;
  sizeMb?: number;
  detailZh: string;
  detailEn: string;
}

export type SidecarLifecycleState = 'starting' | 'running' | 'stopped' | 'error' | 'offline_browser';

export interface SidecarDiagnostics {
  status: string;
  port?: number | null;
  error?: string | null;
  lastStderr: string[];
  pythonPath?: string | null;
  texBin?: string | null;
  resourceDir?: string | null;
  dataRoot?: string | null;
  pythonPresent: boolean;
  tinytexPresent: boolean;
}

export interface RuntimeInstallProgressEvent {
  component: 'python' | 'tinytex';
  stage: string;
  percent: number;
  message: string;
  done: boolean;
  error?: string | null;
}

export type MirrorPreset = 'cn' | 'official' | 'custom';

export interface RuntimeHealth {
  connection: 'live' | 'starting' | 'offline';
  endpoint: string;
  platform: 'windows' | 'macos' | 'linux';
  gpu: {
    available: boolean;
    name: string;
    vramGb: number;
    cudaVersion?: string;
  };
  sidecar: RuntimeComponentStatus;
  xelatex: RuntimeComponentStatus & {
    pandocVersion: string;
    packagesVerified: string[];
  };
  presetPack: RuntimeComponentStatus & {
    presetsInstalled: number;
    presetsTotal: number;
    sha256Verified: boolean;
  };
  mlPack: RuntimeComponentStatus & {
    torchInstalled: boolean;
    torchVersion?: string;
    torchCudaReady: boolean;
    sdtCodeReady?: boolean;
    sdtWeightsReady: boolean;
    sdtContentReady?: boolean;
    recognisersReady: boolean;
    modelsInstalled: boolean;
    ready: boolean;
    missingPackages: string[];
    missingCheckpoints: string[];
    reason?: string;
  };
}

export interface StorageDirectories {
  dataRoot: string;
  modelsDir: string;
  cacheDir: string;
  outputDir: string;
  freeSpaceGb: number;
  usedByAppGb: number;
}

export interface AppSettings {
  theme: ThemePreference;
  language: Language;
  editorFontSize: number;
  editorWordWrap: boolean;
  autoRenderPreview: boolean;
  lastExportDir?: string;
  directories: StorageDirectories;
}

export interface ProfileBuildJob {
  id: string;
  profileName: string;
  sourceType: 'pdfs' | 'sheet_paper' | 'sheet_digital';
  mode: ProfileBuildMode;
  status: 'idle' | 'running' | 'completed' | 'failed';
  stageIndex: number;
  progress: number; // 0-100
  logs: string[];
  error?: string;
}
