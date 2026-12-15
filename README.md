# GT Intel Studio

Autonomous automotive engineering documentary production platform for the **GT Intel Factory Archive**.

> Independent technical documentary platform compatible with the `jw8289/porsche-gt-intel` model taxonomy. Not an official Porsche publication or endorsed by Dr. Ing. h.c. F. Porsche AG.

## Core Capabilities

- **End-to-End Automation:** Source discovery -> asset deduplication & provenance -> source-grounded fact extraction -> British-English scripting -> timed storyboard -> local Kokoro neural narration -> deterministic motion graphics -> 4K/1080p/720p FFmpeg rendering -> adversarial QA.
- **Zero Additional Expenditure Default:** Operates 100% locally at £0.00 API/generative video spend using manufacturer press archives, Kokoro ONNX TTS, SVG/Canvas/Three.js graphics, and FFmpeg.
- **Strict Factual Grounding:** Every spoken paragraph and on-screen statistic links to a verified manufacturer document, page/section, model year, and transmission variant.
- **Scene-Level Caching & Crash Recovery:** SQLite state machine checkpoints every stage; editing one scene regenerates only the affected scene segment.
- **Windows & Linux Compatible:** Pure Python 3.12 + Node.js 22 + FFmpeg local execution with automatic NVENC/QSV/AMF GPU detection and CPU fallback.

## Quick Start (Linux & Windows)

### Prerequisites
- Python 3.11+ (`python3`)
- Node.js 20+ (`node`, `npm`)
- FFmpeg & FFprobe on `PATH`
- Poppler (`pdfimages`, `pdftotext`) for embedded PDF technical illustration extraction

### Setup
```bash
# 1. Install Python dependencies
pip install -r backend/requirements.txt

# 2. Download local Kokoro ONNX British English TTS weights (Apache-2.0, ~350 MB)
python backend/scripts/setup_models.py

# 3. Install dashboard & compositor dependencies
cd frontend && npm install && cd ..
```

### Windows Setup
See [docs/WINDOWS_SETUP.md](docs/WINDOWS_SETUP.md) or run:
```powershell
powershell -ExecutionPolicy Bypass -File scripts/windows_setup.ps1
```

### CLI Documentary Generation
```bash
python -m backend.cli produce --variant 982-718-cayman-gt4 --year 2019 --transmission manual_6
```

### Launch Production Dashboard
```bash
# Terminal 1: FastAPI backend (localhost:8718)
uvicorn backend.api.app:app --host 127.0.0.1 --port 8718

# Terminal 2: Next.js dashboard (localhost:3000)
cd frontend && npm run dev
```

## Documentation
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [SOURCE_POLICY.md](SOURCE_POLICY.md)
- [QA_POLICY.md](QA_POLICY.md)
- [COST_POLICY.md](COST_POLICY.md)
- [LICENSE_REGISTER.md](LICENSE_REGISTER.md)
- [ROADMAP.md](ROADMAP.md)
- [PROGRESS.md](PROGRESS.md)
