"""Agent 8 — Video Rendering Engineer: scene-cached 4K/1080p/720p FFmpeg composition, subtitles, and metadata export."""

from __future__ import annotations

import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from backend.agents.audio_engineer import (
    generate_scene_narration,
    generate_subtle_ambient_bed,
    measure_loudness,
    normalise_master_audio,
)
from backend.agents.branding import prepare_episode_branding_sequences
from backend.agents.motion_graphics import prepare_scene_graphics
from backend.core.config import SCENES_CACHE_DIR, get_variant_info, load_limits, load_uk_msrp_reference, load_visual_identity
from backend.core.db import get_conn, rows_to_dicts, utcnow_iso
from backend.core.hardware import detect_hardware_capabilities
from backend.core.security import sha256_file, sha256_text
from backend.core.state_machine import check_job_interrupts

RESOLUTION_MAP = {
    "4k": (3840, 2160),
    "1080p": (1920, 1080),
    "720p": (1280, 720),
}


def _format_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h = ms // 3_600_000
    m = (ms % 3_600_000) // 60_000
    s = (ms % 60_000) // 1000
    rem = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _format_vtt_time(sec: float) -> str:
    return _format_srt_time(sec).replace(",", ".")


def _format_chapter_time(sec: float) -> str:
    s_int = int(sec)
    h = s_int // 3600
    m = (s_int % 3600) // 60
    s = s_int % 60
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def render_single_scene(
    job_id: str,
    scene: dict[str, Any],
    audio_info: dict[str, Any],
    graphics_info: dict[str, Any],
    *,
    width: int,
    height: int,
    fps: int,
    encoder: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Deterministically render and cache a single scene MP4 segment."""
    SCENES_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dur = float(audio_info["duration_sec"])
    asset_path = scene.get("asset_path")
    if not asset_path or not Path(asset_path).exists():
        asset_path = scene.get("fallback_asset_path")

    asset_sha = sha256_file(Path(asset_path)) if asset_path and Path(asset_path).exists() else "no_asset"
    audio_sha = sha256_file(Path(audio_info["wav_path"]))
    hud_sha = sha256_file(Path(graphics_info["hud_png"]))
    extra_sha = ""
    if graphics_info.get("plate_png"):
        extra_sha = sha256_file(Path(graphics_info["plate_png"]))
    elif graphics_info.get("chart_curve_png"):
        extra_sha = sha256_file(Path(graphics_info["chart_curve_png"]))

    scene_hash = sha256_text(
        json.dumps(
            {
                "scene_id": scene["scene_id"],
                "narration": scene["narration"],
                "camera_movement": scene.get("camera_movement"),
                "graphic_mode": scene.get("graphic_mode"),
                "asset_sha": asset_sha,
                "audio_sha": audio_sha,
                "hud_sha": hud_sha,
                "extra_sha": extra_sha,
                "w": width,
                "h": height,
                "fps": fps,
                "dur": dur,
            },
            sort_keys=True,
        )
    )[:20]

    import os, uuid
    cached_mp4 = SCENES_CACHE_DIR / f"{scene['scene_id']}_{width}x{height}_{scene_hash}.mp4"
    res_label = f"{width}x{height}"

    def _is_valid_clip(p: Path, cache_marker: bool = False) -> bool:
        if not p.exists() or p.stat().st_size <= 10_000:
            return False
        ok_marker = p.with_suffix(".ok")
        if cache_marker and ok_marker.exists() and ok_marker.stat().st_mtime >= p.stat().st_mtime:
            return True
        chk = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration", "-of", "csv=p=0", str(p)],
            capture_output=True, text=True, check=False,
        )
        if f"{width},{height}" not in chk.stdout:
            return False
        chk_stream = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(p), "-c", "copy", "-f", "null", "-"],
            capture_output=True, text=True, check=False,
        )
        valid = chk_stream.returncode == 0 and not chk_stream.stderr.strip()
        if valid and cache_marker:
            ok_marker.touch()
        return valid

    if _is_valid_clip(cached_mp4, cache_marker=True):
        with get_conn(db_path) as conn:
            conn.execute(
                """
                INSERT INTO rendered_scenes (job_id, scene_id, scene_hash, resolution, fps, duration_sec, video_path, audio_path, cache_hit, render_time_sec, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0.0, ?)
                ON CONFLICT(job_id, scene_id, resolution) DO UPDATE SET
                    scene_hash=excluded.scene_hash, video_path=excluded.video_path,
                    audio_path=excluded.audio_path, cache_hit=1, render_time_sec=0.0, updated_at=excluded.updated_at
                """,
                (job_id, scene["scene_id"], scene_hash, res_label, fps, dur, str(cached_mp4), audio_info["wav_path"], utcnow_iso()),
            )
        return {"scene_id": scene["scene_id"], "video_path": str(cached_mp4), "cache_hit": True, "duration_sec": dur, "render_time_sec": 0.0}
    if cached_mp4.exists():
        cached_mp4.unlink(missing_ok=True)

    t0 = time.time()
    n_frames = max(25, int(round(dur * fps)))
    fade_out_st = max(0.0, dur - 0.35)
    preset_args = ["-preset", "superfast", "-crf", "18"] if encoder == "libx264" else ["-b:v", "18M" if width >= 3840 else "8M"]

    if graphics_info.get("chart_base_png") and graphics_info.get("chart_curve_png"):
        # Smooth animated left-to-right sweep reveal of power/torque curves via FFmpeg xfade
        sweep_dur = max(2.0, min(10.0, dur - 1.5))
        filter_complex = (
            f"[0:v]scale={width}:{height}:flags=lanczos,setsar=1,split=2[b_raw][b_ov];"
            f"[1:v]scale={width}:{height}:flags=lanczos,setsar=1[c_ov];"
            f"[b_ov][c_ov]overlay=0:0,format=yuv420p,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={dur:.3f},setpts=PTS-STARTPTS[full];"
            f"[b_raw]format=yuv420p,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={dur:.3f},setpts=PTS-STARTPTS[base];"
            f"[base][full]xfade=transition=wiperight:duration={sweep_dur:.2f}:offset=0.6[ch];"
            f"[2:v]scale={width}:{height}:flags=lanczos,setsar=1,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={dur:.3f}[hud];"
            f"[ch][hud]overlay=0:0:shortest=1,fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_st:.2f}:d=0.35,format=yuv420p[vout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", graphics_info["chart_base_png"],
            "-i", graphics_info["chart_curve_png"],
            "-i", graphics_info["hud_png"],
            "-i", audio_info["wav_path"],
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "3:a",
            "-c:v", encoder, *preset_args,
            "-r", str(fps), "-t", f"{dur:.3f}",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(cached_mp4),
        ]
    elif graphics_info.get("plate_png"):
        filter_complex = (
            f"[0:v]scale={width}:{height}:flags=lanczos,setsar=1[bg];"
            f"[bg][1:v]overlay=0:0,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={dur:.3f},"
            f"fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_st:.2f}:d=0.35,format=yuv420p[vout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", graphics_info["plate_png"],
            "-i", graphics_info["hud_png"],
            "-i", audio_info["wav_path"],
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "2:a",
            "-c:v", encoder, *preset_args,
            "-r", str(fps), "-t", f"{dur:.3f}",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(cached_mp4),
        ]
    else:
        # Original Porsche photograph or engineering illustration with restrained camera motion + HUD
        src_img = asset_path
        cam = scene.get("camera_movement", "slow_push_in")
        # For engineering illustrations or circuit maps, preserve exact aspect with dark graphite surround (never crop labels!)
        if scene.get("crop_framing") == "center_16_9_fit" or cam == "static_hold":
            filter_complex = (
                f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#0C0C0E,setsar=1[bg];"
                f"[bg][1:v]overlay=0:0,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={dur:.3f},"
                f"fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_st:.2f}:d=0.35,format=yuv420p[vout]"
            )
        else:
            # Gentle Ken Burns zoom/pan (<= 4% motion) generated from a SINGLE decoded image
            if cam == "slow_pull_out":
                z_expr = f"'1.04-0.04*(on/{n_frames})'"
                x_expr = "'iw/2-(iw/zoom/2)'"
                y_expr = "'ih/2-(ih/zoom/2)'"
            elif cam == "pan_left_to_right":
                z_expr = "'1.04'"
                x_expr = f"'(iw-iw/zoom)*(on/{n_frames})'"
                y_expr = "'ih/2-(ih/zoom/2)'"
            elif cam == "pan_right_to_left":
                z_expr = "'1.04'"
                x_expr = f"'(iw-iw/zoom)*(1-on/{n_frames})'"
                y_expr = "'ih/2-(ih/zoom/2)'"
            else:
                z_expr = f"'1.0+0.04*(on/{n_frames})'"
                x_expr = "'iw/2-(iw/zoom/2)'"
                y_expr = "'ih/2-(ih/zoom/2)'"

            zp_w = 1920 if width >= 3840 else width
            zp_h = 1080 if width >= 3840 else height
            upscale_step = f",scale={width}:{height}:flags=bicubic" if width >= 3840 else ""
            filter_complex = (
                f"[0:v]scale={zp_w}:{zp_h}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={zp_w}:{zp_h},setsar=1,"
                f"zoompan=z={z_expr}:x={x_expr}:y={y_expr}:d={n_frames}:s={zp_w}x{zp_h}:fps={fps}{upscale_step}[bg];"
                f"[1:v]scale={width}:{height}:flags=lanczos,setsar=1,loop=loop=-1:size=1:start=0,fps={fps},trim=duration={dur:.3f}[hud];"
                f"[bg][hud]overlay=0:0:shortest=1,fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_st:.2f}:d=0.35,format=yuv420p[vout]"
            )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(src_img),
            "-i", graphics_info["hud_png"],
            "-i", audio_info["wav_path"],
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "2:a",
            "-c:v", encoder, *preset_args,
            "-r", str(fps), "-t", f"{dur:.3f}",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(cached_mp4),
        ]

    tmp_mp4 = cached_mp4.with_name(f"{cached_mp4.stem}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp.mp4")
    cmd[-1] = str(tmp_mp4)
    subprocess.run(cmd, check=True, capture_output=True)
    if not _is_valid_clip(tmp_mp4):
        tmp_mp4.unlink(missing_ok=True)
        raise RuntimeError(f"Rendered clip failed ffprobe integrity check: {tmp_mp4}")
    tmp_mp4.replace(cached_mp4)
    cached_mp4.with_suffix(".ok").touch()
    dt = round(time.time() - t0, 3)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO rendered_scenes (job_id, scene_id, scene_hash, resolution, fps, duration_sec, video_path, audio_path, cache_hit, render_time_sec, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            ON CONFLICT(job_id, scene_id, resolution) DO UPDATE SET
                scene_hash=excluded.scene_hash, video_path=excluded.video_path,
                audio_path=excluded.audio_path, cache_hit=0, render_time_sec=excluded.render_time_sec, updated_at=excluded.updated_at
            """,
            (job_id, scene["scene_id"], scene_hash, res_label, fps, dur, str(cached_mp4), audio_info["wav_path"], dt, utcnow_iso()),
        )
    return {"scene_id": scene["scene_id"], "video_path": str(cached_mp4), "cache_hit": False, "duration_sec": dur, "render_time_sec": dt}


def render_and_assemble_documentary(
    job: dict[str, Any],
    storyboard: dict[str, Any],
    script: dict[str, Any],
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Generate audio, graphics, scene clips, master deliverables, subtitles, trailers, and metadata."""
    job_id = job["job_id"]
    out_dir = Path(job["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    scene_audio_dir = out_dir / "_work" / "audio"
    scene_audio_dir.mkdir(parents=True, exist_ok=True)

    limits = load_limits()
    fps = int(limits.get("default_fps", 25))
    hw = detect_hardware_capabilities()
    encoder = hw["selected_h264_encoder"]
    workers = 1 if hw["cpu_count"] <= 2 else max(1, min(int(limits.get("max_concurrent_render_workers", 2)), hw["cpu_count"] // 2))

    target_res_key = job.get("target_resolution", "4k").lower()
    master_w, master_h = RESOLUTION_MAP.get(target_res_key, (3840, 2160))

    # 1. Generate British English narration per scene (sentence-cached)
    audio_results: dict[str, dict[str, Any]] = {}
    for sc in storyboard["scenes"]:
        check_job_interrupts(job_id, db_path=db_path)
        wav_out = scene_audio_dir / f"{sc['scene_id']}.wav"
        audio_results[sc["scene_id"]] = generate_scene_narration(
            sc["scene_id"],
            sc["narration"],
            wav_out,
            voice=job.get("narrator_voice", "bm_daniel"),
            chapter_opening=bool(sc.get("is_chapter_opening")),
        )

    # Recompute exact scene start/end timestamps from true synthesised audio durations
    cursor = 0.0
    subtitle_cues: list[dict[str, Any]] = []
    chapters_seen: list[tuple[int, str, float]] = []
    seen_ch_nums: set[int] = set()

    for sc in storyboard["scenes"]:
        au = audio_results[sc["scene_id"]]
        dur = au["duration_sec"]
        sc["start_sec"] = round(cursor, 3)
        sc["end_sec"] = round(cursor + dur, 3)
        sc["actual_duration_sec"] = dur
        if sc["chapter_number"] not in seen_ch_nums:
            seen_ch_nums.add(sc["chapter_number"])
            chapters_seen.append((sc["chapter_number"], sc["chapter_title"], cursor))
        for st in au["sentence_timings"]:
            subtitle_cues.append(
                {
                    "start": round(cursor + st["start_sec"], 3),
                    "end": round(cursor + st["end_sec"], 3),
                    "text": st["text"],
                }
            )
        cursor += dur

    storyboard["actual_total_duration_sec"] = round(cursor, 3)

    # 2. Generate deterministic graphics overlays & charts
    graphics_results: dict[str, dict[str, Any]] = {}
    for sc in storyboard["scenes"]:
        check_job_interrupts(job_id, db_path=db_path)
        graphics_results[sc["scene_id"]] = prepare_scene_graphics(sc, master_w, master_h)

    # 3. Render individual scene segments in parallel (with scene cache!)
    scene_renders: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(
                render_single_scene,
                job_id,
                sc,
                audio_results[sc["scene_id"]],
                graphics_results[sc["scene_id"]],
                width=master_w,
                height=master_h,
                fps=fps,
                encoder=encoder,
                db_path=db_path,
            ): sc["scene_id"]
            for sc in storyboard["scenes"]
        }
        for fut in as_completed(futs):
            check_job_interrupts(job_id, db_path=db_path)
            res = fut.result()
            scene_renders[res["scene_id"]] = res

    # 4. Build central GT Intel branding, cold opening, title card, and closing sequence
    with get_conn(db_path) as conn:
        facts = rows_to_dicts(conn.execute("SELECT * FROM technical_facts WHERE variant_slug = ?", (job["variant_slug"],)).fetchall())
        sources = rows_to_dicts(conn.execute("SELECT * FROM sources WHERE variant_slug = ?", (job["variant_slug"],)).fetchall())
        assets = rows_to_dicts(conn.execute("SELECT * FROM assets WHERE variant_slug = ?", (job["variant_slug"],)).fetchall())

    variant = get_variant_info(job["variant_slug"]) or {"official_name": job["title"]}
    brand = prepare_episode_branding_sequences(
        job=job,
        variant=variant,
        sources=sources,
        assets=assets,
        work_dir=out_dir / "_work",
        width=master_w,
        height=master_h,
        fps=fps,
        encoder=encoder,
    )
    intro_offset = float(brand["intro_offset_sec"])
    closing_dur = float(brand["closing_dur"])
    total_timeline_sec = round(intro_offset + cursor + closing_dur, 3)
    storyboard["intro_offset_sec"] = intro_offset
    storyboard["branding"] = brand
    storyboard["actual_total_duration_sec"] = total_timeline_sec

    ordered_clips = [scene_renders[sc["scene_id"]]["video_path"] for sc in storyboard["scenes"]]
    full_video_clips = [
        brand["cold_open_video"],
        brand["brand_intro_video"],
        brand["title_video"],
        *ordered_clips,
        brand["closing_video"],
    ]
    latest_clip_mtime = max(Path(p).stat().st_mtime for p in full_video_clips)
    master_name = "documentary-4k.mp4" if master_w >= 3840 else ("documentary-1080p.mp4" if master_w >= 1920 else "preview-720p.mp4")
    master_mp4 = out_dir / master_name

    def _valid_derived(p: Path, target_w: int, min_mtime: float = 0.0) -> bool:
        if not p.exists() or p.stat().st_size < 50_000:
            return False
        if min_mtime and p.stat().st_mtime < min_mtime:
            return False
        chk = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,duration", "-of", "csv=p=0", str(p)],
            capture_output=True, text=True, check=False,
        )
        v_ok = a_ok = False
        for line in chk.stdout.splitlines():
            parts = [x for x in line.strip().split(",") if x]
            if not parts:
                continue
            if "video" in parts:
                try:
                    w_val = int(next(x for x in parts if x.isdigit() and int(x) >= 640))
                    d_val = float(parts[-1])
                    v_ok = (w_val == target_w and abs(d_val - total_timeline_sec) <= 2.5)
                except (StopIteration, ValueError):
                    v_ok = False
            elif "audio" in parts:
                try:
                    d_val = float(parts[-1])
                    a_ok = abs(d_val - total_timeline_sec) <= 2.5
                except ValueError:
                    a_ok = False
        return v_ok and a_ok

    loudness_cache = out_dir / "_work" / "loudness.json"
    if _valid_derived(master_mp4, master_w, latest_clip_mtime):
        if loudness_cache.exists() and loudness_cache.stat().st_mtime >= master_mp4.stat().st_mtime:
            loudness = json.loads(loudness_cache.read_text(encoding="utf-8"))
        else:
            loudness = measure_loudness(master_mp4)
            loudness_cache.write_text(json.dumps(loudness, indent=2), encoding="utf-8")
    else:
        concat_txt = out_dir / "_work" / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p}'" for p in full_video_clips) + "\n", encoding="utf-8")

        raw_video = out_dir / "_work" / "master_video_only.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c:v", "copy", "-an", str(raw_video)],
            check=True,
            capture_output=True,
        )

        audio_concat_txt = out_dir / "_work" / "audio_concat.txt"
        ordered_wavs = [audio_results[sc["scene_id"]]["wav_path"] for sc in storyboard["scenes"]]
        audio_concat_txt.write_text("\n".join(f"file '{p}'" for p in ordered_wavs) + "\n", encoding="utf-8")
        narration_wav = out_dir / "_work" / "narration_full.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(audio_concat_txt), "-c:a", "pcm_s16le", str(narration_wav)],
            check=True,
            capture_output=True,
        )

        bed_wav = out_dir / "_work" / "ambient_bed.wav"
        generate_subtle_ambient_bed(max(1.0, cursor), bed_wav)
        mixed_wav = out_dir / "_work" / "mixed_raw.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(narration_wav), "-i", str(bed_wav),
                "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:weights=1.0 0.25[aout]",
                "-map", "[aout]", "-c:a", "pcm_s16le", str(mixed_wav),
            ],
            check=True,
            capture_output=True,
        )

        # Stitch full timeline audio with smooth crossfades across Cold Open -> Brand Intro -> Title -> Narration -> Closing
        brand_ms = int(round(brand["cold_open_dur"] * 1000))
        nar_ms = int(round(intro_offset * 1000))
        close_ms = max(nar_ms, int(round((intro_offset + cursor - 0.6) * 1000)))
        full_timeline_raw = out_dir / "_work" / "full_timeline_raw.wav"
        audio_graph = (
            f"[0:a]afade=t=in:st=0:d=0.35,afade=t=out:st={max(0.0, cursor - 0.6):.2f}:d=0.55,adelay={nar_ms}|{nar_ms}[nar];"
            f"[1:a]afade=t=out:st={max(0.0, brand['cold_open_dur'] - 1.0):.2f}:d=1.0[cold];"
            f"[2:a]adelay={brand_ms}|{brand_ms}[br];"
            f"[3:a]adelay={close_ms}|{close_ms}[cl];"
            f"[nar][cold][br][cl]amix=inputs=4:duration=longest:normalize=0,"
            f"apad=whole_dur={total_timeline_sec:.3f},atrim=0:{total_timeline_sec:.3f}[aout]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(mixed_wav),
                "-i", str(brand["cold_open_audio"]),
                "-i", str(brand["brand_intro_audio"]),
                "-i", str(brand["closing_audio"]),
                "-filter_complex", audio_graph,
                "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(full_timeline_raw),
            ],
            check=True,
            capture_output=True,
        )

        master_wav = out_dir / "_work" / "master_loudnorm.wav"
        loudness = normalise_master_audio(full_timeline_raw, master_wav)
        loudness_cache.write_text(json.dumps(loudness, indent=2), encoding="utf-8")

        # Assemble primary master deliverable
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_video), "-i", str(master_wav),
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart", str(master_mp4),
            ],
            check=True,
            capture_output=True,
        )

    # Derive 4K / 1080p / 720p variants cleanly
    doc_4k = out_dir / "documentary-4k.mp4"
    doc_1080 = out_dir / "documentary-1080p.mp4"
    doc_720 = out_dir / "preview-720p.mp4"

    if (not _valid_derived(doc_1080, 1920, master_mp4.stat().st_mtime)) and master_w >= 3840:
        tmp_1080 = doc_1080.with_suffix(".tmp.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(master_mp4),
                "-vf", "scale=1920:1080:flags=fast_bilinear",
                "-c:v", encoder, "-preset", "ultrafast", "-crf", "18",
                "-c:a", "copy", "-movflags", "+faststart", str(tmp_1080),
            ],
            check=True,
            capture_output=True,
        )
        tmp_1080.replace(doc_1080)
    if (not _valid_derived(doc_720, 1280, master_mp4.stat().st_mtime)) and master_w >= 1920:
        src_720 = doc_1080 if doc_1080.exists() else master_mp4
        tmp_720 = doc_720.with_suffix(".tmp.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(src_720),
                "-vf", "scale=1280:720:flags=fast_bilinear",
                "-c:v", encoder, "-preset", "ultrafast", "-crf", "20",
                "-c:a", "copy", "-movflags", "+faststart", str(tmp_720),
            ],
            check=True,
            capture_output=True,
        )
        tmp_720.replace(doc_720)

    # Generate thumbnail from Chapter 1 hero scene
    thumb_jpg = out_dir / "thumbnail.jpg"
    seek_t = round(intro_offset + min(3.0, max(0.5, cursor * 0.15)), 2)
    subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{seek_t:.2f}", "-i", str(doc_1080 if doc_1080.exists() else master_mp4), "-frames:v", "1", "-q:v", "2", str(thumb_jpg)],
        check=True,
        capture_output=True,
    )

    # Generate 30s and 60s trailers prepended with central 4.0s GT Intel brand sting
    trailers: dict[str, str] = {}
    trailer_src = doc_1080 if doc_1080.exists() else master_mp4
    tr_w, tr_h = (1920, 1080) if doc_1080.exists() else (master_w, master_h)
    from backend.agents.branding import _scale_cached_brand_clip, BRAND_TRAILER_4K
    sting_clip = _scale_cached_brand_clip(BRAND_TRAILER_4K, tr_w, tr_h, fps, encoder)
    for tdur, tname in ((30, "trailer-30s.mp4"), (60, "trailer-60s.mp4")):
        if total_timeline_sec >= tdur:
            t_out = out_dir / tname
            body_dur = max(5.0, tdur - 4.0)
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-i", str(sting_clip),
                    "-ss", f"{intro_offset:.2f}", "-t", f"{body_dur:.2f}", "-i", str(trailer_src),
                    "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
                    "-map", "[v]", "-map", "[a]",
                    "-c:v", encoder, "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart", str(t_out),
                ],
                check=True,
                capture_output=True,
            )
            trailers[tname] = str(t_out)

    # Write SRT & WebVTT subtitles aligned with intro_offset_sec
    srt_lines: list[str] = []
    vtt_lines: list[str] = ["WEBVTT", ""]
    shifted_cues = [
        {
            "start": round(cue["start"] + intro_offset, 3),
            "end": round(cue["end"] + intro_offset, 3),
            "text": cue["text"],
        }
        for cue in subtitle_cues
    ]
    for idx, cue in enumerate(shifted_cues, start=1):
        srt_lines.extend([str(idx), f"{_format_srt_time(cue['start'])} --> {_format_srt_time(cue['end'])}", cue["text"], ""])
        vtt_lines.extend([f"{_format_vtt_time(cue['start'])} --> {_format_vtt_time(cue['end'])}", cue["text"], ""])
    (out_dir / "subtitles.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    (out_dir / "subtitles.vtt").write_text("\n".join(vtt_lines), encoding="utf-8")

    # Write chapters.txt including Cold Open + Brand Introduction + Episode Chapters + Closing Credits
    all_chapters = [
        (0, "Cold Open & GT Intel Introduction", 0.0),
        *[(cnum, ctitle, ts + intro_offset) for cnum, ctitle, ts in chapters_seen],
        (99, "Credits & Independent Publication Notice", intro_offset + cursor),
    ]
    chap_lines = [f"{_format_chapter_time(ts)} {title}" for _, title, ts in all_chapters]
    (out_dir / "chapters.txt").write_text("\n".join(chap_lines) + "\n", encoding="utf-8")

    md_lines = [f"# {script['title']}", f"*Series: {script['series']} — Episode {script['episode_number']:03d}*", ""]
    for ch in script["chapters"]:
        md_lines.append(f"## Chapter {ch['chapter_number']} — {ch['title']}")
        for p in ch["paragraphs"]:
            md_lines.append(p["narration"])
            md_lines.append(f"*Sources: {', '.join(p['source_citations'])}*")
            md_lines.append("")
    (out_dir / "transcript.md").write_text("\n".join(md_lines), encoding="utf-8")
    (out_dir / "storyboard.json").write_text(json.dumps(storyboard, indent=2, ensure_ascii=False), encoding="utf-8")

    (out_dir / "technical-facts.json").write_text(json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "source-register.json").write_text(json.dumps(sources, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "asset-manifest.json").write_text(json.dumps(assets, indent=2, ensure_ascii=False), encoding="utf-8")

    credits = [
        f"{script['title']} — Source & Media Credits",
        "=" * 64,
        f"Series: {script['series']} — Episode {script['episode_number']:03d}",
        brand["disclaimer"],
        "",
        "Primary Manufacturer Sources:",
    ]
    for s in sources:
        credits.append(f"- [{s['source_id']}] {s['title']} ({s.get('publication_date') or 'n.d.'}) — {s['attribution']} — {s['source_url']}")
    credits.append("\nMedia Assets Used:")
    used_ids = {aid for sc in storyboard["scenes"] for aid in sc.get("asset_ids", [])}
    for a in assets:
        if a["asset_id"] in used_ids or a.get("asset_type") == "press_video_footage":
            credits.append(f"- [{a['asset_id']}] {a['original_filename']} ({a['width']}x{a['height']}) — {a['copyright_attribution']} — SHA256:{a['sha256'][:16]}")
    (out_dir / "credits.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")

    yt_desc = [
        f"# {script['title']} | GT Intel Factory Archive Ep. {script['episode_number']:03d}",
        "",
        f"An independent, source-grounded engineering documentary examining the {job['model_year']} {variant['official_name']}.",
        "Every technical specification is cross-referenced directly against official Porsche AG press kits and technical specification sheets.",
        brand["disclaimer"],
        "",
        "## Chapters",
        *chap_lines,
        "",
        "## Tags",
        f"{variant['official_name']}, {job['variant_slug']}, Porsche GT Intel, automotive engineering documentary, Porsche Motorsport, Weissach",
        "",
        "## Website Embed Metadata (JSON)",
        "```json",
        json.dumps({"series": script["series"], "episode": script["episode_number"], "variant_slug": job["variant_slug"], "duration_sec": round(total_timeline_sec, 1), "intro_offset_sec": intro_offset, "chapters": chap_lines}, indent=2),
        "```",
    ]
    (out_dir / "youtube-description.md").write_text("\n".join(yt_desc) + "\n", encoding="utf-8")

    cache_hits = sum(1 for r in scene_renders.values() if r["cache_hit"])
    return {
        "output_dir": str(out_dir),
        "master_video": str(doc_4k if doc_4k.exists() else master_mp4),
        "video_1080p": str(doc_1080),
        "preview_720p": str(doc_720),
        "trailers": trailers,
        "duration_sec": round(total_timeline_sec, 2),
        "intro_offset_sec": intro_offset,
        "branding": brand,
        "loudness": loudness,
        "scenes_total": len(scene_renders),
        "scenes_cache_hits": cache_hits,
        "encoder_used": encoder,
    }
