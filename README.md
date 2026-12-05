# Holograph Studio

**零安装、跨平台（Windows + macOS）本地手写体作业与笔记生成桌面工作室**  
项目主页：[`https://github.com/shuozhang-shz/Holograph-Studio`](https://github.com/shuozhang-shz/Holograph-Studio)  
基于开源项目 [`Feynman724/holograph`](https://github.com/Feynman724/holograph) 构建，采用 **Tauri 2 + React 19 / TypeScript + 独立 Python Sidecar + 内置极简 XeLaTeX (TinyTeX)** 架构。

安装即用：终端用户无需手动安装 Python、Git、Pandoc 或数 GB 的 TeX Live / MacTeX。

---

## 核心特性 / Highlights

- **Apple-Native / Texifier 风格四栏工作室界面**：支持浅色 / 深色 / 跟随系统主题与简体中文 / English 实时切换，内置 CodeMirror 6（Markdown + LaTeX 语法高亮与公式/TikZ 快捷片段）、实时分页预览（矢量 PDF、iPad PNG、手机实拍 Photo、平板扫描 Scan、扫描王 ScanApp）与错误诊断面板。
- **完整保留 Holograph 引擎能力**：
  - **15 套预设字迹**（`neatest`, `neat`, `neat_slim`, `neat_round`, `neat_slant`, `neat_square`, `round`, `tall`, `wide`, `upright`, `slanted`, `cursive`, `hurried`, `big`, `small`）+ **无限个人字迹档案**。
  - **27 种纸张模板**（米黄双栏、练习本、方格/点阵/毫米坐标/工程纸、康奈尔笔记、答题纸、实验报告纸、深色屏幕纸等，自动处理 `screen_only` 规则）。
  - **4 种笔型与丰富物理仿真**：中性笔 / 圆珠笔 / 钢笔 / 铅笔、笔宽/墨色自定义、文本与公式独立工整度（`messy`, `messy_text`, `messy_math`）、划改率、页眉/页码、手绘/尺规 TikZ 图形（支持 `tikz`, `pgfplots`, `circuitikz`, `chemfig`, `tikz-cd`, `mhchem`, `siunitx`, `physics`）。
- **「我的字迹」个人手写建档 & Windows → macOS 跨平台迁移**：
  - 支持三种采集流：iPad 作业 PDF 导入（GoodNotes / Notability / Apple Notes）、纸质 6 套收集单打印拍照/扫描、平板网页手写 JSON 导入。
  - 支持在具备 NVIDIA CUDA GPU 的 Windows 主机上建档（`fast` 快速 / `quality` 微调）并一键预生成 3,500 常用汉字，打包为 **`.holograph-hand`** 便携压缩包（自动剔除原始作业隐私文件并附带 SHA-256 校验），直接导入 macOS 或无独显笔记本离线 CPU 渲染。
- **完全隔离的零安装运行时与自定义存储目录**：
  - 内置 `python-build-standalone 3.12` 与隔离版 `TinyTeX`（`STIX Two` + `FandolSong` / `FandolHei` + `shell_escape=f` 安全加固），不污染系统 `PATH` 或已有 TeX Live / MiKTeX。
  - 支持首次启动及设置页自定义数据根目录（如 `E:\HolographData`），将预设数据包、个人字迹、缓存与输出文件彻底放在用户指定磁盘。
  - **分层按需下载**：基础安装包小巧轻量（~185–230 MB）；首次启动自动校验下载 202 MB 预设字迹包（支持国内镜像 URL 及离线 `.tar.gz` 导入）；个人建档所需 PyTorch CUDA + 识别器 + SDT 仅在需要时独立安装到 `<data_root>/ml-ext/`。

---

## 系统架构 / Architecture

```text
e:\Holograph\
├── frontend\               # React 19 + TypeScript + Vite 6 + CodeMirror 6 工作室 UI
├── backend\                # FastAPI + Uvicorn 本地 HTTP/SSE Sidecar（/api/v1）+ Windows 运行时补丁层
├── src-tauri\              # Tauri 2 Rust 桌面壳（Win32 Job Object / macOS 进程组守护、随机端口 + Bearer Token、原生文件对话框）
├── vendor\holograph\       # 上游 Feynman724/holograph v0.1.0 核心引擎（只读保留，无直接侵入式修改）
├── runtime\                # 本地构建的零安装运行时缓存（tinytex/ 与 python/）
├── scripts\                # 跨平台运行时构建、打包与开发辅助脚本（PowerShell / Bash）
├── .github\workflows\      # GitHub Actions CI & Windows NSIS / macOS (arm64 + x64) DMG 发布矩阵
└── docs\
    ├── core-api.md         # 上游引擎分析、.holograph-hand 规范与 /api/v1 Sidecar 契约
    ├── design-spec.md      # 视觉设计系统、四栏工作室规范与前端状态/IPC 架构
    └── packaging.md        # 本机工具链审计、Tauri 2 方案、TinyTeX/Python 隔离与合规手册
```

---

## 本地开发快速启动 / Development Quickstart

### 前置依赖（开发者机器）
- **Windows 10/11 x64**：Node.js 20+、Python 3.12、Rust (`stable-x86_64-pc-windows-msvc`)、Visual Studio 2022 C++ Build Tools + Windows SDK、Edge WebView2 Runtime。
  > **Windows PowerShell 5.1 提示**：若系统默认执行策略阻止 `.ps1`，请始终使用 `npm.cmd` / `npx.cmd`，或通过 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File ...` 运行脚本。
- **macOS 12+ (Apple Silicon / Intel)**：Xcode Command Line Tools、Node.js 20+、Python 3.12、Rust (`aarch64-apple-darwin` / `x86_64-apple-darwin`)。

### 1. 准备本地隔离 TinyTeX（零系统 TeX 依赖）
```powershell
# Windows (可选指定清华 CTAN 镜像加速)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\fetch-tinytex.ps1 `
  -CtanMirror "https://mirrors.tuna.tsinghua.edu.cn/CTAN/systems/texlive/tlnet"
```
```bash
# macOS (universal-darwin)
bash scripts/fetch-tinytex.sh
```

### 2. 安装前端与后端开发依赖
```powershell
# 前端
cd frontend
npm.cmd install
npm.cmd run build

# 后端（Python 3.12 虚拟环境）
cd ..\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e ..\vendor\holograph
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
```

### 3. 一键启动桌面开发模式
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\dev.ps1
```
`src-tauri` 将自动读取或初始化 `bootstrap.json`（开发模式默认数据目录为 `<repo>\HolographData`），自动以隔离环境变量拉起 Python Sidecar（`HOLOGRAPH_SIDECAR_READY` 握手 + 256-bit 随机 Bearer Token + `FN_TEXBIN=runtime\tinytex\bin\windows`）。

### 4. 运行全部自动化测试
```powershell
# 前端类型检查 + Vitest 单元测试 + 构建
cd frontend; npm.cmd run typecheck; npm.cmd test; npm.cmd run build

# 后端 pytest（含实时 Sidecar、TinyTeX 编译、.holograph-hand 导出导入测试）
e:\Holograph\backend\.venv\Scripts\pytest.exe -v e:\Holograph\backend\tests

# Tauri 2 Rust 单元测试
cd e:\Holograph\src-tauri; cargo test --lib
```

---

## 构建零安装发行版 / Building Zero-Install Releases

### Windows x64 NSIS 安装包 (`.exe`)
默认采用 **Strategy A**（轻量安装包，首次启动自动校验下载 202 MB `CC BY-NC-SA 4.0` 预设数据包，支持镜像和离线导入）：
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\build-release.ps1
```
如需构建**个人全离线安装包**（将 `holograph-data-v1.tar.gz` 预校验并内嵌到 `resources\preload\`）：
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\build-release.ps1 -IncludePresetData
# 或使用已下载的本地压缩包：
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\build-release.ps1 `
  -IncludePresetData -PresetDataFile "E:\Downloads\holograph-data-v1.tar.gz"
```
输出安装包位于：`src-tauri\target\release\bundle\nsis\Holograph Studio_*_x64-setup.exe`。

### macOS Apple Silicon / Intel (`.dmg`)
```bash
# 1. 构建前端
(cd frontend && npm ci && npm run build)

# 2. 组装对应架构的便携 Python 3.12 + 通用 TinyTeX 资源（arm64 或 x86_64）
#    如需全离线包，加 INCLUDE_PRESET_DATA=1
bash scripts/stage-resources.sh arm64

# 3. 打包 .dmg
npx @tauri-apps/cli@2 build --target aarch64-apple-darwin --bundles dmg
```

### GitHub Actions 自动化跨平台发布
推送版本标签（如 `git tag v0.1.0 && git push origin v0.1.0`）或在 Actions 页面手动触发 **`Release Holograph Studio`**（可勾选 `include_preset_data`），将自动并行构建并上传 Draft Release：
- `windows-latest` → `x64` NSIS `.exe`
- `macos-14` → `aarch64` (Apple Silicon) `.dmg`
- `macos-15-intel` → `x86_64` (Intel) `.dmg`

---

## 自定义存储与 Windows → macOS 字迹迁移

- **自定义数据目录（如 `E:\HolographData`）**：
  - 引导指针仅占用 ~500 字节存于系统标准配置目录（`%APPDATA%\HolographStudio\bootstrap.json` / `~/Library/Application Support/HolographStudio/bootstrap.json`）。
  - 所有预设数据（`data/`）、公式与图形缓存（`cache/`）、默认导出（`outputs/`）及可选 GPU 扩展（`ml-ext/`）均存放在用户指定的 `dataRoot`，安装包目录保持完全只读。
- **Windows 建档 → macOS 渲染工作流**：
  1. 在带 NVIDIA GPU 的 Windows 电脑打开 **「我的字迹」**，通过作业 PDF 或收集单建立个人字迹档案。
  2. 点击 **「预生成 3,500 常用字」**，再点击 **「导出 `.holograph-hand`」**（自动移除原始作业图片与路径等隐私文件）。
  3. 将 `.holograph-hand` 复制到 Mac，在 **「我的字迹」** 点击 **「导入」**，即可纯 CPU 离线以本人字迹渲染作业。

---

## 开源许可与数据合规 / Licenses & Attribution

完整第三方许可列表见 [`scripts/THIRD_PARTY_LICENSES.md`](scripts/THIRD_PARTY_LICENSES.md) 及应用内 **「设置 → 开源许可与致谢」**：

| 组件 | 许可证 | 说明 |
|---|---|---|
| **Holograph 核心代码** (`vendor/holograph/`) | **MIT** | © 2026 Feynman Sun |
| **PyMuPDF (`fitz`)** | **GNU AGPL-3.0**（或 Artifex 商业许可） | 随桌面端分发时，组合发行版须遵循 AGPL-3.0 并提供完整对应源代码 |
| **Pandoc** (`pypandoc_binary`) | **GNU GPL-2.0-or-later** | 随运行时独立进程调用，保留 GPL 声明 |
| **预设字迹与公式符号包** (`holograph-data-v1.tar.gz`) | **CC BY-NC-SA 4.0** | 含 Google MathWriting 轨迹，**仅限非商业用途**，须署名 *"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"*；不含任何 CASIA 原始数据 |
| **汉字识别器权重** (`holograph-models-v1.tar.gz`) | **非商业研究用途** | 仅随可选 GPU 扩展按需下载，不内嵌于基础安装包 |
| **SDT 代码与权重** (`dailenson/SDT`) | 代码 **MIT**；权重遵循上游条款 | 不由本项目再分发，用户在 GPU 扩展向导中自行获取 |
| **TinyTeX / STIX Two / Fandol** | **LPPL-1.3c** / **SIL OFL 1.1** / **GPL-3.0 + Font Exception** | 随隔离版 TinyTeX 分发 |
| **Python (`python-build-standalone`) & Tauri 2** | **PSF-2.0** / **MIT / Apache-2.0** | 完整许可声明随包附带 |
