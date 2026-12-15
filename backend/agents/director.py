"""Agent 5 — Documentary Director: converts verified script into a timed visual storyboard."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.core.db import get_conn, rows_to_dicts


def _split_into_beats(text: str, target_words_per_beat: int = 24) -> list[str]:
    """Split a narration paragraph into natural 6-11 second shot beats along sentence boundaries."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    beats: list[str] = []
    cur: list[str] = []
    cur_words = 0
    for s in sentences:
        w = len(s.split())
        if cur and (cur_words + w) > target_words_per_beat:
            beats.append(" ".join(cur))
            cur = [s]
            cur_words = w
        else:
            cur.append(s)
            cur_words += w
    if cur:
        beats.append(" ".join(cur))
    return beats


def _pick_asset_for_subject(
    subject: str,
    chapter_num: int,
    assets: list[dict[str, Any]],
    last_asset_id: str | None,
    usage_counts: dict[str, int],
) -> dict[str, Any] | None:
    """Match the best verified Porsche photo or engineering illustration while avoiding consecutive repetition."""
    usable = [a for a in assets if a["permission_status"] == "verified_press_archive"]
    if not usable:
        return None

    def _score(a: dict[str, Any]) -> tuple[int, int, int, float]:
        # Higher score is better
        subj_match = 3 if subject in a["technical_subject"] or a["technical_subject"] in subject else 0
        # Prefer engineering illustrations when discussing engine/aero/chassis/brakes
        is_eng_topic = subject in ("engine", "engine_architecture", "aerodynamics", "chassis", "brakes_wheels_tyres", "dimensions_weight")
        illus_bonus = 2 if (is_eng_topic and a["asset_type"] == "engineering_illustration") else 0
        if subject == "performance_launch" and a["asset_type"] == "circuit_map":
            illus_bonus = 3
        try:
            chaps = json.loads(a["relevant_chapters"])
        except Exception:
            chaps = []
        chap_match = 1 if chapter_num in chaps else 0
        not_last = 1 if a["asset_id"] != last_asset_id else -5
        low_reuse = -usage_counts.get(a["asset_id"], 0) * 2
        return (not_last, subj_match + illus_bonus + chap_match, low_reuse, float(a["quality_score"]))

    chosen = max(usable, key=_score)
    usage_counts[chosen["asset_id"]] = usage_counts.get(chosen["asset_id"], 0) + 1
    return chosen


def run_director(
    script: dict[str, Any],
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Build a complete timed storyboard with shot pacing, framing, graphic overlays, and asset links."""
    variant_slug = script["variant_slug"]
    with get_conn(db_path) as conn:
        assets = rows_to_dicts(
            conn.execute(
                "SELECT * FROM assets WHERE variant_slug = ? AND permission_status = 'verified_press_archive' ORDER BY quality_score DESC",
                (variant_slug,),
            ).fetchall()
        )
    if not assets:
        raise RuntimeError(f"No verified usable assets in library for {variant_slug}; run Agent 2 first.")

    scenes: list[dict[str, Any]] = []
    usage_counts: dict[str, int] = {}
    last_asset_id: str | None = None
    cursor_sec = 0.0
    scene_idx = 0

    camera_moves = ["slow_push_in", "slow_pull_out", "pan_left_to_right", "pan_right_to_left", "static_hold"]

    for ch in script.get("chapters", []):
        ch_num = ch["chapter_number"]
        ch_title = ch["title"]

        for p_idx, para in enumerate(ch.get("paragraphs", [])):
            beats = _split_into_beats(para["narration"], target_words_per_beat=22)
            for b_idx, beat_text in enumerate(beats):
                scene_idx += 1
                sid = f"scn_{ch_num:02d}_{scene_idx:03d}"
                # Estimate initial duration (~130 wpm + transition breathing room)
                est_dur = max(4.5, round((len(beat_text.split()) / 2.15) + 0.9, 2))
                asset = _pick_asset_for_subject(
                    para.get("technical_subject", "general"),
                    ch_num,
                    assets,
                    last_asset_id,
                    usage_counts,
                )
                last_asset_id = asset["asset_id"] if asset else None
                fallback = next((a for a in assets if a["asset_id"] != last_asset_id), asset)

                use_graphic = para.get("graphic_mode") if b_idx == 0 else None
                is_first_of_ch = p_idx == 0 and b_idx == 0
                cam = "static_hold" if use_graphic or (asset and asset["asset_type"] == "engineering_illustration") else camera_moves[scene_idx % 4]

                overlay_specs = para.get("callout_specs", []) if b_idx == 0 else []
                scenes.append(
                    {
                        "scene_id": sid,
                        "chapter_number": ch_num,
                        "chapter_title": ch_title,
                        "is_chapter_opening": is_first_of_ch,
                        "start_sec": round(cursor_sec, 3),
                        "end_sec": round(cursor_sec + est_dur, 3),
                        "estimated_duration_sec": est_dur,
                        "narration": beat_text,
                        "paragraph_id": para["paragraph_id"],
                        "fact_ids": para["fact_ids"],
                        "source_ids": para["source_ids"],
                        "source_citations": para["source_citations"],
                        "model_year": para["model_year"],
                        "transmission_variant": para["transmission_variant"],
                        "technical_subject": para.get("technical_subject", "general"),
                        "asset_ids": [asset["asset_id"]] if asset else [],
                        "asset_path": (asset.get("derived_path") or asset.get("original_path")) if asset else None,
                        "asset_type": asset["asset_type"] if asset else "graphic",
                        "fallback_asset_id": fallback["asset_id"] if fallback else None,
                        "fallback_asset_path": (fallback.get("derived_path") or fallback.get("original_path")) if fallback else None,
                        "camera_movement": cam,
                        "crop_framing": "center_16_9_fit" if (asset and asset["asset_type"] == "engineering_illustration") else "full_bleed_16_9",
                        "graphic_mode": use_graphic,
                        "graphic_overlays": {
                            "show_chapter_plate": is_first_of_ch,
                            "show_lower_third_citation": True,
                            "citation_text": (para["source_citations"][0] if para.get("source_citations") else "Porsche AG Archive"),
                            "badge_text": "2020 PDK EVOLUTION" if ch.get("is_pdk_evolution") else f"{para['model_year']} · 6-SPEED MANUAL" if para["transmission_variant"] == "manual_6" else para["transmission_variant"].upper(),
                        },
                        "technical_annotations": overlay_specs,
                        "animation_instructions": f"Deterministic {use_graphic or cam} at 25 fps; subtle fade transitions (0.4s)",
                        "transition": "crossfade_0.4s" if scene_idx > 1 else "fade_in_0.6s",
                        "audio_instructions": "British English narration (-14 LUFS master); subtle harmonic bed ducked -24 dB",
                        "caption_requirements": "Burn-in disabled on master; sidecar SRT + WebVTT aligned to exact sentence timings",
                    }
                )
                cursor_sec += est_dur

    return {
        "schema_version": "1.0.0",
        "title": script["title"],
        "series": script["series"],
        "episode_number": script["episode_number"],
        "variant_slug": variant_slug,
        "total_scenes": len(scenes),
        "estimated_total_duration_sec": round(cursor_sec, 2),
        "scenes": scenes,
    }
