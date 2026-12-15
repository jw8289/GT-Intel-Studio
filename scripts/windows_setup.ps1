# GT Intel Studio — Windows 11/10 Setup & Verification Script
$ErrorActionPreference = "Stop"

Write-Host "=== GT Intel Studio — Windows Environment Setup ===" -ForegroundColor Cyan

# 1. Verify Python, Node.js, and FFmpeg
foreach ($cmd in @("python", "node", "npm", "ffmpeg", "ffprobe")) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        Write-Error "Missing prerequisite '$cmd'. Please install it and add it to PATH (see docs\WINDOWS_SETUP.md)."
    }
}

# 2. Create virtual environment and install Python dependencies
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt

# 3. Download local Kokoro ONNX British English TTS weights (~338 MB)
python backend\scripts\setup_models.py

# 4. Install frontend dependencies
Push-Location frontend
npm install
Pop-Location

# 5. Initialise SQLite database
python -c "from backend.core.db import init_db; print('DB initialised:', init_db())"

Write-Host "Setup complete. Launch studio with: scripts\run_studio.bat" -ForegroundColor Green
