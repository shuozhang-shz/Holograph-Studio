# Holograph Studio v0.1.0

**Holograph Studio** 首个公开预览版正式发布！基于开源神经手写引擎 [`Feynman724/holograph`](https://github.com/Feynman724/holograph)，以 **Tauri 2 + React 19 / TypeScript + 独立 Python Sidecar + 内置隔离版 TinyTeX (XeLaTeX)** 打造开箱即用的跨平台手写体作业与笔记生成桌面工作室。

---

## 核心亮点 / Highlights

- **零安装依赖（Zero-Install）**：Windows 安装包内置便携版 Python 3.12（`python-build-standalone`）、隔离版极简 TinyTeX（`XeTeX 2026` + `STIX Two` + `FandolSong` / `FandolHei` + `amsmath` / `mhchem` / `siunitx` / `physics` / `tikz` / `pgfplots` / `circuitikz` / `chemfig` / `tikz-cd`）与 Pandoc，无需用户手动安装 Python、Git 或 TeX Live，且完全不污染系统 `PATH` 与已有 TeX 环境。
- **Apple-Native / Texifier 风格四栏工作室**：支持浅色 / 深色 / 系统主题与简体中文 / English 实时切换；集成 CodeMirror 6（Markdown + LaTeX 语法高亮与数学/TikZ 快捷片段）、实时多视图分页预览（矢量 PDF、iPad PNG、手机实拍 Photo、平板扫描 Scan、扫描王 ScanApp）以及一键导出。
- **完整引擎特性**：支持全部 **15 套预设字迹**、**27 种纸张模板**、**4 种笔型与自定义墨色/笔宽**、文本/公式独立工整度调节（`messy`, `messy_text`, `messy_math`）、划改率、页眉/页码、手绘/尺规 TikZ 图形渲染，内置连续介质力学、概率论、线性代数与电路 TikZ 示例模板。
- **「我的字迹」个人手写建档 & Windows → macOS 跨平台迁移**：
  - 支持三种采集流：iPad 作业 PDF 导入、6 套纸质/电子收集单（`short`/`long`/`supp` × `zh`/`en`）打印拍照、平板网页手写 JSON。
  - 支持 Windows NVIDIA CUDA 本地建档与一键预生成 3,500 常用汉字，打包为隐私脱敏 + SHA-256 校验的 **`.holograph-hand`** 档案，可直接导入 macOS 或无独显电脑离线 CPU 渲染。
- **自定义数据根目录**：首次启动与设置页均可自定义数据存储路径（例如 `E:\HolographData`），模型、预设、缓存与导出全部存于用户指定盘符，应用安装目录保持只读安全。

---

## 下载与校验 / Downloads & Checksums

| 文件 | 平台 | 大小 | SHA-256 |
|---|---|---|---|
| `Holograph Studio_0.1.0_x64-setup.exe` | Windows 10/11 (x64 NSIS 安装包，支持简中/英文与免管理员单用户安装) | **253.64 MiB** (`265,956,755` B) | `adefbd13d1d50e4fdbdb6bc6ca5d095eaae3285a713ad92988179f46b91a2111` |

*(注：生产单文件主程序 `holograph-studio.exe` 为 `3.76 MiB`，SHA-256 `1a0135a34a654ef5297387285a8064abe19badf302ffffc4c13db7e99c3dbb79`。)*

### macOS (Apple Silicon `arm64` / Intel `x64`) 构建说明
本仓库已包含完整的 macOS 零安装构建脚本（`scripts/fetch-tinytex.sh`、`scripts/fetch-python-runtime.sh`、`scripts/stage-resources.sh`）及 GitHub Actions 三端发布工作流（`.github/workflows/release.yml`）。在 macOS 上可直接运行：
```bash
(cd frontend && npm ci && npm run build)
bash scripts/stage-resources.sh arm64   # Intel Mac 改为 x86_64
npx @tauri-apps/cli@2 build --target aarch64-apple-darwin --bundles dmg
```

---

## 首次使用指南（Strategy A 预设字迹包）

为保持安装包轻巧并清晰遵循 `CC BY-NC-SA 4.0` 数据许可，基础安装包不包含 202 MB 预设字迹数据包：
1. 安装并启动 **Holograph Studio** 后，先在 **「设置 → 存储与输出目录」** 确认数据目录（推荐非系统盘，如 `E:\HolographData`）。
2. 点击顶部引导横幅或 **「设置 → 运行环境与资源包」** 中的 **一键下载预设字迹包**（`holograph-data-v1.tar.gz`，201.6 MiB，自动流式进度显示与 SHA-256 校验 `b63a42d3...a052aac`）。
3. **离线 / 国内加速**：支持填写自定义镜像 URL，或手动下载 `holograph-data-v1.tar.gz` 后点击 **「导入本地压缩包」** 离线安装。
4. **个人字迹 GPU 扩展（仅 Windows NVIDIA CUDA 需要）**：在「设置 → 运行环境与资源包」按需安装到 `<data_root>\ml-ext\`，不污染基础运行时。

---

## 质量验证摘要 / QA Verification

- 自动化单元测试全部通过：**41/41**（Frontend `tsc` + `vitest` 16/16，Backend `pytest` 19/19，Tauri 2 Rust `cargo test --lib` 6/6）。
- 已在纯净隔离 `PATH`（无系统 Python / 无系统 TeX）下完成独立 Release 主程序启动、内置 Python 3.12.16 + 隔离 TinyTeX (`XeTeX 2026`) 实时渲染（中文连续介质力学公式 + TikZ 图形，5.34s 完成，0 诊断错误）、窗口关闭零孤儿进程回收等全链路实测。

---

## 开源许可与合规说明 / Licenses

- **Holograph Studio 与上游核心代码**：MIT License（上游 © 2026 Feynman Sun）。
- **随安装包分发的运行时**：PyMuPDF（**GNU AGPL-3.0**；对应完整源代码见 [`https://github.com/shuozhang-shz/Holograph-Studio`](https://github.com/shuozhang-shz/Holograph-Studio)）、Pandoc（**GNU GPL-2.0-or-later**）、TinyTeX / STIX Two（SIL OFL 1.1）/ Fandol（GPL-3.0 + Font Exception）、python-build-standalone（PSF-2.0）、Tauri 2（MIT / Apache-2.0）。
- **预设字迹与公式符号包（`holograph-data-v1.tar.gz`）**：**CC BY-NC-SA 4.0**（非商业用途、署名 *"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"*、相同方式共享；不含任何 CASIA 数据）。
- **可选个人建档识别器（`holograph-models-v1.tar.gz`）**：仅限非商业研究用途，基础安装包不包含。
