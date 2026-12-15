# License Register — GT Intel Studio

This register documents third-party software, models, fonts, and media licences evaluated and used by GT Intel Studio.

## 1. Software & Runtime Components

| Component | Role | Licence | Commercial / Local Notes |
|---|---|---|---|
| Python 3.12 | Backend orchestration & agents | PSF License | Permissive, Windows & Linux |
| FastAPI / Uvicorn | Local production API server | MIT | Permissive |
| SQLite 3 | Persistent state & knowledge base | Public Domain | Zero-config embedded DB |
| Next.js / React | Production dashboard UI | MIT | Permissive |
| Tailwind CSS | Dashboard design system | MIT | Permissive |
| FFmpeg / FFprobe | Media processing, encoding, QA | LGPL / GPLv2+ (system binary) | Local CLI invocation; no proprietary codecs required |
| PyMuPDF (`fitz`) / Poppler (`pdfimages`) | PDF text & embedded image extraction | AGPL-3.0 / GPL-2.0 | Local CLI/internal studio tool; note AGPL applies if distributed as SaaS |
| `kokoro-onnx` + Kokoro-82M weights | Local British English neural TTS | Apache-2.0 | Free local inference, commercially permissive |
| `espeak-ng` | Phonemiser / fallback TTS | GPL-3.0+ | Local CLI / library |
| Playwright | Automated browser & dashboard E2E QA | Apache-2.0 | Permissive |
| Three.js | Interactive/deterministic 3D visualisations | MIT | Permissive |
| Matplotlib / NumPy / Pillow | Deterministic technical charts & image processing | PSF / BSD / HPND | Permissive |

## 2. Video Composition Engine Licensing Evaluation (Remotion vs Open-Source Compositor)

- **Remotion (`remotion`):** Evaluated as requested. Remotion uses the **Remotion License** (source-available, free for individuals and companies with ≤ 3 employees; requires a paid Remotion Company License starting at \$100/month for larger organisations).
- **GT Intel Studio Decision:** To preserve **£0 licensing cost** across all team sizes and Windows/Linux local workstations, GT Intel Studio implements a **dual-capable deterministic compositor**:
  1. **Default Open-Source Compositor (MIT/Apache-2.0/GPL):** Uses headless Chromium (via Playwright) + React/SVG/Three.js motion-graphics templates + FFmpeg 6.x scene composition and hardware-accelerated encoding. Zero seat fees or employee caps.
  2. **Optional Remotion Project Export (`composer/remotion/`):** Generates Remotion-compatible TSX composition descriptors for teams eligible under Remotion's free tier or holding a Company License, disabled by default (`VIDEO_ENGINE=ffmpeg_chromium`).

## 3. Fonts & Typography

- **Inter / Liberation Sans / DejaVu Sans / Barlow Condensed:** Open Font License (SIL OFL 1.1) or Liberation/DejaVu open-source licences — legally licensed for embedded video titles, callouts, and UI without royalty fees.

## 4. Manufacturer & Media Attribution

- **Porsche Press Material:** Photography, technical illustrations, PDF press kits, and press releases sourced from `newsroom.porsche.com`, `christophorus.porsche.com`, and `press.porsche.co.uk`. Used under owner-confirmed press-archive permission with explicit attribution (`© Dr. Ing. h.c. F. Porsche AG` / `Porsche Cars Great Britain`) recorded per asset in `asset-manifest.json` and `credits.txt`.
- **Audio / Music:** No unlicensed third-party music is bundled. Background score slots use either procedurally synthesised minimal harmonic ambient beds generated locally (public domain / zero-copyright) or owner-supplied royalty-free tracks with verified licence metadata.
