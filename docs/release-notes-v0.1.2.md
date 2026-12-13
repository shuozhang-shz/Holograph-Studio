# Holograph Studio v0.1.2

**Holograph Studio `v0.1.2`** 重点修复了 Windows 安装目录启动内置引擎与 TinyTeX 的兼容性问题，全面升级 **设置页一键安装 / 修复体验**，并彻底解决 **个人字迹训练扩展包安装卡顿与 CUDA 训练链路** 问题。

---

## 更新内容 / What's New in v0.1.2

### 1. Windows 安装版内置 Sidecar & TinyTeX 启动修复
- **修复 Windows `\\?\` 扩展路径前缀导致内置 TinyTeX / Sidecar 失效**：清理 Tauri `resource_dir()` 在 Windows 上返回的 `\\?\` UNC 前缀，避免 TeX Live `kpathsea`（`kpsewhich` / `xelatex`）无法定位 `texmf.cnf`、LaTeX 宏包与 STIX2 / Fandol 字体，兼容含空格与只读安装路径（如 `C:\Program Files\Holograph Studio\`）。
- **冷启动健康检测与诊断加固**：放宽冷启动等待（Sidecar 就绪 `45s`、`/api/v1/health` 前端 `15s` / 看门狗 `12s`）并加速后端健康探测（并行探测 + 单次 `kpsewhich` + 20s 缓存），消除首次启动误报“待安装”或回退至假端口 `127.0.0.1:8765` 的问题；新增 `<data_root>/logs/sidecar-shell.log`（自动脱敏令牌）与 `get_sidecar_diagnostics` 启动错误日志面板。
- **自动发现用户修复运行时**：支持从 `<data_root>/runtime/{python,tinytex}` 自动加载一键安装/修复的便携 Python 与 TinyTeX。

### 2. 运行环境面板一键安装 / 修复 & 镜像加速
- **顶部「一键安装全部缺失组件」**：自动按序安装缺失的 Python 引擎 → TinyTeX → 预设字迹包。
- **单组件一键安装与修复**：Python 引擎卡片新增 **「立即启动」** 与 **「一键下载安装 / 修复引擎」**；TinyTeX 卡片新增 **「一键下载并安装 TinyTeX」**；预设字迹包与训练扩展包均支持 **国内镜像加速（阿里云 / 清华源） / 官方源 / 自定义镜像** 切换。
- **实时进度日志、取消与失败重试**：安装与训练任务均提供实时滚动日志、下载速率（MB/s）、随时取消按钮与持久化失败提示 / 重试入口。

### 3. 个人字迹训练扩展包（PyTorch CUDA + SDT）与真机训练修复
- **彻底解决训练扩展包卡死与 CPU 版 PyTorch 劫持**：改用精准匹配的 PyTorch CUDA wheel 解析（`torch 2.9.1+cu128` + `torchvision 0.24.1+cu128`，杜绝 PyPI CPU 版覆盖或破坏内置 `numpy`/`pymupdf`），支持 **8 线程 HTTP Range 分片并发下载** 与阿里云/清华加速镜像。
- **统一四阶段一键安装（`action="install_all"`）**：自动依次安装 ① PyTorch CUDA 与 ML 依赖 → ② `holograph-models-v1` 识别模型 → ③ `dailenson/SDT`（`master` 分支）源码 → ④ SDT 权重与 HTTP Range 精准抽取的 `Chinese_content.pkl` / `English_content.pkl`（无需下载 6 GB 完整 CASIA 压缩包）。
- **Windows 个人字迹全链路训练修复与实测通过**：修复 Windows 下 `p3.homework.extract` 多进程派生、`p11.read.read_pdf` 空白收集单路径定位、缺失 `six` 依赖及离线 `resnet18` / SDT 温度采样兼容问题；已在 **RTX 4060 Ti (8 GB)** 上实测通过 **极速建档 (`fast`)**、**高质量 SDT 微调 (`quality`)**、**常用字预生成 (`pregen`)**、中文公式渲染与 `.holograph-hand` 导出导入全流程。

---

## 下载与校验 / Downloads & Checksums

| 文件 | 平台 | 大小 | SHA-256 |
|---|---|---|---|
| `Holograph.Studio_0.1.2_x64-setup.exe` | Windows 10/11 (x64 NSIS 安装包，支持简中/英文与免管理员单用户安装) | **253.89 MiB** (`266,227,532` B) | `d771331a98e742facce10b5ee6262ffa4a67bde9c5c83077964c7bb08240a9d0` |
| `Holograph.Studio_0.1.2_aarch64.dmg` | macOS 13+ Apple Silicon (`M1/M2/M3/M4`, `arm64`) | 见 Release 附件 | 见 `SHA256SUMS.txt` |
| `Holograph.Studio_0.1.2_x64.dmg` | macOS 13+ Intel (`x86_64`) | 见 Release 附件 | 见 `SHA256SUMS.txt` |

*(注：Windows 生产单文件主程序 `holograph-studio.exe` 为 `3.87 MiB` / `4,060,672` B，SHA-256 `d571e4c6199ba558bcff49764be57b20602d0752528b3816ede38eb5605e7a28`。完整三端校验和请核对本页附件 `SHA256SUMS.txt`。)*

> **macOS 首次打开提示（未公证社区构建）**  
> 本版本 macOS `.dmg` 尚未进行 Apple Developer ID 公证。拖入「应用程序」文件夹后，如系统提示 *"已损坏，无法打开"* 或 *"无法验证开发者"*，请在终端执行一次以下命令解除隔离属性后再启动：
> ```bash
> xattr -cr "/Applications/Holograph Studio.app"
> ```

---

## 首次使用与质量验证摘要

- **预设字迹包（Strategy A）**：安装启动后进入 **「设置 → 运行环境与资源包」**，可直接使用国内加速镜像一键下载 `holograph-data-v1.tar.gz`（201.6 MiB，CC BY-NC-SA 4.0）或导入本地压缩包；个人字迹建档扩展包可在同页一键安装至 `<data_root>\ml-ext\`。
- **质量验证**：自动化单元测试 **71/71 全部通过**（Frontend `tsc` + `vitest` 23/23，Backend `pytest` 33/33，Tauri 2 Rust `cargo test --lib` 15/15），并通过纯净 `PATH` 含空格只读安装目录实测与 RTX 4060 Ti 真机个人字迹训练渲染 E2E 验证。

---

## 开源许可与合规说明 / Licenses

- **Holograph Studio 与上游核心代码**：MIT License（上游 © 2026 Feynman Sun）。
- **随安装包分发的运行时**：PyMuPDF（**GNU AGPL-3.0**；完整源代码见 [`https://github.com/shuozhang-shz/Holograph-Studio`](https://github.com/shuozhang-shz/Holograph-Studio)）、Pandoc（**GNU GPL-2.0-or-later**）、TinyTeX / STIX Two（SIL OFL 1.1）/ Fandol（GPL-3.0 + Font Exception）、python-build-standalone（PSF-2.0）、Tauri 2（MIT / Apache-2.0）。
- **预设字迹与公式符号包（`holograph-data-v1.tar.gz`）**：**CC BY-NC-SA 4.0**（非商业用途、署名 *"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"*、相同方式共享；不含任何 CASIA 数据）。
- **可选个人建档识别器与 SDT 权重**：仅限非商业研究用途，基础安装包不包含。
