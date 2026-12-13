# Holograph Studio — Frontend Design & Architecture Specification

**Owner:** `ui-architect`  
**Scope:** `e:\Holograph\frontend\`  
**Target Platforms:** Windows 10/11 (x64) & macOS (Apple Silicon / x64) via desktop shell (Tauri 2 / WebView2 / WKWebView)  
**Default Language:** Simplified Chinese (`zh-CN`), with full English (`en-US`) i18n toggle  
**Themes:** Light (Daylight Studio), Dark (Obsidian Studio), and System Auto

---

## 1. Product Aesthetic & UX Principles

Holograph Studio transforms the `Feynman724/holograph` neural handwriting engine into a refined, **Apple-native / Texifier-inspired** desktop workstation. It is explicitly **not** a thin CLI parameter form.

### Core UX Tenets
1. **Tactile Paper-First Hierarchy**: The rendered handwritten sheet sits on a calm, recessed drafting mat with authentic A4 proportions, soft physical shadow, and instant paper/ink visual feedback. Chrome stays quiet so user writing and live output own the visual stage.
2. **Apple-Native Precision**: Unified 48px toolbar with centered view segmented control, hairline `1px` translucent dividers, crisp SF/PingFang typography, tabular numerals for all controls, and subtle micro-transitions (`150ms cubic-bezier(0.2, 0.8, 0.2, 1)`).
3. **Zero-Friction Authoring**: Built-in course templates (Mechanics, Probability, Linear Algebra, Circuits/TikZ), drag-and-drop `.md`/`.tex`/`.txt` import, CodeMirror 6 syntax highlighting, one-click LaTeX/TikZ snippet chips, auto-save to local persistence, and inline XeLaTeX error diagnostics.
4. **Honest Hardware & Licensing Clarity**:
   - Explicitly distinguish **CPU-ready Preset Rendering** (works everywhere, Windows & macOS) from **NVIDIA CUDA Personal Hand Building** (fast/quality profiling on Windows GPU, with `.holograph-hand` portable bundle export for seamless macOS rendering).
   - Surface transparent `CC BY-NC-SA 4.0` non-commercial preset data terms and third-party notices (`MIT`, `AGPL-3.0`, `GPL-2.0+`).
5. **Graceful Offline / Mock Preview Fallback**: Until the local Python sidecar is running (or when preset data is not yet downloaded), the frontend remains 100% interactive with a faithful local SVG/Canvas paper-and-ink simulation preview, clearly badged as offline simulation mode and automatically upgrading to live sidecar rendering upon health check pass.

---

## 2. Visual Design System

### 2.1 Typography
| Role | Font Stack | Size / Line-Height | Weight |
|---|---|---|---|
| **UI Body** | `-apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", "Segoe UI Variable Text", "Microsoft YaHei UI", "Noto Sans SC", sans-serif` | `13px / 1.45` | `400` / `500` |
| **Section Heading** | `"SF Pro Display", -apple-system, "PingFang SC", sans-serif` | `15px–20px / 1.3` | `600` |
| **Inspector Label** | UI Body | `11.5px / 1.35` | `500` (`letter-spacing: 0.01em`) |
| **Editor & Log Monospace** | `"JetBrains Mono", "SF Mono", "Cascadia Code", "Fira Code", Consolas, "PingFang SC", monospace` | `13.5px / 1.65` | `400` |
| **Numeric Readouts** | UI Body + `font-variant-numeric: tabular-nums` | `12px / 1.2` | `500` |

### 2.2 Color Tokens (`data-theme="light"` / `data-theme="dark"`)
| Token | Light Theme | Dark Theme | Usage |
|---|---|---|---|
| `--bg-app` | `#F5F5F7` | `#1C1C1E` | Window chrome, sidebars, toolbar |
| `--bg-surface` | `#FFFFFF` | `#242426` | Cards, panels, inputs, popovers |
| `--bg-surface-subtle` | `#F0F0F3` | `#2C2C2E` | Segmented tracks, hover fills, chips |
| `--bg-editor` | `#FFFFFF` | `#141416` | CodeMirror editor background |
| `--bg-canvas` | `#E8EAEF` | `#0E0E10` | Recessed preview desk stage |
| `--border-subtle` | `rgba(15, 23, 42, 0.08)` | `rgba(255, 255, 255, 0.08)` | Pane dividers, card outlines |
| `--border-strong` | `rgba(15, 23, 42, 0.15)` | `rgba(255, 255, 255, 0.16)` | Active inputs, buttons |
| `--text-primary` | `#1D1D1F` | `#F5F5F7` | Primary text & titles |
| `--text-secondary` | `#636366` | `#A1A1A6` | Descriptions, metadata |
| `--text-tertiary` | `#8E8E93` | `#6E6E73` | Hints, line numbers, disabled |
| `--accent` | `#0066CC` | `#2997FF` | Primary actions, active selections |
| `--accent-hover` | `#0052A3` | `#47A8FF` | Hover state for primary buttons |
| `--accent-soft` | `rgba(0, 102, 204, 0.10)` | `rgba(41, 151, 255, 0.16)` | Selected pills, active rows |
| `--success` | `#1A7F37` | `#3FB950` | Healthy runtime, calibrated profile |
| `--warning` | `#B25000` | `#E3B341` | Missing optional assets, screen-only hint |
| `--danger` | `#D1242F` | `#F85149` | XeLaTeX errors, destructive actions |
| `--gpu-badge` | `#6E40C9` | `#A371F7` | NVIDIA CUDA / ML extension accents |

### 2.3 Spacing, Radii & Elevation
- **Base grid**: `4px` (`--space-1: 4px`, `--space-2: 8px`, `--space-3: 12px`, `--space-4: 16px`, `--space-5: 20px`, `--space-6: 24px`).
- **Radii**: Controls `6px` (`--radius-sm`), Cards/Inputs `10px` (`--radius-md`), Modals/Sheets `14px` (`--radius-lg`), Pills `9999px`.
- **Shadows**:
  - `--shadow-sm`: `0 1px 2px rgba(0, 0, 0, 0.06)` (controls, segmented thumb)
  - `--shadow-paper`: `0 12px 32px rgba(15, 23, 42, 0.16), 0 2px 6px rgba(15, 23, 42, 0.08)` (A4 sheet on preview mat; deepened in dark theme).

---

## 3. Workspace Layout & Information Architecture

### 3.1 Top Window Toolbar (`48px` height)
- **Left Cluster**: Holograph Studio emblem + title, Sidebar collapse toggle (`⌘B` / `Ctrl+B`).
- **Center Cluster**: Segmented Navigation Bar:
  1. `工作室` / `Studio`
  2. `我的字迹` / `My Handwriting`
  3. `设置与环境` / `Settings`
- **Right Cluster**:
  - Sidecar Status Pill (`引擎就绪` / `离线模拟`, clickable to jump to Settings -> Runtime)
  - Primary Render Action (`渲染手写稿` / `Render`, `Ctrl+Enter`)
  - Theme Quick Toggle (Light/Dark)
  - Language Quick Switch (`中 / EN`)
  - Inspector collapse toggle (visible in Studio view)

### 3.2 View 1: Main Studio (`StudioView`) — 4-Pane Layout
```text
┌──────────────┬─────────────────────────┬──────────────────────────┬────────────────────┐
│ Left Sidebar │  Center-Left Editor     │  Center-Right Preview    │  Right Inspector   │
│ (248px, coll)│  (Resizable ~46%)       │  (Resizable ~54%)        │  (304px, coll)     │
│              │                         │                          │                    │
│ + Import /   │ [Doc Title] [.md/.tex]  │ [PDF|iPad|Photo|Scan|App]│ 1. 字迹 Hand (15+) │
│   New Doc    │ [Snippet Chips: $ $$    │ [Zoom - 100% + Fit]      │ 2. 纸张 Paper (26) │
│              │  align matrix TikZ ...] │ [Page < 1 / 2 >] [Export]│ 3. 笔墨 Pen & Ink  │
│ Documents    │ ┌─────────────────────┐ │ ┌──────────────────────┐ │ 4. 工整度与版式     │
│  - Auto-save │ │ CodeMirror 6 Editor │ │ │   A4 Handwritten     │ │    Messy/Header/   │
│  - Drag-drop │ │ Markdown + LaTeX    │ │ │   Page Sheet Stage   │ │    Seed/Figures    │
│              │ │ Line numbers        │ │ │   (Live / Fallback)  │ │ 5. 拍照与扫描      │
│ Templates    │ │ Syntax highlight    │ │ │                      │ │    Desk/Stock/     │
│  - Mechanics │ └─────────────────────┘ │ └──────────────────────┘ │    Deform/Light    │
│  - Prob/Stat │ [Diagnostics Drawer]    │ [Status & Render Bar]    │                    │
│  - LinAlg    │                         │                          │                    │
│  - Circuits  │                         │                          │                    │
│              │                         │                          │                    │
│ Render Hist. │                         │                          │                    │
└──────────────┴─────────────────────────┴──────────────────────────┴────────────────────┘
```

#### Upstream Fidelity in Inspector
All options map 1:1 to `holograph render` (`holograph/cli.py`, `holograph/env.py`, `p1/page.py`, `p9/papers.py`):
- **15 Preset Hands**: `neatest`, `neat`, `neat_slim`, `neat_round`, `neat_slant`, `neat_square`, `round`, `tall`, `wide`, `upright`, `slanted`, `cursive`, `hurried`, `big`, `small` + dynamically loaded personal profiles.
- **26+ Paper Templates** (categorized into *Ruled / 横线*, *Grid & Dots / 方格与点阵*, *School & Notes / 作业与笔记*, *Blank & Dark / 空白与深色*): exact RGB paper colors, ruling colors, and `screen_only` indicator for `dark_ruled` & `dark_dots` (warns/prevents incompatible `photo`/`scan` selection).
- **5 Look Modes**: `pdf` (Vector PDF), `ipad` (iPad PNG), `photo` (Phone Photo), `scan` (Flatbed Scan), `scanapp` (Scan App + `scan_mode`: `color` | `gray` | `bw`).
- **4 Pen Types**: `gel`, `ballpoint`, `fountain`, `pencil`; **7 Ink Presets**: `black`, `gel`, `blue`, `darkblue`, `red`, `green`, `graphite` + custom `#rrggbb` picker; **Pen Width**: `0.5–2.0`.
- **Layout & Realism**: `messy` (`0.0–3.0`), optional overrides `messy_text` & `messy_math`, `strikeouts` (`0.0–0.15`), `figure_style` (`freehand` | `ruler`), `header` + **Page-1 Header Position** (`left` | `center` | `right` | `custom` normalized center `{ x, y }` + interactive Keynote-style pointer drag overlay with smart alignment snap guides in `PreviewPane` and live re-render on drop), `page_numbers`, `pages` limit, `seed` with randomize action.
- **Word-Style Save As Export**: `导出矢量 PDF…`, `导出高清 PNG…`, `导出纸张照片 JPG…`, `导出全部格式…`, and `Ctrl/Cmd+E` open native OS Save As (`tauriBridge.saveFileDialog` with `defaultDir` remembering `lastExportDir`, sanitized `defaultName`, and OS filters), send exact `targetPath` to `POST /api/v1/render/{jobId}/export`, and show a toast with clickable **"打开所在位置"** (`open_path_in_os` with `reveal: true`). Outside Tauri, falls back to `window.showSaveFilePicker` or in-app `SaveAsModal`.
- **Photo Environment**: `desk` (`wood`, `white_desk`, `cloth`, `book`, `stack`), `stock` (`print`, `spiral`, `exercise`, `notebook`, `scratch`, `legal`), `deform` (`flat`, `curl`, `crease`, `wrinkle`, `corner`), `light` (`daylight`, `lamp`, `shadow`, `flash`).

### 3.3 View 2: My Handwriting (`HandwritingView`)
- **Hardware & Cross-Platform Banner**:
  - Displays live GPU/CUDA probe (`NVIDIA GPU · CUDA 可用` vs `仅渲染模式 · 无 CUDA GPU`).
  - Explains cross-platform workflow: build on Windows CUDA PC → export `.holograph-hand` bundle → import directly on macOS / non-GPU laptop for instant CPU rendering.
- **Personal Hand Profiles Manager**:
  - Profile cards with synthesized preview stroke badge, name, source (`作业 PDF` / `收集单` / `导入档案`), calibration status, character count, disk size, and actions: `在工作室使用`, `重命名`, `导出 .holograph-hand`, `删除`.
  - Top action: `导入 .holograph-hand 档案` (file picker + drag-drop).
- **3-Path Personal Hand Builder**:
  1. **iPad 手写笔记 PDF 导入** (GoodNotes / Notability / Apple Notes PDFs — multi-file picker, recommends ≥300 CJK chars).
  2. **纸质收集单打印与拍照扫描** (Choose `short_zh` ~5 min / `long_zh` ~15 min / `short_en` / `long_en` → generate & save blank PDF → upload scanned/photographed JPG/PNG/HEIC images).
  3. **平板数字收集单 / 网页手写** (Export PDF for iPad or open standalone HTML web sheet → upload filled PDF or downloaded `.json` stroke data).
- **Build Mode & Live Progress**:
  - `fast` (Fast profile, ~3–5 min, no SDT fine-tuning) vs `quality` (High-quality SDT fine-tuned model, ~15–30 min).
  - Step-by-step progress bar + streaming log output + cancel button.

### 3.4 View 3: Settings & Runtime Manager (`SettingsView`)
- **Sub-navigation**:
  1. `运行环境与资源包` (Runtime & Assets Health Dashboard)
  2. `存储与输出目录` (Storage & Custom Directories)
  3. `外观与语言` (Appearance, Language & Editor Preferences)
  4. `开源许可与致谢` (Open-Source Licenses, Data Terms & Citation)
- **Runtime & Assets Cards**:
  - Python Sidecar Engine (port, version, status, reconnect/restart)
  - Bundled XeLaTeX / TinyTeX + Pandoc (path, version, TeX package audit)
  - Preset Handwriting Data Pack (`holograph-data-v1.tar.gz`, ~210 MB, 15 presets + MathWriting symbols; online download with mirror URL option + offline `.tar.gz` import + SHA-256 status)
  - Optional ML / PyTorch CUDA + SDT Extension Pack (GPU model, VRAM, PyTorch CUDA wheel, SDT Chinese/English checkpoints, `holograph-models-v1.tar.gz`)
- **Custom Directories**:
  - User-configurable `dataRoot` (e.g., `E:\HolographData`), `modelsDir`, `cacheDir`, `outputDir` with native directory chooser bridge (Tauri `dialog.open` when inside desktop shell, editable input in browser mode) and disk usage bar.

---

## 4. Component Hierarchy

```text
App
├── AppProvider (StudioContext: documents, activeDoc, renderOptions, previewState, profiles, runtime, settings, i18n, theme)
├── TopToolbar
│   ├── ViewSwitcher (studio | handwriting | settings)
│   ├── SidecarStatusPill
│   └── PrimaryRenderButton & QuickToggles
├── StudioView
│   ├── DocumentSidebar
│   │   ├── ImportDropZone (.md / .tex / .txt)
│   │   ├── DocumentList (auto-save status, rename, delete)
│   │   ├── TemplateGallery (Mechanics, Probability, Linear Algebra, Circuits+TikZ)
│   │   └── RenderHistoryList
│   ├── SplitPaneContainer (draggable horizontal divider)
│   │   ├── EditorPane
│   │   │   ├── EditorHeader & SnippetToolbar
│   │   │   ├── CodeMirrorEditor (Markdown + LaTeX highlight, theme-synced)
│   │   │   └── DiagnosticsDrawer (XeLaTeX / glyph warnings & errors)
│   │   └── PreviewPane
│   │       ├── PreviewToolbar (Look tabs, Zoom, Page nav, Export menu)
│   │       ├── PreviewCanvas (Live backend image/PDF renderer OR Offline SVG/Paper simulator)
│   │       └── RenderStatusBar (progress bar, timing, hand/paper summary)
│   └── InspectorPanel
│       ├── HandPickerSection (15 presets + personal hands)
│       ├── PaperPickerSection (26+ templates with miniature visual swatches)
│       ├── PenInkSection (4 pens, 7 inks + custom hex, stroke width)
│       ├── RealismLayoutSection (messy, text/math split, strikeouts, figure style, header, page numbers, seed)
│       └── PhotoScanSection (desk, stock, deform, light, scan_mode)
├── HandwritingView
│   ├── HardwareCapabilityBanner (CUDA vs Render-Only + Win->Mac guide)
│   ├── PersonalHandList (cards, rename, delete, export/import .holograph-hand)
│   └── CaptureBuildWizard (3 capture tabs, short/long sheet export, fast/quality toggle, live log)
└── SettingsView
    ├── RuntimeHealthPanel (Sidecar, XeLaTeX/TinyTeX, 210MB Data Pack, Optional ML/CUDA Pack)
    ├── StoragePathsPanel (Data root, models, cache, output directories)
    ├── AppearanceLangPanel (Theme, ZH/EN language, editor prefs)
    └── LicensesPanel (MIT, CC BY-NC-SA 4.0, AGPL-3.0, GPL-2.0+, BibTeX citation)
```

---

## 5. State Management & Persistence

- **Lightweight React Context + Reducer Architecture** (`src/state/StudioContext.tsx`):
  - Zero heavy external store boilerplate; strictly typed actions and immutable updates.
  - **Local Persistence (`localStorage` + desktop config sync)**:
    - Documents list & contents auto-saved with `400ms` debounce (key `holograph.studio.docs.v1`).
    - Render options per session (key `holograph.studio.options.v1`).
    - Settings: theme, language, custom directory paths, editor font size (key `holograph.studio.settings.v1`).
    - Render history ring buffer (last 20 renders).
- **Internationalization (`src/i18n/translations.ts`)**:
  - Complete strongly typed dictionary for `zh-CN` (default) and `en-US`, including localized labels for all 15 preset hands, 26+ paper templates, pen types, desk environments, capture flows, and license notices.

---

## 6. Typed Frontend API & Tauri 2 IPC Layer (`src/services/`)

Designed to align 100% with `docs/core-api.md` (`/api/v1`) and `docs/packaging.md` (Tauri 2 IPC), with automatic **Mock / Offline Simulation Fallback** whenever the sidecar is unreachable or when running outside the Tauri desktop shell:

- **Tauri 2 IPC Bridge (`src/services/tauriBridge.ts`)**: Wraps `get_sidecar_info`, `get_sidecar_diagnostics`, `restart_sidecar`, `install_python_runtime`, `install_tinytex_runtime`, `get_bootstrap_config`, `set_data_root`, `pick_directory`, `pick_files`, `save_file_dialog`, `open_path_in_os`, and `get_platform_info` via `@tauri-apps/api/core` plus `sidecar:status` & `runtime:install-progress` events via `@tauri-apps/api/event`, falling back gracefully in browser dev mode.
- **Cold-Boot Sidecar Resilience & One-Click Runtime Installers**: Initializes desktop apps in explicit `starting` state (spinner + up to 60s cold-boot retry + `15s` `/health` timeout to absorb Windows Defender cold scans; never prematurely displaying fake `http://127.0.0.1:8765/api/v1` or "待安装"). Surfaces `get_sidecar_diagnostics` (`lastStderr`) on error, provides one-click **Install All Missing**, **Install/Repair Python**, **One-Click Install TinyTeX**, **Preset Pack** (with CN/Official/Custom mirror), and **ML Extension Pack** (`action: "install_all"` with live SSE logs, MB/s, Cancel & Retry, and granular GPU/PyTorch CUDA/SDT/OCR status badges).
- **My Handwriting Training UX**: Adds live prerequisite readiness checklist (NVIDIA GPU + PyTorch CUDA + SDT/OCR models) with one-click navigation to Settings ML Pack, cancellable SSE training progress/logs, and one-click **"Test Render in Studio"** upon completion.
- **Authenticated SSE Streaming (`src/services/sseParser.ts`)**: Uses `fetch()` + `ReadableStream` with `Authorization: Bearer <token>` headers (never unauthenticated native `EventSource`) to stream `/api/v1/jobs/{id}/events` (`progress`, `log`, `completed`, `failed`, `cancelled`).
- **Authenticated Blob Previews (`src/services/holographApi.ts`)**: Fetches generated page PNG/JPG artifacts with Bearer auth into managed `URL.createObjectURL()` Blob URLs (revoked cleanly on re-render/unmount; never native PDF iframes or unauthenticated `<img>` tags), guaranteeing WebView2/WKWebView parity.
- **Complete Live Endpoint Coverage**:
  - `GET /api/v1/health`, `hands`, `papers`, `pens`, `templates`
  - `POST /api/v1/render` (+ SSE progress & `POST /api/v1/jobs/{id}/cancel`), `POST /api/v1/render/{jobId}/export`
  - `POST /api/v1/sheets/generate` (all 6 variants: `short_zh`, `long_zh`, `short_en`, `long_en`, `supp_zh`, `supp_en`) & `GET /api/v1/sheets/web`
  - `POST /api/v1/uploads`, `profiles/build`, `profiles/{name}/pregen` (3,500 common CJK pre-materialization for Win→Mac portability), `PATCH`/`DELETE /api/v1/profiles/{name}`, `profiles/{name}/export` & `profiles/import` (`.holograph-hand`)
  - `POST /api/v1/assets/preset-pack` (online download with mirror URL + offline `.tar.gz` import) & `assets/ml-pack`, `GET`/`PUT /api/v1/settings/paths`, `POST /api/v1/cache/clear`.
- **First-Run Guided Banner & Keyboard Shortcuts**: Non-intrusive banner prompts one-click 202 MB preset download or offline `.tar.gz` import when live sidecar reports missing assets/TeX. Global shortcuts: `Ctrl/Cmd+Enter` (render), `Ctrl/Cmd+S` (save), `Ctrl/Cmd+E` (export), `Ctrl/Cmd+1/2/3` (switch views), `Ctrl/Cmd+B` (toggle sidebar).

---

## 7. Build & Tooling Stack (`e:\Holograph\frontend\`)

- **Runtime & Bundler**: Vite 6 + React 19 + TypeScript 5 (`strict: true`)
- **Code Editor**: CodeMirror 6 (`@codemirror/view`, `@codemirror/state`, `@codemirror/commands`, `@codemirror/language`, `@codemirror/lang-markdown`, `@codemirror/search`, `@lezer/highlight`) with custom LaTeX/Math highlighting overlay and seamless Light/Dark themes
- **Icons**: `lucide-react` (crisp 1.5px stroke icons matching Apple SF Symbols aesthetic)
- **Styling**: Native CSS custom properties (`src/styles/tokens.css`, `src/styles/global.css`, modular component stylesheets) — zero bloated CSS runtime overhead, instant theme switching, predictable WebView rendering across Windows WebView2 and macOS WKWebView.
- **Verification Gates**:
  - `npx tsc --noEmit` (zero TypeScript errors)
  - `npm run build` (clean Vite production bundle in `frontend/dist/`)
