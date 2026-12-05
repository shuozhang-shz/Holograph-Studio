"""Static & dynamic catalogs for hands, papers, pens, templates, and licenses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import StudioConfig

# 15 official presets matching holograph.env.PRESETS + p10.build.KNOBS + frontend PRESET_HANDS
PRESET_HAND_CATALOG: list[dict[str, Any]] = [
    {"id": "neatest", "slug": "neatest", "zh": "最工整", "en": "Neatest", "tagZh": "极度工整 · 考试范本", "tagEn": "Ultra neat · Exam style", "hc": 0.66, "penPx": 3.6, "slantDeg": 1, "weight": 0.95, "letterSpacing": 0.02},
    {"id": "neat", "slug": "neat", "zh": "工整", "en": "Neat", "tagZh": "清秀平衡 · 推荐默认", "tagEn": "Balanced · Recommended", "hc": 0.62, "penPx": 3.4, "slantDeg": 3, "weight": 1.0, "letterSpacing": 0.01},
    {"id": "neat_slim", "slug": "neat_slim", "zh": "工整清秀", "en": "Neat Slim", "tagZh": "笔画纤细 · 秀气", "tagEn": "Fine strokes · Slender", "hc": 0.58, "penPx": 3.1, "slantDeg": 2, "weight": 0.85, "letterSpacing": 0.02},
    {"id": "neat_round", "slug": "neat_round", "zh": "工整圆润", "en": "Neat Round", "tagZh": "圆润饱满 · 温和", "tagEn": "Soft curves · Rounded", "hc": 0.64, "penPx": 4.2, "slantDeg": 2, "weight": 1.08, "letterSpacing": 0.02},
    {"id": "neat_slant", "slug": "neat_slant", "zh": "工整右斜", "en": "Neat Slant", "tagZh": "整洁微斜 · 流畅", "tagEn": "Tidy rightward slant", "hc": 0.62, "penPx": 3.6, "slantDeg": 7, "weight": 0.96, "letterSpacing": 0.01},
    {"id": "neat_square", "slug": "neat_square", "zh": "工整楷正", "en": "Neat Square", "tagZh": "楷书结构 · 端正", "tagEn": "Regular structured script", "hc": 0.66, "penPx": 3.9, "slantDeg": 0, "weight": 1.02, "letterSpacing": 0.01},
    {"id": "round", "slug": "round", "zh": "圆润", "en": "Round", "tagZh": "圆体自然 · 亲和", "tagEn": "Natural rounded hand", "hc": 0.66, "penPx": 4.6, "slantDeg": 2, "weight": 1.15, "letterSpacing": 0.02},
    {"id": "tall", "slug": "tall", "zh": "瘦长", "en": "Tall", "tagZh": "修长挺拔 · 紧凑", "tagEn": "Tall · Condensed", "hc": 0.68, "penPx": 3.6, "slantDeg": 3, "weight": 0.95, "letterSpacing": -0.01},
    {"id": "wide", "slug": "wide", "zh": "扁宽", "en": "Wide", "tagZh": "横向舒展 · 稳重", "tagEn": "Wide · Grounded", "hc": 0.60, "penPx": 4.0, "slantDeg": 1, "weight": 1.05, "letterSpacing": 0.03},
    {"id": "upright", "slug": "upright", "zh": "方正", "en": "Upright", "tagZh": "端庄直立 · 理工笔记", "tagEn": "Upright · Crisp notes", "hc": 0.62, "penPx": 4.2, "slantDeg": 0, "weight": 1.05, "letterSpacing": 0.0},
    {"id": "slanted", "slug": "slanted", "zh": "右斜", "en": "Slanted", "tagZh": "快写右倾 · 动感", "tagEn": "Noticeable right slant", "hc": 0.64, "penPx": 3.8, "slantDeg": 10, "weight": 1.0, "letterSpacing": 0.0},
    {"id": "cursive", "slug": "cursive", "zh": "连笔", "en": "Cursive", "tagZh": "行书连笔 · 潇洒", "tagEn": "Flowing cursive joins", "hc": 0.66, "penPx": 3.8, "slantDeg": 8, "weight": 1.0, "letterSpacing": -0.02},
    {"id": "hurried", "slug": "hurried", "zh": "潦草", "en": "Hurried", "tagZh": "赶作业速写 · 随性", "tagEn": "Fast hurried homework", "hc": 0.70, "penPx": 4.0, "slantDeg": 9, "weight": 1.05, "letterSpacing": -0.02},
    {"id": "big", "slug": "big", "zh": "字大", "en": "Big", "tagZh": "大字豪放 · 占行宽", "tagEn": "Large bold sizing", "hc": 0.80, "penPx": 4.4, "slantDeg": 3, "weight": 1.12, "letterSpacing": 0.03},
    {"id": "small", "slug": "small", "zh": "字小", "en": "Small", "tagZh": "小字精致 · 信息量大", "tagEn": "Compact dense notes", "hc": 0.48, "penPx": 3.0, "slantDeg": 2, "weight": 0.88, "letterSpacing": 0.0},
]

PAPER_META: dict[str, dict[str, Any]] = {
    "ruled_cream": {"en": "Cream Ruled (2-Col iPad)", "category": "ruled", "pattern": "two_column"},
    "ruled_blue": {"en": "Blue Ruled w/ Margin", "category": "ruled", "pattern": "ruled"},
    "ruled_wide": {"en": "Wide Ruled (8.7 mm)", "category": "ruled", "pattern": "ruled"},
    "ruled_medium": {"en": "College Ruled (7.1 mm)", "category": "ruled", "pattern": "ruled", "aliases": ["ruled"]},
    "ruled_narrow": {"en": "Narrow Ruled (6.0 mm)", "category": "ruled", "pattern": "ruled"},
    "ruled_margin": {"en": "Spiral Ruled w/ Margin", "category": "ruled", "pattern": "ruled"},
    "ruled_gray_ipad": {"en": "Gray Ruled (iPad)", "category": "ruled", "pattern": "ruled"},
    "ruled_kraft": {"en": "Kraft Ruled", "category": "ruled", "pattern": "ruled"},
    "ruled_pastel_blue": {"en": "Pastel Blue Ruled", "category": "ruled", "pattern": "ruled"},
    "ruled_pastel_green": {"en": "Pastel Green Ruled", "category": "ruled", "pattern": "ruled"},
    "grid": {"en": "5 mm Grid (Green)", "category": "grid", "pattern": "grid"},
    "grid4": {"en": "4 mm Grid", "category": "grid", "pattern": "grid"},
    "grid5_blue": {"en": "5 mm Blue Grid", "category": "grid", "pattern": "grid", "aliases": ["grid5"]},
    "dots5": {"en": "5 mm Dot Grid", "category": "grid", "pattern": "dots", "aliases": ["dots"]},
    "graph_mm": {"en": "Millimeter Graph Paper", "category": "grid", "pattern": "graph"},
    "engineering": {"en": "Engineering Pad (Green)", "category": "grid", "pattern": "engineering"},
    "cornell": {"en": "Cornell Notes", "category": "school", "pattern": "cornell"},
    "legal_yellow": {"en": "Yellow Legal Pad", "category": "school", "pattern": "ruled"},
    "two_column": {"en": "Two-Column Ruled", "category": "school", "pattern": "two_column"},
    "answer_sheet": {"en": "Answer Sheet (Form)", "category": "school", "pattern": "answer_sheet"},
    "lab_report": {"en": "Lab Report Sheet", "category": "school", "pattern": "lab_report"},
    "exercise_book": {"en": "Homework Exercise Book", "category": "school", "pattern": "ruled"},
    "blank_white": {"en": "Blank White Paper", "category": "blank_dark", "pattern": "blank", "aliases": ["white"]},
    "blank": {"en": "Blank (Natural Hand Pitch)", "category": "blank_dark", "pattern": "blank"},
    "scratch": {"en": "Scratch Paper", "category": "blank_dark", "pattern": "blank"},
    "dark_ruled": {"en": "Dark Ruled (Screen Only)", "category": "blank_dark", "pattern": "ruled"},
    "dark_dots": {"en": "Dark Dots (Screen Only)", "category": "blank_dark", "pattern": "dots"},
}

PENS_CATALOG: list[dict[str, Any]] = [
    {"id": "gel", "zh": "中性笔", "en": "Gel Pen", "descZh": "均匀顺滑，轻柔收锋（默认）", "descEn": "Even width with gentle taper (default)"},
    {"id": "ballpoint", "zh": "圆珠笔", "en": "Ballpoint", "descZh": "略细，偶有轻微飞白与油墨反光", "descEn": "Thinner with occasional ink skip and sheen"},
    {"id": "fountain", "zh": "钢笔", "en": "Fountain Pen", "descZh": "40° 笔尖角度，笔画随方向粗细变化", "descEn": "Directional nib width variation (~40° angle)"},
    {"id": "pencil", "zh": "铅笔", "en": "Pencil", "descZh": "略粗偏浅，带纸面石墨颗粒感", "descEn": "Slightly wider, lighter graphite grain"},
]

INKS_CATALOG: list[dict[str, Any]] = [
    {"id": "black", "zh": "纯黑", "en": "Black", "rgb": [24, 24, 30], "hex": "#18181e"},
    {"id": "gel", "zh": "签字黑蓝", "en": "Gel Ink", "rgb": [22, 24, 40], "hex": "#161828"},
    {"id": "blue", "zh": "宝蓝", "en": "Blue", "rgb": [28, 52, 140], "hex": "#1c348c"},
    {"id": "darkblue", "zh": "蓝黑", "en": "Dark Blue", "rgb": [30, 44, 110], "hex": "#1e2c6e"},
    {"id": "red", "zh": "红笔", "en": "Red", "rgb": [176, 30, 36], "hex": "#b01e24"},
    {"id": "green", "zh": "墨绿", "en": "Green", "rgb": [20, 100, 60], "hex": "#14643c"},
    {"id": "graphite", "zh": "石墨灰", "en": "Graphite", "rgb": [72, 72, 78], "hex": "#48484e"},
]

LOOKS_CATALOG: list[dict[str, Any]] = [
    {"id": "pdf", "zh": "矢量 PDF", "en": "Vector PDF", "ext": "pdf", "physical": False},
    {"id": "ipad", "zh": "iPad 导出 PNG", "en": "iPad PNG", "ext": "png", "physical": False},
    {"id": "photo", "zh": "手机实拍", "en": "Phone Photo", "ext": "jpg", "physical": True},
    {"id": "scan", "zh": "平板扫描", "en": "Flatbed Scan", "ext": "jpg", "physical": True},
    {"id": "scanapp", "zh": "扫描全能王", "en": "Scan App", "ext": "jpg", "physical": True},
]

SCENE_OPTIONS: dict[str, list[dict[str, str]]] = {
    "desks": [
        {"id": "wood", "zh": "木纹书桌", "en": "Wood Desk"},
        {"id": "white_desk", "zh": "浅色书桌", "en": "White Desk"},
        {"id": "cloth", "zh": "桌布织物", "en": "Cloth"},
        {"id": "book", "zh": "课本封面", "en": "On a Book"},
        {"id": "stack", "zh": "叠放作业本", "en": "Paper Stack"},
    ],
    "stocks": [
        {"id": "print", "zh": "A4 打印纸", "en": "A4 Print"},
        {"id": "spiral", "zh": "活页线圈本", "en": "Spiral Notebook"},
        {"id": "exercise", "zh": "练习本", "en": "Exercise Book"},
        {"id": "notebook", "zh": "活页撕边纸", "en": "Notebook Sheet"},
        {"id": "scratch", "zh": "再生草稿纸", "en": "Scratch Paper"},
        {"id": "legal", "zh": "胶装便笺", "en": "Legal Pad"},
    ],
    "deforms": [
        {"id": "flat", "zh": "平整", "en": "Flat"},
        {"id": "curl", "zh": "自然微卷", "en": "Curl"},
        {"id": "crease", "zh": "中间折痕", "en": "Crease"},
        {"id": "wrinkle", "zh": "轻微褶皱", "en": "Wrinkle"},
        {"id": "corner", "zh": "页角翘起", "en": "Lifted Corner"},
    ],
    "lights": [
        {"id": "daylight", "zh": "自然日光", "en": "Daylight"},
        {"id": "lamp", "zh": "暖色台灯", "en": "Desk Lamp"},
        {"id": "shadow", "zh": "手持阴影", "en": "Hand/Phone Shadow"},
        {"id": "flash", "zh": "闪光灯反光", "en": "Flash Glare"},
    ],
    "scanModes": [
        {"id": "color", "zh": "彩色增强", "en": "Color"},
        {"id": "gray", "zh": "灰度清晰", "en": "Grayscale"},
        {"id": "bw", "zh": "黑白文档", "en": "Black & White"},
    ],
}


def _rgb_to_hex(rgb: tuple[int, int, int] | list[int] | None, fallback: str = "#fcfcf9") -> str:
    if not rgb or len(rgb) < 3:
        return fallback
    return "#{:02x}{:02x}{:02x}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


def list_preset_hands(config: StudioConfig) -> list[dict[str, Any]]:
    import holograph.env as h_env

    out: list[dict[str, Any]] = []
    for item in PRESET_HAND_CATALOG:
        slug = item["slug"]
        ready = h_env.profile_ready(str(config.data_root / "data" / "p3" / f"preset_{slug}"))
        out.append(
            {
                **item,
                "handKey": f"preset:{slug}",
                "labelZh": item["zh"],
                "labelEn": item["en"],
                "installed": bool(ready),
            }
        )
    return out


def list_papers() -> list[dict[str, Any]]:
    import holograph.env as h_env
    from p1.page import PAPERS

    out: list[dict[str, Any]] = []
    for pid, zh_desc, screen_only in h_env.papers():
        spec = PAPERS.get(pid, {})
        meta = PAPER_META.get(pid, {})
        col = spec.get("color", (252, 252, 250))
        rcol = spec.get("rule_color", (208, 210, 211))
        mcol = spec.get("margin_color")
        ink_col = spec.get("ink")
        out.append(
            {
                "id": pid,
                "zh": zh_desc or pid,
                "labelZh": zh_desc or pid,
                "en": meta.get("en", pid.replace("_", " ").title()),
                "category": meta.get("category", "ruled"),
                "pattern": meta.get("pattern", "ruled"),
                "bgHex": _rgb_to_hex(col, "#fcfcfa"),
                "ruleHex": _rgb_to_hex(rcol, "#d0d2d3"),
                "marginHex": _rgb_to_hex(mcol) if mcol else None,
                "defaultInkHex": _rgb_to_hex(ink_col) if ink_col else None,
                "colorRgb": [int(c) for c in col[:3]],
                "ruleColorRgb": [int(c) for c in rcol[:3]],
                "defaultInkRgb": [int(c) for c in ink_col[:3]] if ink_col else None,
                "screenOnly": bool(screen_only),
                "defaultStock": spec.get("stock", "print"),
                "hasFormFields": bool(spec.get("fields")),
                "aliases": meta.get("aliases", []),
            }
        )
    return out


CONTINUUM_MECHANICS_TEMPLATE = r"""# 连续介质力学 作业 3（应力张量与 Cauchy 运动方程）

1. 已知某连续体一点处的 Cauchy 应力张量（单位：$\mathrm{MPa}$）为

$$
\boldsymbol{\sigma} = \begin{pmatrix} 20 & 10 & 0 \\ 10 & 20 & 0 \\ 0 & 0 & -10 \end{pmatrix}
$$

求该点的主应力 $\sigma_1, \sigma_2, \sigma_3$、最大切应力 $\tau_{\max}$ 及第一、第二应力不变量 $I_1, I_2$。

解：由特征方程 $\det(\boldsymbol{\sigma} - \sigma \mathbf{I}) = 0$，得

\begin{align*}
\left[(20 - \sigma)^2 - 10^2\right](-10 - \sigma) &= 0, \\
(\sigma - 30)(\sigma - 10)(\sigma + 10) &= 0.
\end{align*}

故主应力按降序排列为 $\sigma_1 = 30\,\mathrm{MPa}$，$\sigma_2 = 10\,\mathrm{MPa}$，$\sigma_3 = -10\,\mathrm{MPa}$。

最大切应力与应力不变量为：

- $\tau_{\max} = \dfrac{\sigma_1 - \sigma_3}{2} = \dfrac{30 - (-10)}{2} = 20\,\mathrm{MPa}$
- $I_1 = \operatorname{tr}\boldsymbol{\sigma} = 30 + 10 - 10 = 30\,\mathrm{MPa}$
- $I_2 = \sigma_1\sigma_2 + \sigma_2\sigma_3 + \sigma_3\sigma_1 = 300 - 100 - 300 = -100\,\mathrm{MPa}^2$

2. 画出平面应力单元体受力示意，并写出 Cauchy 第一运动方程（指标记法）。

```tikz
\begin{tikzpicture}[scale=1.2, >=Stealth]
  \draw[thick] (0,0) rectangle (2.2,2.2);
  \draw[->, thick] (2.2,1.1) -- (3.3,1.1) node[right] {$\sigma_{xx}$};
  \draw[->, thick] (0,1.1) -- (-1.1,1.1) node[left] {$\sigma_{xx}$};
  \draw[->, thick] (1.1,2.2) -- (1.1,3.3) node[above] {$\sigma_{yy}$};
  \draw[->, thick] (1.1,0) -- (1.1,-1.1) node[below] {$\sigma_{yy}$};
  \draw[->, thick] (2.35,0.4) -- (2.35,1.8) node[above right] {$\tau_{xy}$};
  \draw[->, thick] (0.4,2.35) -- (1.8,2.35) node[above] {$\tau_{yx}$};
\end{tikzpicture}
```

解：由动量守恒定律，在无体力偶情形下（$\sigma_{ij} = \sigma_{ji}$），Cauchy 运动方程为

$$
\frac{\partial \sigma_{ij}}{\partial x_j} + \rho b_i = \rho \frac{D v_i}{Dt} = \rho \left(\frac{\partial v_i}{\partial t} + v_j \frac{\partial v_i}{\partial x_j}\right). \qquad \square
$$
"""


def list_templates(config: StudioConfig) -> list[dict[str, Any]]:
    """Return built-in course templates from vendor/holograph plus Continuum Mechanics."""
    templates: list[dict[str, Any]] = [
        {
            "id": "continuum_mechanics_zh",
            "title": "连续介质力学 · 应力张量与 Cauchy 方程",
            "titleZh": "连续介质力学 · 应力张量与 Cauchy 方程",
            "titleEn": "Continuum Mechanics · Stress Tensor & Cauchy Eq.",
            "category": "mechanics",
            "format": "markdown",
            "language": "zh",
            "hasFigures": True,
            "recommendedPaper": "ruled_cream",
            "recommendedHand": "preset:neat",
            "content": CONTINUUM_MECHANICS_TEMPLATE,
        }
    ]

    curated = [
        ("tests/courses/prob_zh.md", "prob_zh", "概率论与数理统计 · 作业 4", "Probability & Statistics HW 4", "math", "zh", False),
        ("tests/courses/mechanics_zh.md", "mechanics_zh", "理论力学 · 拉格朗日与哈密顿", "Analytical Mechanics", "mechanics", "zh", False),
        ("tests/courses/linalg_zh.md", "linalg_zh", "线性代数 · 特征值与条件数", "Linear Algebra · Eigenvalues", "math", "zh", False),
        ("tests/figures/physics_zh.md", "physics_fig_zh", "大学物理 · 受力分析与 RC 电路图 (TikZ)", "Physics · Force Diagram & Circuit (TikZ)", "physics", "zh", True),
        ("tests/courses/circuits_zh.md", "circuits_zh", "电路分析 · 戴维南与相量法", "Circuits Analysis", "engineering", "zh", False),
        ("tests/courses/chem_zh.md", "chem_zh", "无机与物理化学 · 反应平衡", "Chemistry · Equilibrium", "chemistry", "zh", False),
        ("tests/courses/calculus_en.md", "calculus_en", "微积分 (English) · 积分与级数", "Calculus (EN) · Integrals & Series", "math", "en", False),
        ("tests/courses/quantum_en.md", "quantum_en", "量子力学 (English) · 算符与波函数", "Quantum Mechanics (EN)", "physics", "en", False),
        ("tests/courses/linalg_proof.tex", "linalg_proof_tex", "线性代数证明 (.tex 原生文档)", "Linear Algebra Proof (.tex)", "math", "en", False),
        ("tests/figures/showcase_zh.md", "figures_showcase_zh", "科学绘图全集 · TikZ / 电路 / 3D / 化学", "Figures Showcase · TikZ/Circuit/3D/Chem", "figures", "zh", True),
    ]

    for rel, tid, zh_title, en_title, cat, lang, has_fig in curated:
        p = config.vendor_dir / rel
        if p.is_file():
            try:
                content = p.read_text(encoding="utf-8")
                fmt = "latex" if p.suffix.lower() == ".tex" else "markdown"
                templates.append(
                    {
                        "id": tid,
                        "title": zh_title,
                        "titleZh": zh_title,
                        "titleEn": en_title,
                        "category": cat,
                        "format": fmt,
                        "language": lang,
                        "hasFigures": has_fig,
                        "recommendedPaper": "grid5_blue" if has_fig else "ruled_cream",
                        "recommendedHand": "preset:neat",
                        "sourceFile": rel,
                        "content": content,
                    }
                )
            except OSError:
                pass
    return templates


def get_licenses_info(config: StudioConfig) -> dict[str, Any]:
    """Return structured open-source & data license disclosures derived from upstream files."""
    def _read_opt(rel: str) -> str:
        p = config.vendor_dir / rel
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""

    return {
        "components": [
            {
                "name": "Holograph Core Engine",
                "license": "MIT",
                "scope": "Upstream Python engine code (Feynman724/holograph)",
                "url": "https://github.com/Feynman724/holograph",
                "noteZh": "核心代码采用 MIT 许可；保留原作者 Feynman Sun 版权声明。",
                "noteEn": "Core code under MIT License; © 2026 Feynman Sun.",
            },
            {
                "name": "Preset Hands & MathWriting Symbols (data-v1)",
                "license": "CC BY-NC-SA 4.0",
                "scope": "holograph-data-v1.tar.gz (~211 MB, 15 preset hands + math symbols)",
                "url": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
                "noteZh": "仅限非商业使用，需署名“Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)”，不包含任何 CASIA 原始数据。",
                "noteEn": "Non-commercial use only with attribution; contains zero CASIA raw data.",
            },
            {
                "name": "Character Recognisers (models-v1, Optional GPU Pack)",
                "license": "Non-Commercial Research Use Only",
                "scope": "holograph-models-v1.tar.gz (recog.pt, recog_eval.pt)",
                "url": "https://github.com/Feynman724/holograph/blob/main/DATA_LICENSE.md",
                "noteZh": "在 CASIA-OLHWDB 上训练，仅限非商业研究与个人建档，不随基础安装包预装。",
                "noteEn": "Trained on CASIA-OLHWDB; optional user-downloaded ML pack only.",
            },
            {
                "name": "SDT Handwriting Generator (Optional GPU Pack)",
                "license": "MIT (Code) / Upstream Terms (Weights)",
                "scope": "External code & checkpoints from dailenson/SDT",
                "url": "https://github.com/dailenson/SDT",
                "noteZh": "由用户按需获取，不随 Holograph 再分发。",
                "noteEn": "Fetched separately by user; not redistributed with Holograph.",
            },
            {
                "name": "PyMuPDF (fitz)",
                "license": "AGPL-3.0 (or Artifex Commercial)",
                "scope": "PDF reading & vector stroke PDF export",
                "url": "https://github.com/pymupdf/PyMuPDF",
                "noteZh": "注意：随应用打包分发 PyMuPDF 时，组合分发作品受 AGPL-3.0 条款约束（需提供对应源码或取得商业授权）。",
                "noteEn": "Bundling PyMuPDF triggers AGPL-3.0 obligations for the combined distributed work unless commercially licensed.",
            },
            {
                "name": "Pandoc (via pypandoc_binary)",
                "license": "GPL-2.0-or-later",
                "scope": "Markdown / LaTeX AST parsing subprocess",
                "url": "https://pandoc.org",
                "noteZh": "通过独立子进程调用，可设置 FN_PANDOC 替换为系统 pandoc。",
                "noteEn": "Invoked out-of-process; overridable via FN_PANDOC.",
            },
            {
                "name": "TinyTeX / XeLaTeX, STIX Two & Fandol Fonts",
                "license": "LPPL-1.3c / SIL OFL 1.1 / GPL-3.0+Font Exception",
                "scope": "Bundled minimal XeLaTeX engine & OpenType math/CJK fonts",
                "url": "https://yihui.org/tinytex/",
                "noteZh": "内置隔离版 TinyTeX 与 STIX Two / Fandol 字体，不干扰系统 TeX 环境。",
                "noteEn": "Isolated bundled TinyTeX with STIX Two (OFL 1.1) and Fandol fonts.",
            },
            {
                "name": "NumPy, SciPy, Pillow, OpenCV, Matplotlib, fontTools, FastAPI, Uvicorn",
                "license": "BSD / MIT / Apache-2.0",
                "scope": "Core scientific rendering & local sidecar runtime",
                "url": "https://github.com/Feynman724/holograph/blob/main/NOTICE.md",
                "noteZh": "均保留各自开源许可声明。",
                "noteEn": "Retained under respective permissive licenses.",
            },
        ],
        "citationBibtex": (
            "@software{holograph2026,\n"
            "  title  = {Holograph: LaTeX solutions, handwritten},\n"
            "  author = {Sun, Feynman},\n"
            "  year   = {2026},\n"
            "  url    = {https://github.com/Feynman724/holograph}\n"
            "}"
        ),
        "rawTexts": {
            "LICENSE": _read_opt("LICENSE"),
            "DATA_LICENSE.md": _read_opt("DATA_LICENSE.md"),
            "NOTICE.md": _read_opt("NOTICE.md"),
        },
    }
