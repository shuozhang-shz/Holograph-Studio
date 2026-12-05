# Third-party notices

Holograph's own code is under the [MIT licence](LICENSE). It uses, but does not include, the software and data below; each keeps its own licence.

## Python dependencies (installed by pip)

| Package | Licence | Note |
|---|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | **AGPL-3.0** (or Artifex commercial) | reads XeLaTeX's PDFs and homework PDFs, writes vector PDFs. If you distribute Holograph together with PyMuPDF, or run it as a network service, the AGPL applies to that combined work. |
| [pypandoc_binary](https://github.com/JessicaTegner/pypandoc) | MIT; bundles **pandoc** (GPL-2.0-or-later) | reads Markdown and `.tex`. You may use a pandoc you installed yourself (`FN_PANDOC`). |
| NumPy, SciPy | BSD-3-Clause | |
| Pillow | MIT-CMU | |
| OpenCV (opencv-python-headless) | Apache-2.0 | |
| Matplotlib | Matplotlib licence (BSD-style) | |
| fontTools | MIT | |
| tqdm | MPL-2.0 and MIT | |
| PyTorch and the `[gpu]` extras | BSD-style / MIT / Apache-2.0 | only for building your own hand |

## Software used at run time, not distributed

- **XeLaTeX** and LaTeX packages (TeX Live / MacTeX; LPPL and others): installed by you.
- **[SDT](https://github.com/dailenson/SDT)** (MIT, © 2023 Gang Dai): the handwriting generator. Its code and checkpoints are loaded from `third_party/sdt` (or `FN_SDT`) and are not in this repository; `p2/generate.py` follows SDT's own inference code to load and sample its models.

## Data

See [DATA_LICENSE.md](DATA_LICENSE.md): MathWriting (CC BY-NC-SA 4.0), CASIA-OLHWDB (research use; not redistributed), Make Me a Hanzi (stroke data, used only to render style references; not redistributed).

## Fonts

Fonts are not included. Research scripts and the README comparison image used [LXGW WenKai](https://github.com/lxgw/LxgwWenKai) and [Xiaolai](https://github.com/lxgw/kose-font) (both SIL OFL 1.1); the pipeline animation's printed glyphs use STIX Two (SIL OFL 1.1).
