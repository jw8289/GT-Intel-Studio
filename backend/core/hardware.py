"""Hardware acceleration probe and system capability detection (Linux & Windows)."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from functools import lru_cache
from typing import Any


def _ffmpeg_encoders_text() -> str:
    try:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return res.stdout + "\n" + res.stderr
    except Exception:
        return ""


def _smoke_test_encoder(encoder: str) -> bool:
    """Verify an encoder actually initialises on this host (not merely compiled in)."""
    try:
        res = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=64x64:d=0.2:r=25",
                "-c:v",
                encoder,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            timeout=10,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


@lru_cache(maxsize=1)
def detect_hardware_capabilities() -> dict[str, Any]:
    enc_text = _ffmpeg_encoders_text()
    candidates = [
        ("h264_nvenc", "nvidia_nvenc"),
        ("h264_qsv", "intel_qsv"),
        ("h264_amf", "amd_amf"),
        ("h264_vaapi", "vaapi"),
    ]
    available_hw: list[str] = []
    selected_h264 = "libx264"
    for enc, label in candidates:
        if enc in enc_text and _smoke_test_encoder(enc):
            available_hw.append(label)
            if selected_h264 == "libx264":
                selected_h264 = enc

    selected_hevc = "libx265"
    for enc in ("hevc_nvenc", "hevc_qsv", "hevc_amf"):
        if enc in enc_text and _smoke_test_encoder(enc):
            selected_hevc = enc
            break

    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "arch": platform.machine(),
        "cpu_count": os.cpu_count() or 2,
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
        "ffprobe_available": shutil.which("ffprobe") is not None,
        "pdfimages_available": shutil.which("pdfimages") is not None,
        "espeak_available": shutil.which("espeak-ng") is not None,
        "hardware_accelerators": available_hw,
        "selected_h264_encoder": selected_h264,
        "selected_hevc_encoder": selected_hevc,
        "software_fallback": "libx264",
    }
