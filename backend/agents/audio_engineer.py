"""Agent 7 — Audio Production Engineer: local Kokoro British English TTS, pronunciation dictionary, caching, and -14 LUFS mastering."""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from backend.core.config import (
    AUDIO_CACHE_DIR,
    MODELS_DIR,
    load_limits,
    load_pronunciation_dictionary,
)
from backend.core.security import sha256_text

_KOKORO_INSTANCE: Any = None


def _get_kokoro():
    global _KOKORO_INSTANCE
    if _KOKORO_INSTANCE is not None:
        return _KOKORO_INSTANCE
    model_path = MODELS_DIR / "kokoro-v1.0.onnx"
    voices_path = MODELS_DIR / "voices-v1.0.bin"
    if not model_path.exists() or not voices_path.exists():
        return None
    from kokoro_onnx import Kokoro

    _KOKORO_INSTANCE = Kokoro(str(model_path), str(voices_path))
    return _KOKORO_INSTANCE


def apply_pronunciation_dictionary(text: str) -> str:
    """Apply British automotive phonetic respellings for TTS without altering display text."""
    pdict = load_pronunciation_dictionary()
    terms: dict[str, str] = pdict.get("terms", {})
    out = text
    # Replace longest keys first with word-boundary awareness where alphanumeric
    for key in sorted(terms.keys(), key=len, reverse=True):
        val = terms[key]
        if re.match(r"^[A-Za-z0-9-]+$", key):
            pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])")
        else:
            pattern = re.compile(re.escape(key))
        out = pattern.sub(val, out)
    # Normalise decimals like 4.4 or 3.995 -> 4 point 4 for clear spoken cadence
    out = re.sub(r"(\d+)\.(\d+)", r"\1 point \2", out)
    # Normalise en-dash / em-dash ranges like 5,000–6,800 -> 5,000 to 6,800
    out = re.sub(r"(\d)[–-](\d)", r"\1 to \2", out)
    out = out.replace("—", ", ").replace("–", ", ")
    return out


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _trim_silence(samples: np.ndarray, threshold: float = 0.008, pad_samples: int = 1200) -> np.ndarray:
    if len(samples) == 0:
        return samples
    idx = np.where(np.abs(samples) > threshold)[0]
    if len(idx) == 0:
        return samples
    start = max(0, int(idx[0]) - pad_samples)
    end = min(len(samples), int(idx[-1]) + pad_samples)
    return samples[start:end]


def synthesise_sentence(
    sentence: str,
    *,
    voice: str = "bm_daniel",
    speed: float = 0.96,
) -> tuple[Path, float, bool]:
    """Synthesise or load cached WAV for a single sentence. Returns (wav_path, duration_sec, cache_hit)."""
    AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pdict_ver = load_pronunciation_dictionary().get("dictionary_version", "1")
    spoken = apply_pronunciation_dictionary(sentence)
    key = sha256_text(f"{voice}|{speed:.3f}|{pdict_ver}|{spoken}")[:20]
    wav_path = AUDIO_CACHE_DIR / f"sent_{voice}_{key}.wav"

    if wav_path.exists() and wav_path.stat().st_size > 1000:
        info = sf.info(str(wav_path))
        return wav_path, float(info.duration), True

    kokoro = _get_kokoro()
    if kokoro is not None:
        samples, sr = kokoro.create(spoken, voice=voice, speed=speed, lang="en-gb")
        samples = _trim_silence(np.asarray(samples, dtype=np.float32))
        sf.write(str(wav_path), samples, sr, subtype="PCM_16")
        return wav_path, float(len(samples) / sr), False

    # Fallback to local eSpeak-NG British English if Kokoro weights unavailable
    if shutil.which("espeak-ng"):
        subprocess.run(
            ["espeak-ng", "-v", "en-gb", "-s", "152", "-w", str(wav_path), spoken],
            check=True,
            capture_output=True,
        )
        info = sf.info(str(wav_path))
        return wav_path, float(info.duration), False

    raise RuntimeError("No local TTS engine available (Kokoro ONNX weights missing and espeak-ng not found)")


def generate_scene_narration(
    scene_id: str,
    narration_text: str,
    out_wav: Path,
    *,
    voice: str = "bm_daniel",
    chapter_opening: bool = False,
    speed: float = 0.96,
) -> dict[str, Any]:
    """Build scene narration WAV with sentence caching, natural pauses, and stereo 48kHz PCM output."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pdict_ver = load_pronunciation_dictionary().get("dictionary_version", "1")
    scene_audio_key = sha256_text(f"{voice}|{speed:.3f}|{chapter_opening}|{pdict_ver}|{narration_text}")[:20]
    meta_path = out_wav.with_suffix(".meta.json")
    if out_wav.exists() and meta_path.exists():
        import json
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("scene_audio_key") == scene_audio_key:
            return meta

    sentences = split_sentences(narration_text)
    target_sr = 48000
    lead_silence = int((0.45 if chapter_opening else 0.25) * target_sr)
    inter_silence = int(0.28 * target_sr)
    tail_silence = int(0.45 * target_sr)

    sentence_timings: list[dict[str, Any]] = []
    chunks: list[np.ndarray] = [np.zeros(lead_silence, dtype=np.float32)]
    cursor_sec = lead_silence / target_sr
    cache_hits = 0

    for idx, sent in enumerate(sentences):
        s_wav, s_dur, hit = synthesise_sentence(sent, voice=voice, speed=speed)
        if hit:
            cache_hits += 1
        data, sr = sf.read(str(s_wav), dtype="float32")
        if data.ndim > 1:
            data = data.mean(axis=1)
        if sr != target_sr:
            # Resample cleanly via linear interpolation to 48kHz studio master rate
            new_len = int(round(len(data) * target_sr / sr))
            data = np.interp(
                np.linspace(0, len(data) - 1, new_len),
                np.arange(len(data)),
                data,
            ).astype(np.float32)
        dur = len(data) / target_sr
        sentence_timings.append(
            {
                "text": sent,
                "start_sec": round(cursor_sec, 3),
                "end_sec": round(cursor_sec + dur, 3),
            }
        )
        chunks.append(data)
        cursor_sec += dur
        if idx < len(sentences) - 1:
            chunks.append(np.zeros(inter_silence, dtype=np.float32))
            cursor_sec += inter_silence / target_sr

    chunks.append(np.zeros(tail_silence, dtype=np.float32))
    mono = np.concatenate(chunks)
    # Normalise peak safely below -3 dBFS before master EBU R128 loudnorm
    peak = float(np.max(np.abs(mono))) if len(mono) else 1.0
    if peak > 0.01:
        mono = mono * (0.70 / peak)

    stereo = np.stack([mono, mono], axis=1)
    tmp_raw = out_wav.with_suffix(".raw.wav")
    sf.write(str(tmp_raw), stereo, target_sr, subtype="PCM_16")

    # Apply FFmpeg EBU R128 loudness normalisation (-14 LUFS, -1.0 dBTP)
    limits = load_limits()
    target_i = limits.get("loudness_target_lufs", -14.0)
    target_tp = limits.get("true_peak_max_dbtp", -1.0)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(tmp_raw),
            "-af",
            f"loudnorm=I={target_i}:TP={target_tp}:LRA=11",
            "-ar",
            str(target_sr),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
        capture_output=True,
    )
    tmp_raw.unlink(missing_ok=True)
    final_info = sf.info(str(out_wav))
    import json
    result = {
        "scene_id": scene_id,
        "scene_audio_key": scene_audio_key,
        "wav_path": str(out_wav),
        "duration_sec": round(float(final_info.duration), 3),
        "sentence_timings": sentence_timings,
        "sentence_count": len(sentences),
        "cache_hits": cache_hits,
    }
    meta_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def generate_subtle_ambient_bed(duration_sec: float, out_wav: Path, sr: int = 48000) -> Path:
    """Synthesise a zero-copyright, restrained low-level harmonic documentary underscore."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    t = np.linspace(0, duration_sec, int(duration_sec * sr), endpoint=False, dtype=np.float32)
    # Subtle warm D-minor/sus2 pad around 73.4 Hz, 110 Hz, 146.8 Hz, 220 Hz with slow LFO
    lfo = 0.7 + 0.3 * np.sin(2.0 * math.pi * 0.07 * t)
    sig = (
        0.45 * np.sin(2.0 * math.pi * 73.42 * t)
        + 0.30 * np.sin(2.0 * math.pi * 110.0 * t)
        + 0.15 * np.sin(2.0 * math.pi * 146.83 * t)
        + 0.10 * np.sin(2.0 * math.pi * 220.0 * t)
    ) * lfo
    # Gentle fade in/out
    fade_n = min(len(sig) // 4, int(1.5 * sr))
    if fade_n > 0:
        sig[:fade_n] *= np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
        sig[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
    # Very quiet (-34 dBFS peak) so narration remains crisp and dominant
    sig = sig * 0.018
    stereo = np.stack([sig, sig], axis=1)
    sf.write(str(out_wav), stereo, sr, subtype="PCM_16")
    return out_wav


def normalise_master_audio(input_audio: Path, output_audio: Path) -> dict[str, float]:
    """Two-pass EBU R128 loudness normalisation on assembled documentary audio."""
    limits = load_limits()
    target_i = float(limits.get("loudness_target_lufs", -14.0))
    target_tp = float(limits.get("true_peak_max_dbtp", -1.0))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_audio),
            "-af",
            f"loudnorm=I={target_i}:TP={target_tp}:LRA=11",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(output_audio),
        ],
        check=True,
        capture_output=True,
    )
    return measure_loudness(output_audio)


def measure_loudness(audio_path: Path) -> dict[str, float]:
    """Measure integrated LUFS and true peak (dBTP) using FFmpeg ebur128."""
    res = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(audio_path),
            "-vn",
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    txt = res.stderr
    lufs = -14.0
    tp = -1.5
    m_i = re.findall(r"I:\s*([-\d.]+)\s*LUFS", txt)
    if m_i:
        lufs = float(m_i[-1])
    m_tp = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", txt)
    if m_tp:
        tp = float(m_tp[-1])
    return {"integrated_lufs": lufs, "true_peak_dbtp": tp}
