# Windows Installation & Operating Guide — GT Intel Studio

## 1. Prerequisites

1. **Python 3.12** (`winget install Python.Python.3.12`)
2. **Node.js 22 LTS** (`winget install OpenJS.NodeJS.LTS`)
3. **FFmpeg & FFprobe** (`winget install Gyan.FFmpeg`) — ensure `ffmpeg.exe` and `ffprobe.exe` are on `PATH`
4. **Poppler for Windows** (`winget install oschwartz10612.Poppler` or add `poppler\Library\bin` to `PATH`) for `pdfimages.exe`
5. *(Optional)* NVIDIA / Intel Quick Sync / AMD drivers — GT Intel Studio probes hardware encoders (`h264_nvenc`, `h264_qsv`, `h264_amf`) automatically and falls back cleanly to CPU `libx264`.

## 2. Fresh Installation

```powershell
git clone https://github.com/jw8289/GT-Intel-Studio.git
cd GT-Intel-Studio
powershell -ExecutionPolicy Bypass -File scripts\windows_setup.ps1
```

## 3. Running GT Intel Studio

### Via Production Dashboard
```bat
scripts\run_studio.bat
```
Then open `http://127.0.0.1:3000` in your browser, select **Porsche 718 Cayman GT4 (982)**, and click **GENERATE DOCUMENTARY**.

### Via Command Line
```powershell
.\.venv\Scripts\Activate.ps1
python -m backend.cli produce --variant 982-718-cayman-gt4 --year 2019 --transmission manual_6 --resolution 4k
```

## 4. Crash & Restart Recovery

If Windows restarts mid-production, relaunch the dashboard or run:
```powershell
python -m backend.cli resume <job_id>
```
Completed stages, cached sentences, and cached rendered scene segments resume cleanly from SQLite checkpoints without re-rendering prior work.
