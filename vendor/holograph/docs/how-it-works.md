# How it works

Holograph separates **where** things go from **what** they look like. TeX decides where; pen trajectories decide what; a layer measured on real handwritten pages decides how a person bends the first towards the second.

## 1. Layout from real TeX

- Markdown or `.tex` is read by pandoc into blocks: headings, paragraphs, displayed formulas, lists, tables, code, figures, images.
- Every formula is typeset by **XeLaTeX** (`p6/texmath.py`); the PDF it produces is read back glyph by glyph with each glyph's box. Results are cached in `data/p6/texmath_cache.pkl`.
- Text is wrapped by the real width of the written line: a line is written, measured, and taken back one word if the ink crosses the margin. A formula too wide for a line is cut between statements (`\qquad`, `\Rightarrow`) first, then before a later `=`, the way people continue on the next line.
- On ruled paper each row sits on a ruling; a row with a deep fraction makes the next row clear its actual ink.

## 2. Glyphs from pen trajectories

| Glyphs | Source |
|---|---|
| Chinese characters | [SDT](https://github.com/dailenson/SDT) (CVPR 2023), conditioned on 15 style references; 3,500 common characters pre-generated per preset, several drafts each, kept only when a recogniser reads them; others generated on demand (GPU) |
| Letters and digits | SDT's English model in the same style, recogniser-guarded warps for more drafts |
| Math symbols | real handwritten strokes from [MathWriting](https://arxiv.org/abs/2404.10690): 453 symbols across 14 fields have a handwritten source; a few are composed from the pool's own strokes |
| Figures | TikZ / pgfplots / circuitikz / chemfig drawings redrawn as freehand strokes |

Every occurrence of a character takes a new draft, so a page never repeats a glyph exactly. Glyphs are placed into TeX's boxes; a numerator or denominator written wider than its bar is drawn narrower to stay under it.

## 3. The hand's habits

A **page-style layer** (`p2`, `p3/calibrate.py`) moves glyphs the way a person does: character size and baseline drift, gaps, row tilt and where rows start, fraction parts off-centre, script sizes and raises. Its targets are measured on real handwritten pages (for a preset: on its source writers' text lines, blended). `--messy` scales these irregularities from tidy (0) to hurried (3).

This is checked with discriminators trained to tell generated pages from real handwriting: they land near chance (AUC 0.45–0.56, where 0.5 means they cannot tell), while legibility is checked with independent recognisers.

## 4. Ink, paper, camera

- A **pen model** gives every stroke its width and darkness profile: gel (even, gentle taper), ballpoint (thinner, skips a little), fountain (width follows the nib angle), pencil (lighter, grainy).
- **26 paper templates** (ruled, grid, dots, Cornell, engineering, answer sheet, lab report, dark …).
- **Looks**: an iPad-style PNG, a vector PDF of the same strokes, or a photograph (paper stock, curl / crease / folded corner, light and shadow, desk), a scan-app capture (colour, grey, black and white) or a flatbed scan.

## Code map

| Path | What |
|---|---|
| `holograph/` | the command line: `render`, `hands`, `papers`, `profile`, `sheet`, `download` |
| `p3/write.py` | writes a whole document: blocks, line breaking, pages, looks |
| `p1/formula.py` | handwriting into TeX's glyph boxes; fractions, roots, scripts |
| `p2/` | the two layers: glyph sources, page style, the page writer |
| `p3/` | a person's hand: profiles from homework PDFs and sheets, calibration, the messiness knob |
| `p6/` | real LaTeX: pandoc reading, XeLaTeX layout |
| `p7/`, `p8/` | symbol coverage; figures drawn by hand |
| `p9/` | papers, pens, photos and scans, vector PDF |
| `p10/`, `p11/` | how the preset hands were built; the glyph sheets and their readers |
| `bench/` | features and models shared with the research benchmarks |
