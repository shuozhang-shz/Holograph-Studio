# Holograph Studio — Legal Notices & Attribution

Holograph Studio is a cross-platform desktop application built on top of [`Feynman724/holograph`](https://github.com/Feynman724/holograph).

## 1. Source Code Licenses
- **Holograph Studio** (`frontend/`, `backend/`, `src-tauri/`, `scripts/`): **MIT License** (see [`LICENSE`](LICENSE)).
- **Upstream Holograph Core** (`vendor/holograph/`): **MIT License**, Copyright (c) 2026 Feynman Sun (see [`vendor/holograph/LICENSE`](vendor/holograph/LICENSE)).

## 2. Bundled Runtime & Copyleft Compliance
Pre-built zero-install installers (Windows NSIS `.exe` and macOS `.dmg`) bundle:
- **PyMuPDF (`fitz`)**: **GNU AGPL-3.0** (or commercial license from Artifex Software). Distributing the combined desktop installer with PyMuPDF subjects the combined distribution to **AGPL-3.0**; complete corresponding source code is published in this repository.
- **Pandoc** (via `pypandoc_binary`): **GNU GPL-2.0-or-later** (`pypandoc` wrapper: MIT).
- **TinyTeX / TeX Live**, **STIX Two Fonts** (**SIL OFL 1.1**), **Fandol Fonts** (**GPL-3.0 with Font Exception**).
- **python-build-standalone** (**PSF-2.0** + Apache-2.0 OpenSSL, zlib, libffi), **NumPy/SciPy/Matplotlib** (BSD-3), **OpenCV** (Apache-2.0), **Pillow** (MIT-CMU), **fontTools/FastAPI/Uvicorn/Tauri 2** (MIT/Apache-2.0/BSD-3).

See [`scripts/THIRD_PARTY_LICENSES.md`](scripts/THIRD_PARTY_LICENSES.md) for the full bundled third-party notice table.

## 3. Dataset & Model Licenses (Not Committed to Git)
- **Preset Handwriting Pack (`holograph-data-v1.tar.gz`)**: **CC BY-NC-SA 4.0** (contains Google MathWriting strokes; **non-commercial use only**, ShareAlike, attribution: *"Holograph, using MathWriting (Google, CC BY-NC-SA 4.0)"*). Contains **zero CASIA-OLHWDB data**. Downloaded automatically with SHA-256 verification on first launch (see [`vendor/holograph/DATA_LICENSE.md`](vendor/holograph/DATA_LICENSE.md)).
- **Personal Hand Recognisers (`holograph-models-v1.tar.gz`)**: Trained on CASIA-OLHWDB — **non-commercial research use only**. Optional on-demand download inside Settings.
- **SDT (`dailenson/SDT`)**: Code **MIT**; checkpoints are obtained separately from upstream by the user and are not redistributed by Holograph Studio.
