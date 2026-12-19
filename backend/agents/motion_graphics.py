"""Agent 6 — Motion Graphics Engineer: deterministic 4K engineering plates, HUD overlays, and animated charts."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from backend.core.config import GRAPHICS_CACHE_DIR, load_visual_identity
from backend.core.security import sha256_text

from backend.core.typography import (FONT_SANS, FONT_BOLD, FONT_INST as FONT_MONO,
                                     FONT_INST_BOLD as FONT_MONO_BOLD, FONT_DIR,
                                     FACE_FILES, TYPOGRAPHY_VERSION)


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def _scale_factor(width: int) -> float:
    return width / 1920.0


def render_hud_overlay(
    scene: dict[str, Any],
    width: int,
    height: int,
    out_png: Path,
) -> Path:
    """Render crisp RGBA engineering HUD overlay (chapter badge, callout specs, source footer)."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    s = _scale_factor(width)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    vi = load_visual_identity()["palette"]

    margin_x = int(72 * s)
    margin_y = int(52 * s)

    # Subtle top & bottom gradient scrims for guaranteed legibility over bright photography
    for y in range(int(170 * s)):
        alpha = int(165 * (1.0 - y / (170 * s)))
        draw.line([(0, y), (width, y)], fill=(12, 12, 14, alpha))
    for y in range(height - int(150 * s), height):
        frac = (y - (height - int(150 * s))) / (150 * s)
        alpha = int(185 * frac)
        draw.line([(0, y), (width, y)], fill=(12, 12, 14, alpha))

    # Top-left: Guards Red bar + Series + Chapter Title
    bar_w = max(4, int(5 * s))
    bar_h = int(64 * s)
    draw.rectangle(
        [margin_x, margin_y, margin_x + bar_w, margin_y + bar_h],
        fill=(200, 16, 46, 255),
    )
    f_series = _font(FONT_MONO_BOLD, max(12, int(17 * s)))
    f_chap = _font(FONT_BOLD, max(16, int(28 * s)))
    draw.text(
        (margin_x + int(18 * s), margin_y + int(2 * s)),
        f"GT INTEL FACTORY ARCHIVE  ·  CH {scene['chapter_number']:02d}",
        font=f_series,
        fill=(161, 161, 166, 255),
    )
    draw.text(
        (margin_x + int(18 * s), margin_y + int(28 * s)),
        scene["chapter_title"].upper(),
        font=f_chap,
        fill=(245, 245, 247, 255),
    )

    # Top-right: Transmission & Model Year provenance badge
    badge_txt = scene.get("graphic_overlays", {}).get("badge_text", "2019 · 6-SPEED MANUAL")
    f_badge = _font(FONT_MONO_BOLD, max(12, int(18 * s)))
    bbox = draw.textbbox((0, 0), badge_txt, font=f_badge)
    bw = (bbox[2] - bbox[0]) + int(34 * s)
    bh = (bbox[3] - bbox[1]) + int(20 * s)
    bx0 = width - margin_x - bw
    by0 = margin_y + int(6 * s)
    draw.rounded_rectangle(
        [bx0, by0, bx0 + bw, by0 + bh],
        radius=int(6 * s),
        fill=(18, 18, 22, 220),
        outline=(200, 16, 46, 200) if "PDK" in badge_txt else (255, 255, 255, 65),
        width=max(1, int(2 * s)),
    )
    draw.text(
        (bx0 + int(17 * s), by0 + int(8 * s)),
        badge_txt,
        font=f_badge,
        fill=(245, 245, 247, 255),
    )

    # Optional Right-Side Engineering Callout Card (tabular numbers) — omitted on full-screen technical plates/charts to prevent overlap
    annots = [] if scene.get("graphic_mode") in ("power_torque_curve", "airflow_schematic", "brake_comparison", "spec_comparison", "spec_summary", "dimension_blueprint") else (scene.get("technical_annotations") or [])
    if annots:
        card_w = int(580 * s)
        row_h = int(48 * s)
        card_h = int(54 * s) + len(annots) * row_h
        cx0 = width - margin_x - card_w
        cy0 = margin_y + int(104 * s)
        draw.rounded_rectangle(
            [cx0, cy0, cx0 + card_w, cy0 + card_h],
            radius=int(8 * s),
            fill=(14, 14, 18, 226),
            outline=(255, 255, 255, 48),
            width=max(1, int(1.5 * s)),
        )
        draw.rectangle([cx0, cy0, cx0 + card_w, cy0 + int(4 * s)], fill=(200, 16, 46, 255))
        f_hdr = _font(FONT_MONO_BOLD, max(11, int(15 * s)))
        f_lbl = _font(FONT_SANS, max(12, int(18 * s)))
        f_val = _font(FONT_MONO_BOLD, max(13, int(20 * s)))
        draw.text(
            (cx0 + int(20 * s), cy0 + int(16 * s)),
            "VERIFIED TECHNICAL SPECIFICATION",
            font=f_hdr,
            fill=(161, 161, 166, 255),
        )
        for idx, item in enumerate(annots[:5]):
            ry = cy0 + int(48 * s) + idx * row_h
            draw.line(
                [(cx0 + int(18 * s), ry), (cx0 + card_w - int(18 * s), ry)],
                fill=(255, 255, 255, 28),
                width=1,
            )
            lbl = str(item.get("label", ""))
            val = str(item.get("value", ""))
            draw.text((cx0 + int(20 * s), ry + int(12 * s)), lbl, font=f_lbl, fill=(205, 205, 212, 255))
            vb = draw.textbbox((0, 0), val, font=f_val)
            vw = vb[2] - vb[0]
            draw.text(
                (cx0 + card_w - int(20 * s) - vw, ry + int(11 * s)),
                val,
                font=f_val,
                fill=(245, 245, 247, 255),
            )

    # Bottom-left: Attribution & Source Citation Micro-Footer
    cite_txt = scene.get("graphic_overlays", {}).get("citation_text", "Porsche AG Press Archive")
    f_cite = _font(FONT_MONO, max(11, int(15 * s)))
    footer = f"SOURCE: {cite_txt}   |   IMAGERY: © DR. ING. H.C. F. PORSCHE AG"
    draw.text(
        (margin_x, height - int(46 * s)),
        footer,
        font=f_cite,
        fill=(185, 185, 192, 235),
    )

    img.save(out_png, format="PNG")
    return out_png


@matplotlib.rc_context(rc={"font.family": "Barlow"})
def generate_power_torque_chart(width: int, height: int, out_dir: Path) -> tuple[Path, Path]:
    """Generate publication-grade 4K Power & Torque chart base + animated curve overlay PNG."""
    out_dir.mkdir(parents=True, exist_ok=True)
    base_png = out_dir / f"power_torque_base_{width}x{height}_{TYPOGRAPHY_VERSION}.png"
    curve_png = out_dir / f"power_torque_curve_{width}x{height}_{TYPOGRAPHY_VERSION}.png"
    if base_png.exists() and curve_png.exists():
        return base_png, curve_png

    from matplotlib import font_manager
    for _, _, filename in FACE_FILES:
        font_manager.fontManager.addfont(str(FONT_DIR / filename))
    dpi = 160
    fig_w, fig_h = width / dpi, height / dpi
    rpm = np.linspace(1500, 8000, 300)

    # Characteristic NA 4.0L flat-six profile anchored strictly to Porsche's published figures:
    # 420 Nm plateau between 5,000 and 6,800 rpm; 420 PS (309 kW) peak at 7,600 rpm; 8,000 rpm limit.
    torque = np.piecewise(
        rpm,
        [rpm < 5000, (rpm >= 5000) & (rpm <= 6800), rpm > 6800],
        [
            lambda r: 300 + 120 * np.sin(((r - 1500) / 3500) * (math.pi / 2)),
            lambda r: np.full_like(r, 420.0),
            lambda r: 420.0 - 33.0 * ((r - 6800) / 1200.0) ** 1.15,
        ],
    )
    # Power (PS) = Torque (Nm) * rpm / 7023.5 (with smooth top-end calibration hitting 420 PS @ 7,600 rpm)
    power_ps = (torque * rpm) / 7023.5
    # Calibrate peak smoothly at 7,600 rpm = 420 PS
    scale_peak = 420.0 / float(np.max(power_ps))
    power_ps = power_ps * scale_peak

    # 981 GT4 baseline (385 PS @ 7,400 rpm, 7,800 rpm max) for comparative context
    rpm_981 = np.linspace(1500, 7800, 260)
    tq_981 = np.piecewise(
        rpm_981,
        [rpm_981 < 4750, (rpm_981 >= 4750) & (rpm_981 <= 6000), rpm_981 > 6000],
        [
            lambda r: 290 + 130 * np.sin(((r - 1500) / 3250) * (math.pi / 2)),
            lambda r: np.full_like(r, 420.0),
            lambda r: 420.0 - 52.0 * ((r - 6000) / 1800.0) ** 1.1,
        ],
    )
    ps_981 = (tq_981 * rpm_981) / 7023.5
    ps_981 = ps_981 * (385.0 / float(np.max(ps_981)))

    # 1. Base grid & annotations
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=dpi, facecolor="#0C0C0E")
    ax.set_facecolor("#121216")
    ax.set_xlim(1500, 8200)
    ax.set_ylim(0, 480)
    ax.grid(True, color="#2A2A32", linestyle="-", linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color("#3A3A44")
    ax.tick_params(colors="#A1A1A6", labelsize=12)
    ax.set_xlabel("ENGINE SPEED (RPM)  —  ILLUSTRATIVE CURVE ANCHORED TO PORSCHE AG PUBLISHED PEAKS", color="#A1A1A6", fontsize=12, labelpad=12)
    ax.set_ylabel("OUTPUT (PS) / TORQUE (Nm)", color="#A1A1A6", fontsize=12, labelpad=12)
    ax.set_title(
        "982 718 CAYMAN GT4 — 3,995 cc NATURALLY ASPIRATED FLAT-SIX",
        color="#F5F5F7",
        fontsize=18,
        fontweight="bold",
        loc="left",
        pad=18,
    )
    ax.axvline(8000, color="#C8102E", linestyle=":", linewidth=1.6, alpha=0.85)
    ax.text(7950, 455, "8,000 RPM LIMIT", color="#E3263C", fontsize=11, ha="right", fontweight="bold")
    ax.axvspan(5000, 6800, color="#D4AF37", alpha=0.08)
    ax.text(5900, 445, "420 Nm PLATEAU (5,000–6,800 RPM)", color="#D4AF37", fontsize=10.5, ha="center", fontweight="bold")
    plt.subplots_adjust(left=0.09, right=0.94, top=0.84, bottom=0.14)
    fig.savefig(base_png, dpi=dpi, facecolor="#0C0C0E")
    plt.close(fig)

    # 2. Transparent curve overlay (for smooth left-to-right sweep reveal in FFmpeg)
    fig2, ax2 = plt.subplots(figsize=(fig_w, fig_h), dpi=dpi)
    fig2.patch.set_alpha(0.0)
    ax2.patch.set_alpha(0.0)
    ax2.set_xlim(1500, 8200)
    ax2.set_ylim(0, 480)
    ax2.axis("off")
    ax2.plot(rpm_981, ps_981, color="#8E9299", linestyle="--", linewidth=2.4, label="981 GT4 3.8L (385 PS)")
    ax2.plot(rpm, torque, color="#D4AF37", linewidth=3.4, label="982 GT4 Torque (420 Nm)")
    ax2.plot(rpm, power_ps, color="#C8102E", linewidth=4.2, label="982 GT4 Power (420 PS / 309 kW)")
    ax2.scatter([7600], [420], color="#FFFFFF", edgecolor="#C8102E", s=90, zorder=5)
    ax2.text(7560, 428, "420 PS @ 7,600 rpm", color="#F5F5F7", fontsize=11.5, fontweight="bold", ha="right")
    leg = ax2.legend(loc="upper left", frameon=True, facecolor="#141418", edgecolor="#3A3A44", labelcolor="#F5F5F7", fontsize=11)
    plt.subplots_adjust(left=0.09, right=0.94, top=0.84, bottom=0.14)
    fig2.savefig(curve_png, dpi=dpi, transparent=True)
    plt.close(fig2)
    return base_png, curve_png


def generate_technical_plate(
    mode: str,
    scene: dict[str, Any],
    width: int,
    height: int,
    out_png: Path,
) -> Path:
    """Render deterministic technical graphic plate (airflow, brakes, dimensions, gear ratios, comparison, circuit)."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    s = _scale_factor(width)
    img = Image.new("RGBA", (width, height), (12, 12, 14, 255))
    draw = ImageDraw.Draw(img)

    # Blueprint grid lines
    step = int(80 * s)
    for x in range(0, width, step):
        draw.line([(x, 0), (x, height)], fill=(255, 255, 255, 10), width=1)
    for y in range(0, height, step):
        draw.line([(0, y), (width, y)], fill=(255, 255, 255, 10), width=1)

    f_title = _font(FONT_BOLD, max(20, int(40 * s)))
    f_sub = _font(FONT_MONO_BOLD, max(12, int(20 * s)))
    f_body = _font(FONT_SANS, max(13, int(24 * s)))
    f_mono = _font(FONT_MONO_BOLD, max(14, int(24 * s)))

    mx = int(110 * s)
    my = int(140 * s)

    if mode == "airflow_schematic":
        draw.text((mx, my), "AERODYNAMIC ARCHITECTURE — EXPLANATORY ILLUSTRATION", font=f_title, fill=(245, 245, 247, 255))
        draw.text((mx, my + int(54 * s)), "NOT A CFD SIMULATION  ·  DATA GROUNDED IN PORSCHE AG JULY 2019 PRESS KIT", font=f_sub, fill=(200, 16, 46, 255))
        # Draw schematic mid-engine silhouette & key aero zones
        cx, cy = int(width * 0.50), int(height * 0.56)
        pts = [
            (cx - int(560 * s), cy + int(70 * s)),
            (cx - int(530 * s), cy + int(10 * s)),
            (cx - int(320 * s), cy - int(35 * s)),
            (cx - int(90 * s), cy - int(145 * s)),
            (cx + int(220 * s), cy - int(140 * s)),
            (cx + int(490 * s), cy - int(45 * s)),
            (cx + int(540 * s), cy + int(45 * s)),
            (cx + int(520 * s), cy + int(80 * s)),
        ]
        draw.polygon(pts, outline=(245, 245, 247, 220), fill=(26, 26, 32, 230))
        # Fixed rear wing
        draw.polygon(
            [
                (cx + int(430 * s), cy - int(145 * s)),
                (cx + int(565 * s), cy - int(158 * s)),
                (cx + int(560 * s), cy - int(132 * s)),
                (cx + int(425 * s), cy - int(124 * s)),
            ],
            fill=(200, 16, 46, 230),
        )
        # Callout boxes
        cards = [
            (mx, int(height * 0.28), "FRONT SPLITTER & AIR CURTAINS", "Calms airflow across front wheel arches; balances rear downforce"),
            (mx, int(height * 0.72), "UNDERBODY & ARCH REAR SILENCER", "Single-chamber twin-branch silencer clears space for functional diffuser"),
            (int(width * 0.63), int(height * 0.25), "FIXED REAR WING (+20% EFFICIENCY)", "+12 kg extra downforce at 200 km/h vs 981 GT4"),
            (int(width * 0.63), int(height * 0.72), "REAR DIFFUSER (~30% REAR DOWNFORCE)", "+50% total vehicle downforce at unchanged aerodynamic drag"),
        ]
        for bx, by, h_txt, b_txt in cards:
            draw.rounded_rectangle([bx, by, bx + int(560 * s), by + int(118 * s)], radius=int(8 * s), fill=(20, 20, 26, 235), outline=(200, 16, 46, 170), width=2)
            draw.text((bx + int(20 * s), by + int(18 * s)), h_txt, font=f_sub, fill=(245, 245, 247, 255))
            draw.text((bx + int(20 * s), by + int(56 * s)), b_txt, font=_font(FONT_SANS, max(12, int(19 * s))), fill=(195, 195, 204, 255))

    elif mode == "brake_comparison":
        draw.text((mx, my), "BRAKING ARCHITECTURE — STEEL COMPOSITE VS OPTIONAL PCCB", font=f_title, fill=(245, 245, 247, 255))
        draw.text((mx, my + int(54 * s)), "ALUMINIUM MONOBLOC FIXED CALLIPERS (6-PISTON FRONT / 4-PISTON REAR)", font=f_sub, fill=(200, 16, 46, 255))
        cols = [
            ("STANDARD GREY CAST-IRON COMPOSITE", (200, 16, 46, 255), ["Front Discs: 380 mm cross-drilled, internally vented", "Rear Discs: 380 mm cross-drilled, internally vented", "Callipers: Red 6-piston front / 4-piston rear monobloc", "Rotor Hubs: Lightweight aluminium bells"]),
            ("OPTIONAL PORSCHE CERAMIC COMPOSITE (PCCB)", (212, 175, 55, 255), ["Front Discs: 410 mm ceramic composite", "Rear Discs: 390 mm ceramic composite", "Callipers: Yellow 6-piston front / 4-piston rear monobloc", "Mass Advantage: ~50% lighter rotors vs cast-iron"]),
        ]
        for idx, (ctitle, accent, lines) in enumerate(cols):
            bx = mx + idx * int(860 * s)
            by = int(height * 0.28)
            bw, bh = int(800 * s), int(500 * s)
            draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=int(10 * s), fill=(22, 22, 27, 245), outline=accent, width=3)
            draw.text((bx + int(32 * s), by + int(32 * s)), ctitle, font=f_sub, fill=accent)
            for li, line in enumerate(lines):
                draw.text((bx + int(32 * s), by + int(110 * s + li * 74 * s)), f"•  {line}", font=f_body, fill=(235, 235, 240, 255))

    elif mode in ("spec_comparison", "spec_summary", "dimension_blueprint"):
        draw.text((mx, my), "982 718 CAYMAN GT4 — VERIFIED ENGINEERING SPECIFICATION MATRIX", font=f_title, fill=(245, 245, 247, 255))
        draw.text((mx, my + int(54 * s)), "EXPLICIT ISOLATION OF 2019 LAUNCH MANUAL VS 2020 PDK EVOLUTION", font=f_sub, fill=(200, 16, 46, 255))
        rows = [
            ("PARAMETER", "981 GT4 (2015)", "982 GT4 MANUAL (2019)", "982 GT4 PDK (SEPT 2020)"),
            ("Engine Displacement", "3,800 cc", "3,995 cc (9A2 Evo)", "3,995 cc (9A2 Evo)"),
            ("Max Power", "385 PS (283 kW)", "420 PS (309 kW / 414 bhp)", "420 PS (309 kW / 414 bhp)"),
            ("Max Torque", "420 Nm", "420 Nm (5,000–6,800 rpm)", "430 Nm (5,500 rpm)"),
            ("Max Engine Speed", "7,800 rpm", "8,000 rpm", "8,000 rpm"),
            ("0–100 km/h (0–62 mph)", "4.4 s", "4.4 s", "3.9 s"),
            ("Top Speed", "295 km/h (183 mph)", "304 km/h (189 mph)", "302 km/h (188 mph)"),
            ("Unladen Weight (DIN)", "1,340 kg", "1,420 kg", "1,450 kg"),
            ("Nürburgring Nordschleife", "7:40 (20.6 km)", "7:28 est. (-12s vs 981)", "Not separately published"),
        ]
        ty = int(height * 0.25)
        col_x = [mx, mx + int(450 * s), mx + int(820 * s), mx + int(1240 * s)]
        for r_idx, row in enumerate(rows):
            y0 = ty + r_idx * int(62 * s)
            bg = (34, 34, 42, 240) if r_idx == 0 else ((20, 20, 25, 220) if r_idx % 2 == 1 else (16, 16, 20, 220))
            draw.rectangle([mx, y0, width - mx, y0 + int(56 * s)], fill=bg)
            for c_idx, cell in enumerate(row):
                col = (200, 16, 46, 255) if (r_idx == 0 and c_idx == 2) else ((245, 245, 247, 255) if r_idx == 0 else (225, 225, 232, 255))
                draw.text((col_x[c_idx] + int(14 * s), y0 + int(14 * s)), cell, font=f_sub if r_idx == 0 else f_mono if c_idx >= 1 else f_body, fill=col)

    else:
        # Title dossier or generic precision plate
        draw.text((mx, int(height * 0.34)), scene["title"].upper() if "title" in scene else "PORSCHE 718 CAYMAN GT4 (982)", font=_font(FONT_BOLD, max(24, int(52 * s))), fill=(245, 245, 247, 255))
        draw.rectangle([mx, int(height * 0.43), mx + int(220 * s), int(height * 0.43) + max(4, int(6 * s))], fill=(200, 16, 46, 255))
        draw.text((mx, int(height * 0.47)), scene["chapter_title"], font=f_title, fill=(210, 210, 218, 255))
        draw.text((mx, int(height * 0.55)), "GT INTEL FACTORY ARCHIVE  ·  SOURCE-VERIFIED ENGINEERING DOCUMENTARY", font=f_sub, fill=(161, 161, 166, 255))

    img.save(out_png, format="PNG")
    return out_png


def prepare_scene_graphics(
    scene: dict[str, Any],
    width: int,
    height: int,
) -> dict[str, Any]:
    """Generate and cache all graphic overlays or animated chart inputs for a storyboard scene."""
    GRAPHICS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = sha256_text(
        f"{TYPOGRAPHY_VERSION}|{scene['scene_id']}|{scene.get('graphic_mode')}|{scene.get('chapter_title')}|{scene.get('technical_annotations')}|{width}x{height}"
    )[:16]
    hud_png = GRAPHICS_CACHE_DIR / f"hud_{scene['scene_id']}_{key}.png"
    if not hud_png.exists():
        render_hud_overlay(scene, width, height, hud_png)

    gmode = scene.get("graphic_mode")
    result: dict[str, Any] = {"hud_png": str(hud_png), "graphic_mode": gmode}

    if gmode == "power_torque_curve":
        base_png, curve_png = generate_power_torque_chart(width, height, GRAPHICS_CACHE_DIR)
        result["chart_base_png"] = str(base_png)
        result["chart_curve_png"] = str(curve_png)
    elif gmode in ("airflow_schematic", "brake_comparison", "spec_comparison", "spec_summary", "dimension_blueprint"):
        plate_png = GRAPHICS_CACHE_DIR / f"plate_{gmode}_{width}x{height}_{key}.png"
        if not plate_png.exists():
            generate_technical_plate(gmode, scene, width, height, plate_png)
        result["plate_png"] = str(plate_png)

    return result
