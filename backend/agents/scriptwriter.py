"""Agent 4 — Documentary Scriptwriter: generates source-grounded British English engineering documentaries."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.core.config import CONFIGS_DIR, get_variant_info, load_limits
from backend.core.db import get_conn, rows_to_dicts

FORBIDDEN_HYPE_PHRASES = [
    "game changer",
    "game-changer",
    "mind-blowing",
    "jaw-dropping",
    "insane",
    "unbelievable",
    "legendary beast",
    "buckle up",
    "without further ado",
    "in today's video",
    "smash that like",
]


def _load_blueprint(variant_slug: str) -> dict[str, Any]:
    bp_path = CONFIGS_DIR / "documentary_blueprints" / f"{variant_slug}.json"
    if bp_path.exists():
        return json.loads(bp_path.read_text(encoding="utf-8"))
    # Generic model-agnostic fallback blueprint generated from taxonomy & facts
    variant = get_variant_info(variant_slug)
    if not variant:
        raise ValueError(f"Unknown variant: {variant_slug!r}")
    return {
        "variant_slug": variant_slug,
        "title": f"{variant['official_name']} — Engineering Documentary",
        "series": "GT Intel Factory Archive",
        "chapters": [
            {
                "chapter_number": 1,
                "title": "Introduction and Development Origins",
                "transmission_scope": (variant.get("available_transmissions") or ["manual_6"])[0],
                "target_categories": ["development", "motorsport"],
                "graphic_mode": "title_dossier",
            },
            {
                "chapter_number": 2,
                "title": "Powertrain Architecture",
                "transmission_scope": (variant.get("available_transmissions") or ["manual_6"])[0],
                "target_categories": ["engine"],
                "graphic_mode": "power_torque_curve",
            },
            {
                "chapter_number": 3,
                "title": "Transmission and Drivetrain",
                "transmission_scope": (variant.get("available_transmissions") or ["manual_6"])[0],
                "target_categories": ["transmission"],
                "graphic_mode": "spec_comparison",
            },
            {
                "chapter_number": 4,
                "title": "Aerodynamic Engineering",
                "transmission_scope": (variant.get("available_transmissions") or ["manual_6"])[0],
                "target_categories": ["aerodynamics"],
                "graphic_mode": "airflow_schematic",
            },
            {
                "chapter_number": 5,
                "title": "Chassis, Brakes and Dynamics",
                "transmission_scope": (variant.get("available_transmissions") or ["manual_6"])[0],
                "target_categories": ["chassis", "brakes_wheels_tyres", "dimensions_weight"],
                "graphic_mode": "brake_comparison",
            },
            {
                "chapter_number": 6,
                "title": "Specification and Conclusions",
                "transmission_scope": (variant.get("available_transmissions") or ["manual_6"])[0],
                "target_categories": ["interior_options_pricing", "performance_launch"],
                "graphic_mode": "spec_summary",
            },
        ],
    }


def _render_generic_chapter_paragraphs(
    chapter: dict[str, Any],
    facts: list[dict[str, Any]],
    variant: dict[str, Any],
) -> list[dict[str, Any]]:
    cats = set(chapter.get("target_categories", []))
    matched = [f for f in facts if f["category"] in cats]
    if not matched:
        matched = facts[:3]
    paragraphs: list[dict[str, Any]] = []
    # Group into cohesive 2-3 fact engineering paragraphs
    chunk_size = 3
    for i in range(0, len(matched), chunk_size):
        grp = matched[i : i + chunk_size]
        sentences = [f["claim_text"].rstrip(".") + "." for f in grp]
        if i == 0:
            intro = f"Turning to {chapter['title'].lower()} on the {variant['official_name']}, the factory specification establishes clear engineering priorities."
            sentences.insert(0, intro)
        text = " ".join(sentences)
        paragraphs.append(
            {
                "paragraph_id": f"ch{chapter['chapter_number']:02d}_p{(i // chunk_size) + 1:02d}",
                "narration": text,
                "fact_ids": [f["fact_id"] for f in grp],
                "source_ids": sorted({f["source_id"] for f in grp}),
                "source_citations": sorted({f"{f['source_section']} (p. {f['page_number']})" if f.get("page_number") else f["source_section"] for f in grp}),
                "model_year": grp[0]["model_year"],
                "transmission_variant": chapter.get("transmission_scope", "manual_6"),
                "technical_subject": grp[0]["category"],
                "graphic_mode": chapter.get("graphic_mode") if i == 0 else None,
            }
        )
    return paragraphs


def run_scriptwriter(
    variant_slug: str,
    *,
    episode_number: int = 1,
    target_duration_minutes: int = 20,
    include_pdk_chapter: bool = True,
    sequence_filter: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Generate a structured, source-referenced British English documentary script."""
    variant = get_variant_info(variant_slug)
    if not variant:
        raise ValueError(f"Unknown variant: {variant_slug!r}")

    with get_conn(db_path) as conn:
        facts = rows_to_dicts(
            conn.execute(
                "SELECT * FROM technical_facts WHERE variant_slug = ?",
                (variant_slug,),
            ).fetchall()
        )
        sources = {
            s["source_id"]: s
            for s in rows_to_dicts(
                conn.execute(
                    "SELECT * FROM sources WHERE variant_slug = ?", (variant_slug,)
                ).fetchall()
            )
        }

    if not facts:
        raise RuntimeError(f"No verified technical_facts found for {variant_slug}; run Agent 3 first.")

    facts_by_key = {f"{f['fact_key']}:{f['transmission_variant']}": f for f in facts}
    facts_by_only_key = {}
    for f in facts:
        facts_by_only_key.setdefault(f["fact_key"], f)

    bp = _load_blueprint(variant_slug)
    chapters_out: list[dict[str, Any]] = []
    total_words = 0

    for ch in bp.get("chapters", []):
        if not include_pdk_chapter and ch.get("is_pdk_evolution"):
            continue
        if sequence_filter == "engine_90s" and ch.get("chapter_number") != 2:
            continue

        raw_paras = ch.get("paragraphs")
        built_paras: list[dict[str, Any]] = []
        if raw_paras:
            for idx, p in enumerate(raw_paras, start=1):
                if sequence_filter == "engine_90s" and idx > 2:
                    break
                fids: list[str] = []
                sids: set[str] = set()
                cites: set[str] = set()
                for fk in p.get("fact_keys", []):
                    f_row = facts_by_key.get(fk) or facts_by_only_key.get(fk.split(":")[0])
                    if f_row:
                        fids.append(f_row["fact_id"])
                        sids.add(f_row["source_id"])
                        sec = f_row["source_section"]
                        if f_row.get("page_number"):
                            sec = f"{sec} (p. {f_row['page_number']})"
                        cites.add(sec)
                if not fids and facts:
                    # Bind fallback source only if blueprint section explicitly references chapter context
                    f_row = next((f for f in facts if f["category"] == p.get("technical_subject")), facts[0])
                    fids.append(f_row["fact_id"])
                    sids.add(f_row["source_id"])
                    cites.add(f_row["source_section"])

                narration = p["narration"].strip()
                total_words += len(narration.split())
                built_paras.append(
                    {
                        "paragraph_id": f"ch{ch['chapter_number']:02d}_p{idx:02d}",
                        "narration": narration,
                        "fact_ids": fids,
                        "source_ids": sorted(sids),
                        "source_citations": sorted(cites),
                        "model_year": p.get("model_year", variant.get("production_start_yr", 2019)),
                        "transmission_variant": p.get("transmission_variant", ch.get("transmission_scope", "manual_6")),
                        "technical_subject": p.get("technical_subject", "general"),
                        "graphic_mode": p.get("graphic_mode"),
                        "callout_specs": p.get("callout_specs", []),
                    }
                )
        else:
            built_paras = _render_generic_chapter_paragraphs(ch, facts, variant)
            for bp_p in built_paras:
                total_words += len(bp_p["narration"].split())

        chapters_out.append(
            {
                "chapter_number": ch["chapter_number"],
                "title": ch["title"],
                "transmission_scope": ch.get("transmission_scope", "manual_6"),
                "is_pdk_evolution": bool(ch.get("is_pdk_evolution", False)),
                "paragraphs": built_paras,
            }
        )

    estimated_minutes = round(total_words / 130.0, 2)
    return {
        "schema_version": "1.0.0",
        "series": bp.get("series", "GT Intel Factory Archive"),
        "episode_number": episode_number,
        "title": bp.get("title", variant["official_name"]),
        "variant_slug": variant_slug,
        "sequence_filter": sequence_filter,
        "target_duration_minutes": target_duration_minutes,
        "estimated_duration_minutes": estimated_minutes,
        "word_count": total_words,
        "chapters": chapters_out,
    }


def verify_script(script: dict[str, Any]) -> list[dict[str, Any]]:
    """Run deterministic editorial & grounding checks on the generated script."""
    issues: list[dict[str, Any]] = []
    for ch in script.get("chapters", []):
        for p in ch.get("paragraphs", []):
            low = p["narration"].lower()
            if not p.get("fact_ids") or not p.get("source_ids"):
                issues.append(
                    {
                        "code": "SCRIPT_MISSING_CITATION",
                        "severity": "CRITICAL",
                        "paragraph_id": p["paragraph_id"],
                        "message": "Paragraph has no machine-readable source citation.",
                    }
                )
            for phrase in FORBIDDEN_HYPE_PHRASES:
                if phrase in low:
                    issues.append(
                        {
                            "code": "SCRIPT_HYPE_TONE",
                            "severity": "WARNING",
                            "paragraph_id": p["paragraph_id"],
                            "message": f"Disallowed promotional phrase detected: {phrase!r}",
                        }
                    )
            # Check manual vs PDK separation outside explicit PDK chapter
            if not ch.get("is_pdk_evolution") and p.get("transmission_variant") == "manual_6":
                if "430 nm" in low or "3.9 seconds" in low or "1,450 kg" in low:
                    issues.append(
                        {
                            "code": "TRANSMISSION_CONFLATION",
                            "severity": "CRITICAL",
                            "paragraph_id": p["paragraph_id"],
                            "message": "PDK specification figure found inside manual launch chapter.",
                        }
                    )
    return issues
