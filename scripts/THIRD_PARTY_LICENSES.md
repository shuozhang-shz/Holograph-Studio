# Holograph Studio — Third-Party Licenses & Data Attribution

Holograph Studio bundles and integrates open-source software and datasets. Each component remains subject to its own license terms below.

## Core Engine
- **Holograph** (`https://github.com/Feynman724/holograph`) — **MIT License**, Copyright (c) 2026 Feynman Sun.

## Bundled Runtime Components
- **PyMuPDF (`fitz`)** (`https://github.com/pymupdf/PyMuPDF`) — **GNU AGPL-3.0** (or commercial license from Artifex Software). Distributing Holograph Studio together with PyMuPDF subjects the combined desktop distribution to the terms of AGPL-3.0; complete corresponding source code is provided alongside the release.
- **Pandoc** (via `pypandoc_binary`, `https://pandoc.org`) — **GNU GPL-2.0-or-later** (`pypandoc` wrapper: MIT).
- **Python (`python-build-standalone`)** (`https://github.com/astral-sh/python-build-standalone`) — **PSF-2.0**, with bundled C libraries under Apache-2.0 (OpenSSL), zlib, and MIT (libffi).
- **NumPy & SciPy** — **BSD-3-Clause**.
- **OpenCV (`opencv-python-headless`)** — **Apache-2.0**.
- **Pillow** — **MIT-CMU**.
- **Matplotlib** — **Matplotlib License (BSD-style)**.
- **fontTools** — **MIT**.
- **tqdm** — **MPL-2.0 / MIT**.
- **FastAPI, Uvicorn, Pydantic** — **MIT / BSD-3-Clause**.
- **Tauri 2 & Rust crates** — **MIT / Apache-2.0**.
- **TinyTeX / TeX Live** (`https://github.com/rstudio/tinytex-releases`) — **LPPL-1.3c**, **GPL**, **MIT**, and **BSD** (per TeX package).
- **STIX Two Fonts (`stix2-otf`)** — **SIL Open Font License 1.1**.
- **Fandol Fonts (`fandol`)** — **GNU GPL-3.0 with Font Exception**.

## Preset Handwriting Data Pack (Downloaded on First Run or Optional Full Bundle)
- **`holograph-data-v1.tar.gz`** — **Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)**.
  - Attribution: **"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"**.
  - Contains no CASIA-OLHWDB strokes or images. Non-commercial use only; adaptations (including handwritten pages generated with these presets) must retain attribution and ShareAlike terms.

## Optional Personal Handwriting ML / CUDA Extension Pack (On-Demand Only)
- **`holograph-models-v1.tar.gz`** (`runs/b2/recog.pt`, `recog_eval.pt`) — Trained on CASIA-OLHWDB; **non-commercial research use only**.
- **SDT** (`https://github.com/dailenson/SDT`) — Code under **MIT License** (Copyright (c) 2023 Gang Dai); checkpoints are obtained separately by the user from upstream and are not redistributed by Holograph Studio.
- **PyTorch & TorchVision** — **BSD-3-Clause**.
