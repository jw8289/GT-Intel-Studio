@echo off
title GT Intel Studio — Local Production Platform
echo Starting GT Intel Studio API (http://127.0.0.1:8718)...
start "GT Intel Studio API" cmd /k ".venv\Scripts\activate && uvicorn backend.api.app:app --host 127.0.0.1 --port 8718"
echo Starting GT Intel Studio Dashboard (http://127.0.0.1:3000)...
cd frontend
start "GT Intel Studio Dashboard" cmd /k "npm run dev -- --hostname 127.0.0.1 --port 3000"
echo Both services started on localhost. Open http://127.0.0.1:3000 in your browser.
