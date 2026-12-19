"""Central GT Intel Studio branding renderer & cold-open / closing pipeline."""

from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path
from typing import Any

from backend.core.config import (
    BRANDING_ASSETS_DIR,
    ASSETS_DIR,
    DATA_DIR,
    get_permanent_episode_number,
)
from backend.core.security import sha256_text
from backend.core.typography import FONT_INST, TYPOGRAPHY_VERSION, font_face_css

MASTER_REF_VIDEO = DATA_DIR / "branding" / "gemini_generated_video_23da7958.mp4"
BRAND_SPEC_PATH = BRANDING_ASSETS_DIR / "gt_intel_brand_spec.json"
BRAND_SONIC_10S = BRANDING_ASSETS_DIR / "gt_intel_sonic_10s.wav"
BRAND_SONIC_4S = BRANDING_ASSETS_DIR / "gt_intel_sonic_4s.wav"
BRAND_INTRO_4K = BRANDING_ASSETS_DIR / f"gt_intel_intro_4k_{TYPOGRAPHY_VERSION}.mp4"
BRAND_TRAILER_4K = BRANDING_ASSETS_DIR / f"gt_intel_trailer_sting_4k_{TYPOGRAPHY_VERSION}.mp4"


def load_brand_spec() -> dict[str, Any]:
    return json.loads(BRAND_SPEC_PATH.read_text(encoding="utf-8"))


def ensure_sonic_signatures() -> tuple[Path, Path]:
    """Ensure canonical 10s & 4s sonic signatures exist in assets/branding/."""
    BRANDING_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if (
        BRAND_SONIC_10S.exists()
        and BRAND_SONIC_10S.stat().st_size > 100_000
        and BRAND_SONIC_4S.exists()
        and BRAND_SONIC_4S.stat().st_size > 50_000
    ):
        return BRAND_SONIC_10S, BRAND_SONIC_4S

    if not MASTER_REF_VIDEO.exists():
        raise FileNotFoundError(
            f"Missing master reference video {MASTER_REF_VIDEO} required to extract central sonic signature."
        )

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(MASTER_REF_VIDEO), "-vn",
            "-af", "atrim=0:10.0,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.25,afade=t=out:st=9.2:d=0.8,loudnorm=I=-15.5:TP=-2.0:LRA=11",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(BRAND_SONIC_10S),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(MASTER_REF_VIDEO), "-vn",
            "-af", "atrim=1.8:5.8,asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.25,afade=t=out:st=3.1:d=0.9,loudnorm=I=-16.0:TP=-2.0:LRA=11",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(BRAND_SONIC_4S),
        ],
        check=True,
    )
    return BRAND_SONIC_10S, BRAND_SONIC_4S


def _brand_animation_html(*, total_duration: float, is_trailer: bool) -> str:
    """Deterministic frame-driven HTML/SVG implementing the 23da7958 GT Intel brand identity at 4K."""
    # Inline SVG GT monogram as data URI or direct markup so zero external requests happen
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px;
    height: 1080px;
    overflow: hidden;
    background: #141618;
    font-family: "Barlow", sans-serif;
    color: #f5f5f7;
  }}
  .stage {{
    position: relative;
    width: 1920px;
    height: 1080px;
    background:
      radial-gradient(ellipse 68% 64% at 50% 49%, #1f2120 0%, #1c1f21 48%, #25292c 100%);
    overflow: hidden;
  }}
  .grid-layer {{
    position: absolute;
    inset: 0;
    background-image:
      linear-gradient(to right, rgba(255,255,255,0.055) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(255,255,255,0.055) 1px, transparent 1px);
    background-size: 106px 106px;
    background-position: 10px 6px;
    mask-image: radial-gradient(ellipse 74% 72% at 50% 50%, #000 35%, transparent 96%);
    -webkit-mask-image: radial-gradient(ellipse 74% 72% at 50% 50%, #000 35%, transparent 96%);
  }}
  .graph-svg {{
    position: absolute;
    inset: 0;
    width: 1920px;
    height: 1080px;
  }}
  .gt-group {{
    position: absolute;
    left: 50%;
    top: 50%;
    width: 440px;
    height: 230px;
    transform: translate(-50%, -50%);
    will-change: transform, opacity;
  }}
  .red-accent {{
    position: absolute;
    width: 56px;
    height: 44px;
    background: linear-gradient(135deg, #d81722 0%, #a50a13 100%);
    transform: skewX(-23deg);
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.45);
    will-change: transform, opacity, left, top;
  }}
  .divider {{
    position: absolute;
    left: 726px;
    top: 50%;
    width: 3px;
    height: 820px;
    transform: translateY(-50%) scaleY(0);
    background: linear-gradient(180deg, rgba(160,166,174,0) 0%, rgba(168,174,182,0.75) 22%, rgba(205,210,216,0.92) 50%, rgba(168,174,182,0.75) 78%, rgba(160,166,174,0) 100%);
    box-shadow: -8px 0 22px rgba(0, 0, 0, 0.65);
    will-change: transform, opacity;
  }}
  .wordmark-mask {{
    position: absolute;
    left: 729px;
    top: 0;
    width: 1120px;
    height: 1080px;
    overflow: hidden;
  }}
  .wordmark-inner {{
    position: absolute;
    left: 44px;
    top: 472px;
    will-change: transform, opacity;
  }}
  .brand-line {{
    font-family: "Barlow Semi Condensed", "Barlow", sans-serif;
    font-size: 98px;
    line-height: 1.02;
    letter-spacing: 0.02em;
    white-space: nowrap;
    color: #f5f5f7;
    text-shadow: 0 6px 22px rgba(0, 0, 0, 0.45);
  }}
  .brand-bold {{
    font-weight: 800;
  }}
  .brand-thin {{
    font-weight: 300;
    color: #c8ced6;
    margin-left: 16px;
  }}
  .tagline {{
    margin-top: 14px;
    font-size: 32px;
    font-weight: 300;
    letter-spacing: 0.025em;
    color: #b4bac2;
    white-space: nowrap;
  }}
  .vignette {{
    position: absolute;
    inset: 0;
    background: radial-gradient(circle at 50% 50%, transparent 55%, rgba(0,0,0,0.42) 100%);
    pointer-events: none;
  }}
  .fade-curtain {{
    position: absolute;
    inset: 0;
    background: #0c0c0e;
    opacity: 0;
    pointer-events: none;
  }}
</style>
</head>
<body>
<div class="stage">
  <div id="grid" class="grid-layer"></div>
  <svg class="graph-svg" viewBox="0 0 1920 1080" aria-hidden="true">
    <defs>
      <linearGradient id="metalLine" x1="0%" y1="100%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#60656b"/>
        <stop offset="45%" stop-color="#adb3ba"/>
        <stop offset="100%" stop-color="#dfe4ea"/>
      </linearGradient>
      <filter id="lineShadow" x="-10%" y="-10%" width="125%" height="125%">
        <feDropShadow dx="0" dy="10" stdDeviation="10" flood-color="#000000" flood-opacity="0.65"/>
      </filter>
    </defs>
    <!-- Rising GT Market Trend Polyline -->
    <path id="graphPathShadow"
          d="M -20 1045 L 220 795 L 345 875 L 555 685 L 655 795 L 1110 278"
          fill="none" stroke="rgba(0,0,0,0.45)" stroke-width="34" stroke-linecap="square" stroke-linejoin="miter"/>
    <path id="graphPath"
          d="M -20 1045 L 220 795 L 345 875 L 555 685 L 655 795 L 1110 278"
          fill="none" stroke="url(#metalLine)" stroke-width="24" stroke-linecap="square" stroke-linejoin="miter" filter="url(#lineShadow)"/>
    <circle id="glint1" cx="555" cy="685" r="7" fill="#ffffff" opacity="0" />
    <circle id="glint2" cx="1110" cy="278" r="9" fill="#f2444e" opacity="0" />
  </svg>

  <div id="gtGroup" class="gt-group">
    <svg viewBox="0 0 440 230" width="440" height="230">
      <defs>
        <filter id="gtLogoShadow" x="-15%" y="-15%" width="135%" height="135%">
          <feDropShadow dx="0" dy="8" stdDeviation="9" flood-color="#000000" flood-opacity="0.55"/>
        </filter>
      </defs>
      <g transform="skewX(-17) translate(55, 16)" filter="url(#gtLogoShadow)">
        <path fill="#F5F5F7" d="M 102 36 H 176 L 169 68 H 104 C 79 68 64 86 64 110 C 64 134 78 152 104 152 H 136 L 143 122 H 106 L 112 94 H 184 L 166 184 H 96 C 46 184 22 152 22 110 C 22 66 52 36 102 36 Z"/>
        <path fill="#F5F5F7" d="M 198 36 H 346 L 339 68 H 284 L 259 184 H 217 L 242 68 H 191 Z"/>
      </g>
    </svg>
  </div>

  <div id="redAccent" class="red-accent"></div>
  <div id="divider" class="divider"></div>

  <div class="wordmark-mask">
    <div id="wordmarkInner" class="wordmark-inner">
      <div class="brand-line"><span class="brand-bold">PORSCHE GT</span><span class="brand-thin">INTEL</span></div>
      <div id="tagline" class="tagline">The Intelligence Behind the GT Market.</div>
    </div>
  </div>

  <div class="vignette"></div>
  <div id="fadeCurtain" class="fade-curtain"></div>
</div>

<script>
  const path = document.getElementById("graphPath");
  const shadowPath = document.getElementById("graphPathShadow");
  const pathLen = path.getTotalLength();
  path.style.strokeDasharray = String(pathLen);
  shadowPath.style.strokeDasharray = String(pathLen);

  function clamp01(v) {{ return Math.max(0, Math.min(1, v)); }}
  function easeOutCubic(t) {{ t = clamp01(t); return 1 - Math.pow(1 - t, 3); }}
  function easeInOutCubic(t) {{
    t = clamp01(t);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }}

  const TOTAL = {total_duration:.2f};
  const IS_TRAILER = {"true" if is_trailer else "false"};

  window.setBrandTime = function(tSec) {{
    const grid = document.getElementById("grid");
    const gt = document.getElementById("gtGroup");
    const red = document.getElementById("redAccent");
    const div = document.getElementById("divider");
    const wm = document.getElementById("wordmarkInner");
    const tag = document.getElementById("tagline");
    const glint1 = document.getElementById("glint1");
    const glint2 = document.getElementById("glint2");
    const curtain = document.getElementById("fadeCurtain");

    if (!IS_TRAILER) {{
      // Master 10.0s Choreography faithful to 23da7958:
      // 0.0-2.6s: market graph sweep
      // 2.0-3.4s: peak red accent + GT centre fade-in
      // 3.5-4.7s: graph/grid fade out + GT glides left + vertical divider expands
      // 4.4-5.7s: PORSCHE GT INTEL reveals rightward + red accent lands cleanly above PORSCHE
      // 5.5-6.6s: tagline fades in; holds through 9.4s -> dissolves to 10.0s
      const drawP = easeOutCubic(tSec / 2.65);
      const offset = pathLen * (1 - drawP);
      path.style.strokeDashoffset = String(offset);
      shadowPath.style.strokeDashoffset = String(offset);

      const graphFade = 1 - easeInOutCubic((tSec - 3.35) / 0.85);
      path.style.opacity = String(graphFade);
      shadowPath.style.opacity = String(graphFade);
      grid.style.opacity = String(0.95 * (1 - easeInOutCubic((tSec - 3.45) / 0.9)));

      glint1.setAttribute("opacity", String(Math.sin(clamp01((tSec - 1.1) / 0.8) * Math.PI) * 0.75));
      glint2.setAttribute("opacity", String(Math.sin(clamp01((tSec - 2.3) / 0.8) * Math.PI) * 0.85));

      const gtAppear = easeOutCubic((tSec - 1.9) / 0.9);
      const slideP = easeInOutCubic((tSec - 3.6) / 1.1);
      // Slide GT from centre (left=960) to x=512 (sits left of divider at x=726)
      const gtCx = 960 + (505 - 960) * slideP;
      const gtScale = 1.12 - 0.14 * slideP;
      gt.style.opacity = String(gtAppear);
      gt.style.left = gtCx + "px";
      gt.style.transform = `translate(-50%, -50%) scale(${{gtScale.toFixed(4)}})`;

      // Red parallelogram starts at peak of graph (x=1092, y=268) and glides to rest beside divider (x=766, y=396)
      const redAppear = easeOutCubic((tSec - 2.2) / 0.55);
      const redX = 1092 + (766 - 1092) * slideP;
      const redY = 268 + (398 - 268) * slideP;
      const redScale = 1.05 - 0.1 * slideP;
      red.style.opacity = String(redAppear);
      red.style.left = redX + "px";
      red.style.top = redY + "px";
      red.style.transform = `skewX(-23deg) scale(${{redScale.toFixed(4)}})`;

      const divOpen = easeInOutCubic((tSec - 3.85) / 0.75);
      div.style.opacity = String(clamp01((tSec - 3.75) / 0.35));
      div.style.transform = `translateY(-50%) scaleY(${{divOpen.toFixed(4)}})`;

      const wmSlide = easeOutCubic((tSec - 4.35) / 1.05);
      wm.style.opacity = String(clamp01((tSec - 4.35) / 0.45));
      wm.style.transform = `translateX(${{((1 - wmSlide) * -520).toFixed(2)}}px)`;

      tag.style.opacity = String(easeOutCubic((tSec - 5.45) / 0.95));

      const fadeOut = easeInOutCubic((tSec - 9.45) / 0.55);
      const fadeIn = 1 - easeOutCubic(tSec / 0.35);
      curtain.style.opacity = String(Math.max(fadeIn * 0.6, fadeOut));
    }} else {{
      // Condensed 4.0s Trailer Sting Choreography:
      const drawP = easeOutCubic(tSec / 1.05);
      const offset = pathLen * (1 - drawP);
      path.style.strokeDashoffset = String(offset);
      shadowPath.style.strokeDashoffset = String(offset);

      const graphFade = 1 - easeInOutCubic((tSec - 1.15) / 0.5);
      path.style.opacity = String(graphFade);
      shadowPath.style.opacity = String(graphFade);
      grid.style.opacity = String(0.9 * (1 - easeInOutCubic((tSec - 1.2) / 0.55)));

      const gtAppear = easeOutCubic((tSec - 0.5) / 0.45);
      const slideP = easeInOutCubic((tSec - 1.25) / 0.65);
      const gtCx = 960 + (505 - 960) * slideP;
      const gtScale = 1.10 - 0.12 * slideP;
      gt.style.opacity = String(gtAppear);
      gt.style.left = gtCx + "px";
      gt.style.transform = `translate(-50%, -50%) scale(${{gtScale.toFixed(4)}})`;

      const redAppear = easeOutCubic((tSec - 0.8) / 0.35);
      const redX = 1092 + (766 - 1092) * slideP;
      const redY = 268 + (398 - 268) * slideP;
      red.style.opacity = String(redAppear);
      red.style.left = redX + "px";
      red.style.top = redY + "px";
      red.style.transform = `skewX(-23deg) scale(${{(1.05 - 0.1 * slideP).toFixed(4)}})`;

      const divOpen = easeInOutCubic((tSec - 1.35) / 0.45);
      div.style.opacity = String(clamp01((tSec - 1.3) / 0.25));
      div.style.transform = `translateY(-50%) scaleY(${{divOpen.toFixed(4)}})`;

      const wmSlide = easeOutCubic((tSec - 1.55) / 0.65);
      wm.style.opacity = String(clamp01((tSec - 1.55) / 0.3));
      wm.style.transform = `translateX(${{((1 - wmSlide) * -520).toFixed(2)}}px)`;

      tag.style.opacity = String(easeOutCubic((tSec - 2.0) / 0.55));

      const fadeOut = easeInOutCubic((tSec - 3.65) / 0.35);
      const fadeIn = 1 - easeOutCubic(tSec / 0.2);
      curtain.style.opacity = String(Math.max(fadeIn * 0.5, fadeOut));
    }}
  }};
  window.setBrandTime(0);
</script>
</body>
</html>
"""


def _render_playwright_sequence(
    html_str: str,
    *,
    duration_sec: float,
    fps: int,
    audio_wav: Path,
    out_mp4: Path,
    frames_dir: Path,
    encoder: str = "libx264",
) -> Path:
    """Render deterministic 4K (1920x1080 @ 2x) Playwright sequence into H.264 MP4 + 48kHz AAC."""
    from playwright.sync_api import sync_playwright

    frames_dir.mkdir(parents=True, exist_ok=True)
    html_file = frames_dir / "scene.html"
    html_file.write_text(html_str.replace("<style>", "<style>" + font_face_css(), 1), encoding="utf-8")

    total_frames = int(round(duration_sec * fps))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            device_scale_factor=2,
        )
        page = context.new_page()
        page.goto(html_file.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        for idx in range(total_frames):
            frame_png = frames_dir / f"f_{idx:05d}.png"
            if frame_png.exists() and frame_png.stat().st_size > 10_000:
                continue
            t = idx / float(fps)
            page.evaluate(f"window.setBrandTime({t:.4f})")
            page.screenshot(path=str(frame_png), type="png")
        browser.close()

    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-framerate", str(fps),
            "-i", str(frames_dir / "f_%05d.png"),
            "-i", str(audio_wav),
            "-t", f"{duration_sec:.2f}",
            "-c:v", encoder, "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
            "-r", str(fps),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(tmp_mp4),
        ],
        check=True,
    )
    tmp_mp4.replace(out_mp4)
    # Clean frame PNGs once MP4 master is built cleanly
    for png in frames_dir.glob("f_*.png"):
        png.unlink(missing_ok=True)
    html_file.unlink(missing_ok=True)
    return out_mp4


def _has_av_streams(p: Path) -> bool:
    if not p.exists() or p.stat().st_size < 50_000:
        return False
    chk = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(p)],
        capture_output=True, text=True, check=False,
    )
    types = {ln.strip() for ln in chk.stdout.splitlines() if ln.strip()}
    return "video" in types and "audio" in types


def ensure_central_branding_assets(*, fps: int = 25, force: bool = False) -> dict[str, Path]:
    """Ensure canonical 4K brand intro (10s) and trailer sting (4s) exist in assets/branding/."""
    sonic_10s, sonic_4s = ensure_sonic_signatures()
    if force or not _has_av_streams(BRAND_INTRO_4K):
        _render_playwright_sequence(
            _brand_animation_html(total_duration=10.0, is_trailer=False),
            duration_sec=10.0,
            fps=fps,
            audio_wav=sonic_10s,
            out_mp4=BRAND_INTRO_4K,
            frames_dir=BRANDING_ASSETS_DIR / f"_tmp_intro_{TYPOGRAPHY_VERSION}",
        )
    if force or not _has_av_streams(BRAND_TRAILER_4K):
        _render_playwright_sequence(
            _brand_animation_html(total_duration=4.0, is_trailer=True),
            duration_sec=4.0,
            fps=fps,
            audio_wav=sonic_4s,
            out_mp4=BRAND_TRAILER_4K,
            frames_dir=BRANDING_ASSETS_DIR / f"_tmp_trailer_{TYPOGRAPHY_VERSION}",
        )
    return {
        "brand_intro_4k": BRAND_INTRO_4K,
        "trailer_sting_4k": BRAND_TRAILER_4K,
        "sonic_10s": sonic_10s,
        "sonic_4s": sonic_4s,
    }


def _scale_cached_brand_clip(src_4k: Path, width: int, height: int, fps: int, encoder: str) -> Path:
    if width == 3840 and height == 2160:
        return src_4k
    scaled = BRANDING_ASSETS_DIR / f"{src_4k.stem}_{width}x{height}_{fps}fps.mp4"
    if scaled.exists() and scaled.stat().st_size > 20_000 and scaled.stat().st_mtime >= src_4k.stat().st_mtime:
        return scaled
    tmp = scaled.with_suffix(".tmp.mp4")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(src_4k),
            "-vf", f"scale={width}:{height}:flags=bicubic",
            "-c:v", encoder, "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
            "-r", str(fps), "-c:a", "copy", "-movflags", "+faststart", str(tmp),
        ],
        check=True,
    )
    tmp.replace(scaled)
    return scaled


def _render_static_plate_playwright(html_str: str, out_png: Path) -> Path:
    from playwright.sync_api import sync_playwright

    out_png.parent.mkdir(parents=True, exist_ok=True)
    html_file = out_png.with_suffix(".html")
    html_file.write_text(html_str.replace("<style>", "<style>" + font_face_css(), 1), encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
        page = context.new_page()
        page.goto(html_file.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        page.screenshot(path=str(out_png), type="png")
        browser.close()
    html_file.unlink(missing_ok=True)
    return out_png


def prepare_episode_branding_sequences(
    *,
    job: dict[str, Any],
    variant: dict[str, Any],
    sources: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    work_dir: Path,
    width: int,
    height: int,
    fps: int,
    encoder: str,
) -> dict[str, Any]:
    """Build or reuse Cold Open, Central Brand Intro, Episode Title Card, and Closing Sequence."""
    assets_map = ensure_central_branding_assets(fps=fps)
    brand_intro_clip = _scale_cached_brand_clip(assets_map["brand_intro_4k"], width, height, fps, encoder)
    trailer_sting_clip = _scale_cached_brand_clip(assets_map["trailer_sting_4k"], width, height, fps, encoder)

    ep_num = int(job.get("episode_number") or get_permanent_episode_number(job["variant_slug"]))
    ep_code = f"{ep_num:03d}"
    spec = load_brand_spec()
    out_brand_dir = work_dir / "branding"
    out_brand_dir.mkdir(parents=True, exist_ok=True)

    # 1. Cold Opening (9.0s) — authentic Porsche video + engine audio when available, clean hero fallback otherwise
    cold_open_mp4 = out_brand_dir / f"cold_open_{width}x{height}.mp4"
    cold_open_wav = out_brand_dir / "cold_open_audio.wav"
    cold_open_dur = float(spec["durations_sec"].get("cold_open", 9.0))
    video_assets = [
        a for a in assets
        if a.get("permission_status") == "verified_press_archive"
        and a.get("asset_type") == "press_video_footage"
        and Path(a["original_path"]).exists()
    ]
    hero_photos = [
        a for a in assets
        if a.get("permission_status") == "verified_press_archive"
        and Path(a.get("derived_path") or a["original_path"]).exists()
    ]

    cold_source_note = "ORIGINAL PORSCHE PRESS ARCHIVE"
    has_authentic_engine_audio = False
    cold_hash_file = cold_open_mp4.with_suffix(".hash")
    cold_key = sha256_text(f"{TYPOGRAPHY_VERSION}|{ep_code}|{width}x{height}|{fps}|{cold_open_dur}|{video_assets[0]['asset_id'] if video_assets else (hero_photos[0]['asset_id'] if hero_photos else 'none')}")[:16]
    if video_assets:
        has_authentic_engine_audio = True
        v_asset = video_assets[0]
        src_vid = Path(v_asset["original_path"])
        start_t = 14.0 if "126456" in src_vid.name else 2.0
        cold_source_note = f"ORIGINAL PORSCHE PRESS FOOTAGE · {job['model_year']}"
        overlay_text = f"GT INTEL FACTORY ARCHIVE · EPISODE {ep_code}   |   {cold_source_note}"
        if not (cold_open_mp4.exists() and cold_open_wav.exists() and cold_hash_file.exists() and cold_hash_file.read_text(encoding="utf-8") == cold_key):
            safe_overlay = overlay_text.replace("'", r"\'").replace(":", r"\:")
            scale_pad = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps}"
            vf = (
                f"{scale_pad},"
                f"drawbox=x=0:y=ih-78:w=iw:h=78:color=0x0c0c0e@0.72:t=fill,"
                f"drawtext=fontfile='{FONT_INST.as_posix()}':text='{safe_overlay}':fontcolor=0xd0d4da:fontsize={max(16, int(width * 0.009))}:x={int(width * 0.03)}:y=h-48,"
                f"fade=t=in:st=0:d=0.45,fade=t=out:st={cold_open_dur - 0.5:.2f}:d=0.45"
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{start_t:.2f}", "-t", f"{cold_open_dur:.2f}", "-i", str(src_vid),
                    "-vf", vf,
                    "-c:v", encoder, "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-r", str(fps), "-an", str(cold_open_mp4),
                ],
                check=True,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{start_t:.2f}", "-t", f"{cold_open_dur:.2f}", "-i", str(src_vid),
                    "-vn",
                    "-af", f"afade=t=in:st=0:d=0.35,afade=t=out:st={cold_open_dur - 1.1:.2f}:d=1.1,loudnorm=I=-15.5:TP=-2.0:LRA=11",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(cold_open_wav),
                ],
                check=True,
            )
            cold_hash_file.write_text(cold_key, encoding="utf-8")
    elif hero_photos:
        h_asset = hero_photos[0]
        src_img = Path(h_asset.get("derived_path") or h_asset["original_path"])
        cold_source_note = f"OFFICIAL PORSCHE ARCHIVE STILL · {job['model_year']}"
        overlay_text = f"GT INTEL FACTORY ARCHIVE · EPISODE {ep_code}   |   {cold_source_note}"
        if not (cold_open_mp4.exists() and cold_open_wav.exists() and cold_hash_file.exists() and cold_hash_file.read_text(encoding="utf-8") == cold_key):
            safe_overlay = overlay_text.replace("'", r"\'").replace(":", r"\:")
            frames = int(round(cold_open_dur * fps))
            vf = (
                f"scale={int(width*1.08)}:{int(height*1.08)}:force_original_aspect_ratio=increase,"
                f"zoompan=z='min(1.06,1.0+0.06*on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps},"
                f"drawbox=x=0:y=ih-78:w=iw:h=78:color=0x0c0c0e@0.72:t=fill,"
                f"drawtext=fontfile='{FONT_INST.as_posix()}':text='{safe_overlay}':fontcolor=0xd0d4da:fontsize={max(16, int(width * 0.009))}:x={int(width * 0.03)}:y=h-48,"
                f"fade=t=in:st=0:d=0.45,fade=t=out:st={cold_open_dur - 0.5:.2f}:d=0.45"
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(fps), "-t", f"{cold_open_dur:.2f}",
                    "-i", str(src_img), "-vf", vf,
                    "-c:v", encoder, "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-r", str(fps), "-an", str(cold_open_mp4),
                ],
                check=True,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", f"{cold_open_dur:.2f}",
                    "-i", "anullsrc=r=48000:cl=stereo", "-c:a", "pcm_s16le", str(cold_open_wav),
                ],
                check=True,
            )
            cold_hash_file.write_text(cold_key, encoding="utf-8")

    # 2. Episode Title Sequence (5.0s) — follows central 10s brand intro seamlessly
    title_dur = float(spec["durations_sec"].get("episode_title", 5.0))
    title_png = out_brand_dir / "title_card_4k.png"
    title_mp4 = out_brand_dir / f"title_card_{width}x{height}.mp4"
    trans_label = (
        "6-SPEED MANUAL LAUNCH SPECIFICATION"
        if job.get("transmission_variant") == "manual_6"
        else str(job.get("transmission_variant", "")).upper().replace("_", " ")
    )
    power_ps = variant.get("power_ps") or ""
    subtitle_meta = f"{job['model_year']} · {trans_label}" + (f" · {power_ps} PS" if power_ps else "")
    title_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: radial-gradient(ellipse 70% 65% at 50% 48%, #1d1f21 0%, #141618 65%, #0e1012 100%);
    color: #f5f5f7;
    font-family: "Barlow", sans-serif;
    display: flex; align-items: center; justify-content: center;
  }}
  .frame {{
    width: 1520px;
    padding: 72px 84px;
    border-left: 6px solid #c0101a;
    background: linear-gradient(90deg, rgba(255,255,255,0.03) 0%, rgba(255,255,255,0) 85%);
  }}
  .eyebrow {{
    font-family: "Barlow Semi Condensed", "Barlow", sans-serif;
    font-size: 22px; letter-spacing: 0.24em; text-transform: uppercase; color: #c0101a;
    margin-bottom: 20px;
  }}
  .series-tag {{
    color: #9ba1a8; margin-left: 16px;
  }}
  h1 {{
    font-family: "Barlow Semi Condensed", "Barlow", sans-serif;
    font-size: 74px; font-weight: 800; line-height: 1.08; letter-spacing: -0.015em;
    color: #f5f5f7; margin-bottom: 18px;
  }}
  .sub {{
    font-size: 36px; font-weight: 300; color: #c8ced6; margin-bottom: 36px;
  }}
  .meta-bar {{
    padding-top: 24px; border-top: 1px solid rgba(255,255,255,0.14);
    font-family: "Barlow Semi Condensed", "Barlow", sans-serif;
    font-size: 20px; letter-spacing: 0.14em; color: #90969e;
  }}
</style></head>
<body>
  <div class="frame">
    <div class="eyebrow">FACTORY ARCHIVE · EPISODE {ep_code}<span class="series-tag">ENGINEERING DOCUMENTARY</span></div>
    <h1>{variant['official_name']}</h1>
    <div class="sub">{job['title']}</div>
    <div class="meta-bar">{subtitle_meta}</div>
  </div>
</body></html>"""
    title_wav = out_brand_dir / "title_card_audio.wav"
    title_hash_file = title_mp4.with_suffix(".hash")
    title_key = sha256_text(f"{TYPOGRAPHY_VERSION}|{title_html}|{width}x{height}|{fps}|{title_dur}")[:16]
    if not (title_mp4.exists() and title_wav.exists() and title_hash_file.exists() and title_hash_file.read_text(encoding="utf-8") == title_key):
        _render_static_plate_playwright(title_html, title_png)
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(fps), "-t", f"{title_dur:.2f}",
                "-i", str(title_png),
                "-vf", f"scale={width}:{height}:flags=bicubic,fade=t=in:st=0:d=0.45,fade=t=out:st={title_dur - 0.45:.2f}:d=0.45",
                "-c:v", encoder, "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-an", str(title_mp4),
            ],
            check=True,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", f"{title_dur:.2f}",
                "-i", "anullsrc=r=48000:cl=stereo", "-c:a", "pcm_s16le", str(title_wav),
            ],
            check=True,
        )
        title_hash_file.write_text(title_key, encoding="utf-8")

    # 3. Matching Closing Branding & Credits Sequence (10.0s)
    closing_dur = float(spec["durations_sec"].get("closing_credits", 10.0))
    closing_png = out_brand_dir / "closing_plate_4k.png"
    closing_mp4 = out_brand_dir / f"closing_{width}x{height}.mp4"
    closing_wav = out_brand_dir / "closing_audio.wav"
    top_sources = " · ".join(s["title"] for s in sources[:3])
    closing_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: radial-gradient(ellipse 70% 65% at 50% 45%, #1f2120 0%, #151719 72%, #0e1012 100%);
    color: #f5f5f7;
    font-family: "Barlow", sans-serif;
    padding: 90px 130px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .lockup {{
    display: flex; align-items: center; gap: 36px; padding-bottom: 42px;
    border-bottom: 1px solid rgba(255,255,255,0.14);
  }}
  .divider {{
    width: 2px; height: 96px;
    background: linear-gradient(180deg, rgba(170,176,184,0.2), #adb3ba, rgba(170,176,184,0.2));
  }}
  .red-pill {{
    width: 28px; height: 22px; background: #c0101a; transform: skewX(-23deg); margin-bottom: 10px;
  }}
  .wordmark {{ font-size: 46px; letter-spacing: 0.03em; }}
  .wordmark b {{ font-weight: 800; }}
  .wordmark span {{ font-weight: 300; color: #c4cad4; margin-left: 10px; }}
  .subtag {{ font-size: 18px; color: #9ea4ac; margin-top: 6px; }}
  .credits-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 48px; margin: 36px 0; }}
  .box h3 {{
    font-family: "Barlow Semi Condensed", "Barlow", sans-serif;
    font-size: 17px; letter-spacing: 0.16em; text-transform: uppercase; color: #c0101a; margin-bottom: 12px;
  }}
  .box p {{ font-size: 21px; line-height: 1.55; color: #c8ced6; }}
  .disclaimer {{
    padding: 24px 28px;
    border-left: 4px solid #c0101a;
    background: rgba(255,255,255,0.035);
    font-size: 19px; line-height: 1.5; color: #a7adb5;
  }}
  .ep-badge {{
    font-family: "Barlow Semi Condensed", "Barlow", sans-serif;
    font-size: 18px; letter-spacing: 0.14em; color: #8c929a; margin-top: 18px;
  }}
</style></head>
<body>
  <div class="lockup">
    <svg viewBox="0 0 360 190" width="210" height="110">
      <g transform="skewX(-17) translate(32, 12)">
        <path fill="#F5F5F7" d="M 102 36 H 176 L 169 68 H 104 C 79 68 64 86 64 110 C 64 134 78 152 104 152 H 136 L 143 122 H 106 L 112 94 H 184 L 166 184 H 96 C 46 184 22 152 22 110 C 22 66 52 36 102 36 Z"/>
        <path fill="#F5F5F7" d="M 198 36 H 346 L 339 68 H 284 L 259 184 H 217 L 242 68 H 191 Z"/>
      </g>
    </svg>
    <div class="divider"></div>
    <div>
      <div class="red-pill"></div>
      <div class="wordmark"><b>PORSCHE GT</b><span>INTEL</span></div>
      <div class="subtag">The Intelligence Behind the GT Market · GT Intel Studio</div>
    </div>
  </div>

  <div class="credits-grid">
    <div class="box">
      <h3>Primary Manufacturer Sources</h3>
      <p>Dr. Ing. h.c. F. Porsche AG Press Releases &amp; Official Engineering Archives.<br/>{top_sources}</p>
    </div>
    <div class="box">
      <h3>Production &amp; Provenance</h3>
      <p>GT Intel Factory Archive — Episode {ep_code}<br/>{variant['official_name']} ({job['model_year']}) · All specifications cross-verified against factory records.</p>
    </div>
  </div>

  <div>
    <div class="disclaimer">
      <strong>Independent Publication Notice:</strong> {spec['disclaimer']}
    </div>
    <div class="ep-badge">ARCHIVE RECORD · EPISODE {ep_code} · © GT INTEL STUDIO</div>
  </div>
</body></html>"""
    closing_hash_file = closing_mp4.with_suffix(".hash")
    closing_key = sha256_text(f"{TYPOGRAPHY_VERSION}|{closing_html}|{width}x{height}|{fps}|{closing_dur}")[:16]
    if not (closing_mp4.exists() and closing_wav.exists() and closing_hash_file.exists() and closing_hash_file.read_text(encoding="utf-8") == closing_key):
        _render_static_plate_playwright(closing_html, closing_png)
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(fps), "-t", f"{closing_dur:.2f}",
                "-i", str(closing_png),
                "-vf", f"scale={width}:{height}:flags=bicubic,fade=t=in:st=0:d=0.6,fade=t=out:st={closing_dur - 0.8:.2f}:d=0.8",
                "-c:v", encoder, "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-an", str(closing_mp4),
            ],
            check=True,
        )
        # Build gentle 10.0s closing sonic resolve from canonical 4s sonic signature centered & attenuated
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(assets_map["sonic_4s"]),
                "-af", f"adelay=400|400,apad=whole_dur={closing_dur:.2f},volume=-7dB,afade=t=in:st=0:d=0.4,afade=t=out:st={closing_dur - 1.5:.2f}:d=1.5",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(closing_wav),
            ],
            check=True,
        )
        closing_hash_file.write_text(closing_key, encoding="utf-8")

    # Extract clean WAV track of central brand intro so audio crossfading is lossless PCM before master loudnorm
    brand_intro_wav = out_brand_dir / "brand_intro_audio.wav"
    if not brand_intro_wav.exists() or brand_intro_wav.stat().st_mtime < brand_intro_clip.stat().st_mtime:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(brand_intro_clip), "-vn",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(brand_intro_wav),
            ],
            check=True,
        )

    return {
        "episode_code": ep_code,
        "has_authentic_engine_audio": has_authentic_engine_audio,
        "cold_open_video": str(cold_open_mp4),
        "cold_open_audio": str(cold_open_wav),
        "cold_open_dur": cold_open_dur,
        "brand_intro_video": str(brand_intro_clip),
        "brand_intro_audio": str(brand_intro_wav),
        "brand_intro_dur": 10.0,
        "title_video": str(title_mp4),
        "title_audio": str(title_wav),
        "title_dur": title_dur,
        "closing_video": str(closing_mp4),
        "closing_audio": str(closing_wav),
        "closing_dur": closing_dur,
        "trailer_sting_video": str(trailer_sting_clip),
        "trailer_sting_dur": 4.0,
        "intro_offset_sec": round(cold_open_dur + 10.0 + title_dur, 3),
        "disclaimer": spec["disclaimer"],
    }
