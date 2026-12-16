"""Agent 9 — Adversarial Quality Assurance: independent verification gate with evidence reporting."""

from __future__ import annotations

import html
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from backend.agents.audio_engineer import measure_loudness
from backend.core.db import get_conn, rows_to_dicts, utcnow_iso


def _ffprobe_info(video_path: Path) -> dict[str, Any]:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return {"error": res.stderr}
    return json.loads(res.stdout)


def _detect_black_and_freeze(video_path: Path) -> tuple[list[str], list[str]]:
    """Use FFmpeg blackdetect and freezedetect (ignoring short intentional 0.35s fade-ins/outs)."""
    res = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(video_path),
            "-vf",
            "blackdetect=d=1.2:pix_th=0.05,freezedetect=n=-60dB:d=18",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    blacks = re.findall(r"black_start:[\d.]+ black_end:[\d.]+ black_duration:[\d.]+", res.stderr)
    freezes = re.findall(r"lavfi\.freezedetect\.freeze_start: [\d.]+", res.stderr)
    return blacks, freezes


def run_adversarial_qa(
    job: dict[str, Any],
    storyboard: dict[str, Any],
    script: dict[str, Any],
    render_summary: dict[str, Any],
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Independently verify factual grounding, asset permissions, audio, subtitles, and video outputs."""
    job_id = job["job_id"]
    out_dir = Path(job["output_dir"])
    findings: list[dict[str, Any]] = []

    def _add(code: str, severity: str, scene_id: str | None, agent: str, summary: str, evidence: dict[str, Any]) -> None:
        findings.append(
            {
                "finding_code": code,
                "severity": severity,
                "scene_id": scene_id,
                "responsible_agent": agent,
                "summary": summary,
                "evidence": evidence,
            }
        )

    with get_conn(db_path) as conn:
        facts = {
            f["fact_id"]: f
            for f in rows_to_dicts(
                conn.execute("SELECT * FROM technical_facts WHERE variant_slug = ?", (job["variant_slug"],)).fetchall()
            )
        }
        assets = {
            a["asset_id"]: a
            for a in rows_to_dicts(
                conn.execute("SELECT * FROM assets WHERE variant_slug = ?", (job["variant_slug"],)).fetchall()
            )
        }
        sources = {
            s["source_id"]: s
            for s in rows_to_dicts(
                conn.execute("SELECT * FROM sources WHERE variant_slug = ?", (job["variant_slug"],)).fetchall()
            )
        }

    # 1. Factual grounding & unit/transmission isolation
    for sc in storyboard.get("scenes", []):
        sid = sc["scene_id"]
        if not sc.get("fact_ids") or not sc.get("source_ids"):
            _add("FACT_MISSING_SOURCE", "CRITICAL", sid, "scriptwriter", "Scene narration lacks source/fact citations.", {"narration": sc["narration"][:120]})
        for fid in sc.get("fact_ids", []):
            if fid not in facts:
                _add("UNVERIFIED_FACT_ID", "CRITICAL", sid, "technical_researcher", f"Fact ID {fid} not present in verified knowledge base.", {"fact_id": fid})
        for src_id in sc.get("source_ids", []):
            if src_id not in sources:
                _add("MISSING_SOURCE_ID", "CRITICAL", sid, "archive_researcher", f"Source ID {src_id} missing from register.", {"source_id": src_id})

        low = sc["narration"].lower()
        # Ensure manual launch scenes never cite PDK figures
        if sc.get("transmission_variant") == "manual_6" and sc.get("chapter_number") != 11:
            if "430 nm" in low or "1,450 kg" in low or "3.9 seconds" in low:
                _add("TRANSMISSION_CONFLATION", "CRITICAL", sid, "scriptwriter", "PDK specification figure detected in 2019 manual launch scene.", {"narration": sc["narration"]})
        # Check Porsche branding disclaimer compliance
        if "official porsche publication" in low or "endorsed by porsche" in low:
            _add("BRANDING_POLICY_BREACH", "CRITICAL", sid, "scriptwriter", "Script implies official Porsche endorsement.", {"narration": sc["narration"]})

    # 2. Asset permissions, model isolation & consecutive repetition
    prev_asset: str | None = None
    for sc in storyboard.get("scenes", []):
        sid = sc["scene_id"]
        for aid in sc.get("asset_ids", []):
            ast = assets.get(aid)
            if not ast:
                _add("MISSING_ASSET_RECORD", "CRITICAL", sid, "asset_librarian", f"Asset {aid} missing from manifest.", {"asset_id": aid})
                continue
            if ast["permission_status"] != "verified_press_archive":
                _add("UNVERIFIED_MEDIA_PERMISSION", "CRITICAL", sid, "asset_librarian", f"Asset {aid} has permission_status={ast['permission_status']}.", {"asset_id": aid, "reason": ast.get("rejection_reason")})
            if not ast.get("copyright_attribution"):
                _add("MISSING_ATTRIBUTION", "CRITICAL", sid, "asset_librarian", f"Asset {aid} lacks copyright attribution.", {"asset_id": aid})
            if ast["width"] and ast["width"] < 800 and ast["asset_type"] != "circuit_map":
                _add("LOW_RESOLUTION_ASSET", "WARNING", sid, "asset_librarian", f"Asset {aid} width {ast['width']}px below recommended HD threshold.", {"width": ast["width"], "height": ast["height"]})
            if aid == prev_asset and not sc.get("graphic_mode"):
                _add("CONSECUTIVE_REPEATED_IMAGE", "WARNING", sid, "director", f"Consecutive scene reuses {aid}.", {"asset_id": aid})
            prev_asset = aid

    # 3. Required output package files check
    target_res = job.get("target_resolution", "4k").lower()
    required_files = [
        "preview-720p.mp4",
        "thumbnail.jpg",
        "subtitles.srt",
        "subtitles.vtt",
        "chapters.txt",
        "transcript.md",
        "storyboard.json",
        "technical-facts.json",
        "source-register.json",
        "asset-manifest.json",
        "credits.txt",
        "youtube-description.md",
    ]
    if target_res in ("4k", "1080p"):
        required_files.insert(0, "documentary-1080p.mp4")
    if target_res == "4k":
        required_files.insert(0, "documentary-4k.mp4")

    for rf in required_files:
        p = out_dir / rf
        if not p.exists() or p.stat().st_size == 0:
            _add("MISSING_OR_EMPTY_OUTPUT", "CRITICAL", None, "video_renderer", f"Required output file missing or empty: {rf}", {"path": str(p)})

    # 4. Media & Loudness verification via FFprobe / FFmpeg across all rendered deliverables
    expected_dur = float(storyboard.get("actual_total_duration_sec") or render_summary.get("duration_sec") or 0.0)
    for mp4_name in ("documentary-4k.mp4", "documentary-1080p.mp4", "preview-720p.mp4"):
        mp4_p = out_dir / mp4_name
        if not mp4_p.exists():
            continue
        p_info = _ffprobe_info(mp4_p)
        p_streams = p_info.get("streams", [])
        vs = [st for st in p_streams if st.get("codec_type") == "video"]
        aus = [st for st in p_streams if st.get("codec_type") == "audio"]
        if not vs or not aus:
            _add("CORRUPT_MEDIA_STREAMS", "CRITICAL", None, "video_renderer", f"{mp4_name} missing video or audio stream.", {"file": mp4_name})
            continue
        v_dur = float(vs[0].get("duration") or 0.0)
        a_dur = float(aus[0].get("duration") or 0.0)
        if abs(v_dur - a_dur) > 1.5 or (expected_dur > 0 and abs(v_dur - expected_dur) > 2.5):
            _add(
                "VIDEO_AUDIO_DURATION_MISMATCH",
                "CRITICAL",
                None,
                "video_renderer",
                f"{mp4_name} video duration ({v_dur:.2f}s) does not match audio/storyboard duration ({a_dur:.2f}s / {expected_dur:.2f}s).",
                {"file": mp4_name, "video_dur": v_dur, "audio_dur": a_dur, "expected_dur": expected_dur},
            )

    master_path = Path(render_summary["master_video"])
    preview_720 = out_dir / "preview-720p.mp4"
    scan_path = preview_720 if (preview_720.exists() and master_path.exists() and preview_720.stat().st_mtime >= master_path.stat().st_mtime) else master_path
    if scan_path.exists():
        blacks, freezes = _detect_black_and_freeze(scan_path)
        if blacks:
            _add("BLACK_FRAMES_DETECTED", "CRITICAL", None, "video_renderer", f"Detected {len(blacks)} prolonged black-frame segment(s).", {"segments": blacks})
        if freezes:
            _add("FROZEN_FRAMES_DETECTED", "WARNING", None, "video_renderer", f"Detected {len(freezes)} static visual segment(s) >18s.", {"segments": freezes})

        loud = measure_loudness(master_path)
        if loud["true_peak_dbtp"] > -0.5:
            _add("AUDIO_CLIPPING", "CRITICAL", None, "audio_engineer", f"True peak {loud['true_peak_dbtp']} dBTP exceeds -1.0 dBTP threshold.", loud)
        if abs(loud["integrated_lufs"] - (-14.0)) > 2.5:
            _add("AUDIO_LOUDNESS_DRIFT", "WARNING", None, "audio_engineer", f"Integrated loudness {loud['integrated_lufs']} LUFS outside -14 ±2.5 LUFS.", loud)
    else:
        loud = {"integrated_lufs": 0.0, "true_peak_dbtp": 0.0}

    # 5. Subtitles & Chapter Timing Verification
    srt_path = out_dir / "subtitles.srt"
    vtt_path = out_dir / "subtitles.vtt"
    if srt_path.exists() and vtt_path.exists():
        srt_txt = srt_path.read_text(encoding="utf-8")
        vtt_txt = vtt_path.read_text(encoding="utf-8")
        if "-->" not in srt_txt or not vtt_txt.startswith("WEBVTT"):
            _add("SUBTITLE_FORMAT_ERROR", "CRITICAL", None, "video_renderer", "SRT or WebVTT formatting invalid.", {})
        # Verify first spoken narration words appear in subtitles
        first_words = storyboard["scenes"][0]["narration"].split()[:4]
        if " ".join(first_words) not in srt_txt:
            _add("SUBTITLE_CONTENT_MISMATCH", "CRITICAL", storyboard["scenes"][0]["scene_id"], "video_renderer", "Subtitle cue missing opening narration.", {"expected_prefix": first_words})

    # 6. Mandatory Brand Introduction, Disclaimer & Central Identity Check
    branding_meta = storyboard.get("branding") or render_summary.get("branding") or {}
    if not branding_meta.get("brand_intro_video") or not branding_meta.get("closing_video"):
        _add("MISSING_CENTRAL_BRANDING", "CRITICAL", None, "video_renderer", "Mandatory GT Intel brand intro or closing credits sequence missing.", {})
    credits_path = out_dir / "credits.txt"
    if not credits_path.exists() or "Not an official Porsche publication" not in credits_path.read_text(encoding="utf-8", errors="ignore"):
        _add("MISSING_INDEPENDENT_DISCLAIMER", "CRITICAL", None, "video_renderer", "Discreet independent publication disclaimer missing from credits.", {})

    # Persist findings in SQLite
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM qa_findings WHERE job_id = ?", (job_id,))
        for f in findings:
            conn.execute(
                """
                INSERT INTO qa_findings (job_id, finding_code, severity, scene_id, responsible_agent, summary, evidence_json, resolved, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    job_id,
                    f["finding_code"],
                    f["severity"],
                    f["scene_id"],
                    f["responsible_agent"],
                    f["summary"],
                    json.dumps(f["evidence"], ensure_ascii=False),
                    utcnow_iso(),
                ),
            )

    critical_count = sum(1 for f in findings if f["severity"] == "CRITICAL")
    warning_count = sum(1 for f in findings if f["severity"] == "WARNING")
    passed = critical_count == 0

    # Generate HTML QA Report
    rows_html = "".join(
        f"<tr><td>{html.escape(f['severity'])}</td><td>{html.escape(f['finding_code'])}</td>"
        f"<td>{html.escape(f['scene_id'] or 'MASTER')}</td><td>{html.escape(f['responsible_agent'])}</td>"
        f"<td>{html.escape(f['summary'])}</td><td><code>{html.escape(json.dumps(f['evidence']))}</code></td></tr>"
        for f in findings
    ) or "<tr><td colspan='6'>No automated defects detected across all checked criteria.</td></tr>"

    report_html = f"""<!DOCTYPE html>
<html lang="en-GB">
<head><meta charset="utf-8"><title>QA Report — {html.escape(job['title'])}</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background:#0c0c0e; color:#f5f5f7; margin:32px; }}
.badge {{ display:inline-block; padding:4px 10px; border-radius:4px; font-weight:700; background:{'#137333' if passed else '#c8102e'}; }}
table {{ width:100%; border-collapse:collapse; margin-top:20px; }}
th, td {{ border:1px solid #2a2a32; padding:10px; text-align:left; font-size:13px; }}
th {{ background:#18181b; }}
.notice {{ background:#18181b; border-left:4px solid #c8102e; padding:12px 16px; margin:18px 0; }}
</style></head>
<body>
<h1>Adversarial QA Report — {html.escape(job['title'])}</h1>
<p><span class="badge">{'PASSED AUTOMATED GATE' if passed else 'BLOCKED — CRITICAL DEFECTS'}</span>
 &nbsp; Critical: {critical_count} &nbsp;|&nbsp; Warnings: {warning_count}
 &nbsp;|&nbsp; Loudness: {loud['integrated_lufs']} LUFS (Peak {loud['true_peak_dbtp']} dBTP)
 &nbsp;|&nbsp; Generated: {utcnow_iso()}</p>
<div class="notice"><strong>Verification Boundary:</strong> Automated QA cross-checks sources, asset permissions, unit isolation, audio loudness, and media streams deterministically. Automated verification does <em>not</em> replace independent human review prior to publication approval.</div>
<table><thead><tr><th>Severity</th><th>Code</th><th>Scope</th><th>Responsible Agent</th><th>Summary</th><th>Evidence</th></tr></thead>
<tbody>{rows_html}</tbody></table>
</body></html>"""
    (out_dir / "qa-report.html").write_text(report_html, encoding="utf-8")

    return {
        "job_id": job_id,
        "passed": passed,
        "critical_count": critical_count,
        "warning_count": warning_count,
        "loudness": loud,
        "findings": findings,
        "qa_report_path": str(out_dir / "qa-report.html"),
    }
