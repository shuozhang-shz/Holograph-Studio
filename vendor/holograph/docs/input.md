# What you can write · 输入怎么写

Write the solution in **Markdown with LaTeX math** (what Typora, Obsidian, Notion or an AI assistant give you), or hand in a **`.tex`** file (a whole document or just the body). Both are read by pandoc into the same structure, and every formula is typeset by XeLaTeX, so they come out the same.

作业解答用 **Markdown + LaTeX 公式** 写，也可以直接给 **`.tex`**（整份文档或只有正文都行）。两种都先由 pandoc 读成同一份结构，公式都由 XeLaTeX 排版，写出来一样。

```bash
holograph render hw.md  --hand preset:neat --out out/hw
holograph render hw.tex --hand preset:neat --out out/hw
```

| Content · 内容 | How to write it · 写法 | How it comes out · 手写出来 |
|---|---|---|
| Headings · 标题 | `# Homework 3`, `## Problem 1` | a little larger; a hand-drawn rule under the first level |
| Paragraphs · 段落 | inline math with `$...$` or `\(...\)` | wrapped by the real written width, paged automatically |
| Displayed formulas · 行间公式 | `$$...$$` or `\[...\]` | indented; a long one breaks between statements (`\qquad`, `\Rightarrow`), else before `=` |
| Derivations · 多行推导 | `\begin{align*} ... \end{align*}`, or `aligned` inside `$$` | row by row, continued `=` roughly aligned |
| Cases, matrices, determinants · 分段函数、矩阵 | `cases`, `pmatrix`, `bmatrix`, `vmatrix`, `array` | brackets and bars drawn by hand |
| Chemistry · 化学式 | `$\ce{2H2 + O2 -> 2H2O}$` (mhchem) | subscripts, arrows, equilibrium arrows |
| Units · 单位 | `$2\,\mathrm{k\Omega}$`, `\SI{5}{\micro\farad}` (siunitx) | |
| Physics macros · 物理宏 | `\dv`, `\pdv`, `\abs`, `\norm`, `\bra`, `\ket` (physics) | |
| Text in math · 公式里的文字 | `\text{otherwise}`, `\text{其他}` | in the same hand |
| Numbered parts · 编号小题 | `1.`, `(a)`, nested | hanging indent, numbers lined up |
| Lists · 列表 | `- item` | a short hand-drawn dash |
| Tables · 表格 | `\| a \| b \|`, math allowed in cells | ruled by hand |
| Code, pseudo-code · 代码 | fenced code blocks | line by line, indentation kept |
| End of proof · 证毕 | `$\square$` | stays with the last word |
| Figures · 图 | TikZ, pgfplots, circuitikz, chemfig | redrawn freehand (`--figure-style ruler` for ruled lines); labels in the same hand |
| Images · 插图 | `![caption](plot.png)` | pasted on the page, caption written by hand (on a photo of paper: "see attached figure") |
| Macros · 自定义宏 | `\newcommand{\R}{\mathbb{R}}` in the text | expanded by pandoc |
| Extra packages · 额外宏包 | YAML front matter: `header-includes: \usepackage{...}` | passed to the formula typesetting |

With a `.tex` file, `\usepackage` lines in the preamble are passed on (except font and page-setup packages); `\section`, `enumerate`, `itemize`, `tabular`, `proof` and `theorem` are understood.

Not supported yet · 还不支持: merged table cells; figures other than the packages above.

Twenty example homeworks, each as `.md` and `.tex`, are in [`tests/courses/`](../tests/courses); three with figures and images are in [`tests/figures/`](../tests/figures).
