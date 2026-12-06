# Holograph Studio v0.1.1

**Holograph Studio `v0.1.1`** 现已发布！本次更新带来 **首页页眉灵活排版与自由拖拽定位**、**Word 风格原生「另存为」导出工作流**，并进一步加固跨平台进程清理与 macOS 无头 DMG 打包流水线。

---

## 更新内容 / What's New in v0.1.1

### 1. 首页页眉位置控制 & 自由拖拽（Page-1 Header Positioning）
- **四种对齐/定位模式**：右侧检查器新增页眉位置分段控制，支持 **居左（`left`）**、**居中（`center`）**、**居右（`right`）** 以及 **自由定位（`custom`）**。
- **2D 实时拖拽定位**：开启页眉后，可在实时预览区首页直接按住页眉虚线热区在纸张安全边距内自由 2D 拖拽定位（支持自定义水平比例 `headerX` 与垂直位置 `headerY`），并附带重置按钮，自动防越界裁剪且与手写正文安全留白协调。
- **渲染管线贯通**：前后端与核心排版管线完整透传 `headerAlign` / `headerX` / `headerY`，实时渲染 PDF / PNG / 实拍 / 扫描多视图一致生效。

### 2. Word 风格原生「另存为」导出（Word-Style Native Save As）
- **一键弹出原生保存对话框**：点击顶部工具栏 **导出 / Save As**（支持 `Ctrl+S` / `Cmd+S`）即可按所选格式（PDF / PNG / Photo / Scan / ScanApp / 全部打包）弹出系统原生「另存为」文件选择器（或批量导出目录选择器），自由修改文件名与保存路径。
- **自动记忆导出目录**：持久化记录用户最近一次选择的保存目录（`lastExportDir`），再次导出时自动定位至上次目录。
- **导出完成后快速定位**：导出成功提示提供 **「在资源管理器中显示 / Reveal in Finder」** 快捷按钮（Windows Explorer `/select,`、macOS Finder Reveal），一键选中刚生成的文件。

### 3. 跨平台稳定性与发布流水线加固（Reliability & Packaging）
- **POSIX 进程组安全防护**：后端 `terminate_proc` 在 Linux / macOS 下仅对独立进程组安全发送 `killpg`，避免误伤父进程组。
- **macOS Intel / Apple Silicon 无头 DMG 构建**：CI 发布工作流改为纯无头 `hdiutil create -format UDZO` 生成 Apple Silicon（`aarch64`）与 Intel（`x64`）双架构 `.dmg`，彻底消除 Intel macOS 上 Finder AppleScript 偶发挂起问题。

---

## 下载与校验 / Downloads & Checksums

| 文件 | 平台 | 大小 | SHA-256 |
|---|---|---|---|
| `Holograph.Studio_0.1.1_x64-setup.exe` | Windows 10/11 (x64 NSIS 安装包，支持简中/英文与免管理员单用户安装) | **253.63 MiB** (`265,949,588` B) | `dcb20af63b2886e339c7229504712e09103561f343f5cbe0e1e2b6ee44be29f9` |
| `Holograph.Studio_0.1.1_aarch64.dmg` | macOS 13+ Apple Silicon (`M1/M2/M3/M4`, `arm64`) | 见 Release 附件 | 见 `SHA256SUMS.txt` |
| `Holograph.Studio_0.1.1_x64.dmg` | macOS 13+ Intel (`x86_64`) | 见 Release 附件 | 见 `SHA256SUMS.txt` |

*(注：Windows 生产单文件主程序 `holograph-studio.exe` 为 `3.77 MiB` / `3,952,640` B，SHA-256 `1a4d5c67c2e2a61c20f28db213ef4ddb2b278c8ccc0311483f10a18769630f9a`。完整校验和请核对本页附件 `SHA256SUMS.txt`。)*

> **macOS 首次打开提示（未公证社区构建）**  
> 本版本 macOS `.dmg` 尚未进行 Apple Developer ID 公证。拖入「应用程序」文件夹后，如系统提示 *"已损坏，无法打开"* 或 *"无法验证开发者"*，请在终端执行一次以下命令解除隔离属性后再启动：
> ```bash
> xattr -cr "/Applications/Holograph Studio.app"
> ```

---

## 首次使用指南（Strategy A 预设字迹包）

为保持安装包轻巧并严格遵循 `CC BY-NC-SA 4.0` 数据许可，基础安装包不包含 202 MB 预设字迹数据包：
1. 安装并启动 **Holograph Studio** 后，先在 **「设置 → 存储与输出目录」** 确认数据目录（推荐非系统盘，如 `E:\HolographData`）。
2. 点击顶部引导横幅或 **「设置 → 运行环境与资源包」** 中的 **一键下载预设字迹包**（`holograph-data-v1.tar.gz`，201.6 MiB，自动流式进度显示与 SHA-256 校验 `b63a42d3...a052aac`）。
3. **离线 / 国内加速**：支持填写自定义镜像 URL，或手动下载 `holograph-data-v1.tar.gz` 后点击 **「导入本地压缩包」** 离线安装。
4. **个人字迹 GPU 扩展（仅 Windows NVIDIA CUDA 需要）**：在「设置 → 运行环境与资源包」按需安装到 `<data_root>\ml-ext\`，不污染基础运行时。

---

## 质量验证摘要 / QA Verification

- 自动化单元测试全部通过：**54/54**（Frontend `tsc` + `vitest` 21/21，Backend `pytest` 24/24，Tauri 2 Rust `cargo test --lib` 9/9）。
- 已在纯净隔离 `PATH`（无系统 Python / 无系统 TeX）下完成 `v0.1.1` Release 主程序独立启动与零孤儿进程回收实测：内置 `Python 3.12.16 · Sidecar 0.1.1` 与隔离 TinyTeX（`XeTeX 2026`）正常就绪，首页页眉 `headerAlign="custom"` 自由定位（`headerPos={0.72, 0.22}` → `headerBox.cx=0.72, cy=0.22`）真实中文公式渲染通过，Word 风格 `targetPath` 单文件 PDF / PNG 及全量 `all` 导出全部通过。

---

## 开源许可与合规说明 / Licenses

- **Holograph Studio 与上游核心代码**：MIT License（上游 © 2026 Feynman Sun）。
- **随安装包分发的运行时**：PyMuPDF（**GNU AGPL-3.0**；对应完整源代码见 [`https://github.com/shuozhang-shz/Holograph-Studio`](https://github.com/shuozhang-shz/Holograph-Studio)）、Pandoc（**GNU GPL-2.0-or-later**）、TinyTeX / STIX Two（SIL OFL 1.1）/ Fandol（GPL-3.0 + Font Exception）、python-build-standalone（PSF-2.0）、Tauri 2（MIT / Apache-2.0）。
- **预设字迹与公式符号包（`holograph-data-v1.tar.gz`）**：**CC BY-NC-SA 4.0**（非商业用途、署名 *"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"*、相同方式共享；不含任何 CASIA 数据）。
- **可选个人建档识别器（`holograph-models-v1.tar.gz`）**：仅限非商业研究用途，基础安装包不包含。
