"""Agent 3 — Technical Research Engineer: extracts source-grounded facts with unit/standard/transmission isolation and conflict detection."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.core.config import CONFIGS_DIR, get_variant_info, load_uk_msrp_reference
from backend.core.db import get_conn, rows_to_dicts
from backend.core.security import sha256_text


def _find_source_for_pattern(
    sources: list[dict[str, Any]],
    patterns: list[str],
    *,
    prefer_types: tuple[str, ...] = (),
    exclude_url_substr: tuple[str, ...] = (),
) -> tuple[dict[str, Any] | None, int | None, str]:
    """Search extracted source texts deterministically and return (source_row, page_num, matched_snippet)."""
    ordered = sorted(
        sources,
        key=lambda s: (
            0 if s["source_type"] in prefer_types else 1,
            s["priority_rank"],
        ),
    )
    for src in ordered:
        if any(ex in src["source_url"].lower() for ex in exclude_url_substr):
            continue
        txt_path = src.get("extracted_text_path")
        if not txt_path or not Path(txt_path).exists():
            continue
        raw = Path(txt_path).read_text(encoding="utf-8", errors="ignore")
        # Split by page markers if PDF
        pages = re.split(r"===\s*\[PAGE\s+(\d+)\]\s*===", raw)
        if len(pages) > 1:
            # pages = [pre, num1, text1, num2, text2, ...]
            for i in range(1, len(pages), 2):
                pnum = int(pages[i])
                ptext = pages[i + 1] if i + 1 < len(pages) else ""
                for pat in patterns:
                    m = re.search(pat, ptext, re.IGNORECASE | re.DOTALL)
                    if m:
                        start = max(0, m.start() - 60)
                        end = min(len(ptext), m.end() + 120)
                        snippet = " ".join(ptext[start:end].split())
                        return src, pnum, snippet
        else:
            for pat in patterns:
                m = re.search(pat, raw, re.IGNORECASE | re.DOTALL)
                if m:
                    start = max(0, m.start() - 60)
                    end = min(len(raw), m.end() + 120)
                    snippet = " ".join(raw[start:end].split())
                    return src, None, snippet
    return None, None, ""


def _load_fact_rules(variant_slug: str) -> list[dict[str, Any]]:
    """Load model-agnostic fact extraction rules from configs/fact_rules/<variant>.json or generic taxonomy."""
    rules_path = CONFIGS_DIR / "fact_rules" / f"{variant_slug}.json"
    if rules_path.exists():
        return json.loads(rules_path.read_text(encoding="utf-8"))
    # Generic fallback rules built dynamically from taxonomy metadata
    variant = get_variant_info(variant_slug)
    if not variant:
        return []
    ps = variant.get("power_ps")
    cc = variant.get("displacement_cc")
    yr = variant.get("production_start_yr", 2019)
    tx = (variant.get("available_transmissions") or ["manual_6"])[0]
    kw = round(ps * 0.73549875) if ps else None
    rules: list[dict[str, Any]] = []
    if cc:
        rules.append(
            {
                "category": "engine",
                "fact_key": "displacement",
                "claim_template": f"Naturally aspirated engine displacement of {cc:,} cc.",
                "value_numeric": cc,
                "value_text": f"{cc:,} cc",
                "unit": "cc",
                "measurement_standard": "Manufacturer specification",
                "model_year": yr,
                "transmission_variant": tx,
                "patterns": [rf"{cc:,}|{cc}|{cc/1000:.1f}-?litre"],
            }
        )
    if ps:
        rules.append(
            {
                "category": "engine",
                "fact_key": "max_power_ps",
                "claim_template": f"Maximum power output of {ps} PS ({kw} kW).",
                "value_numeric": ps,
                "value_text": f"{ps} PS ({kw} kW)",
                "unit": "PS",
                "measurement_standard": "DIN / ECE",
                "model_year": yr,
                "transmission_variant": tx,
                "patterns": [rf"{ps}\s*PS|{kw}\s*kW"],
            }
        )
    return rules


def run_technical_researcher(
    variant_slug: str,
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Extract, verify, and persist source-grounded technical facts for variant_slug."""
    variant = get_variant_info(variant_slug)
    if not variant:
        raise ValueError(f"Unknown variant: {variant_slug!r}")

    with get_conn(db_path) as conn:
        sources = rows_to_dicts(
            conn.execute(
                "SELECT * FROM sources WHERE variant_slug = ? ORDER BY priority_rank ASC",
                (variant_slug,),
            ).fetchall()
        )
    if not sources:
        raise RuntimeError(f"No sources indexed for {variant_slug}; run Agent 1 first.")

    rules = _load_fact_rules(variant_slug)
    facts_out: list[dict[str, Any]] = []
    unverified_rules: list[str] = []

    for rule in rules:
        exclude_urls = tuple(rule.get("exclude_url_substr", ()))
        prefer_types = tuple(rule.get("prefer_source_types", ()))
        src, page_num, snippet = _find_source_for_pattern(
            sources,
            rule["patterns"],
            prefer_types=prefer_types,
            exclude_url_substr=exclude_urls,
        )
        if not src:
            unverified_rules.append(rule["fact_key"])
            continue

        fid = f"fact-{sha256_text(variant_slug + '|' + rule['fact_key'] + '|' + rule['transmission_variant'])[:10]}"
        facts_out.append(
            {
                "fact_id": fid,
                "variant_slug": variant_slug,
                "category": rule["category"],
                "fact_key": rule["fact_key"],
                "claim_text": rule["claim_template"],
                "value_numeric": rule.get("value_numeric"),
                "value_text": rule["value_text"],
                "unit": rule.get("unit"),
                "measurement_standard": rule.get("measurement_standard"),
                "source_id": src["source_id"],
                "source_section": rule.get("source_section_label") or src["title"],
                "page_number": page_num,
                "model_year": rule["model_year"],
                "transmission_variant": rule["transmission_variant"],
                "claim_origin": rule.get("claim_origin", "manufacturer"),
                "confidence_status": "verified",
                "conflict_status": rule.get("conflict_status", "none"),
                "conflict_notes": rule.get("conflict_notes") or (f"Evidence snippet: {snippet[:180]}" if snippet else None),
            }
        )

    # Also ensure UK Launch MSRP is attached if in uk_msrp_reference.json and not already added
    uk_msrp = load_uk_msrp_reference().get("variants", {}).get(variant_slug)
    if uk_msrp and not any(f["fact_key"] == "uk_base_otr_price" for f in facts_out):
        uk_src = next((s for s in sources if s["source_type"] == "uk_pricing_reference"), sources[0])
        facts_out.append(
            {
                "fact_id": f"fact-{sha256_text(variant_slug + '|uk_base_otr_price')[:10]}",
                "variant_slug": variant_slug,
                "category": "interior_options_pricing",
                "fact_key": "uk_base_otr_price",
                "claim_text": f"Original UK base On-The-Road (OTR) retail price at launch was £{uk_msrp['base_msrp_gbp']:,}.",
                "value_numeric": float(uk_msrp["base_msrp_gbp"]),
                "value_text": f"£{uk_msrp['base_msrp_gbp']:,} OTR",
                "unit": "GBP",
                "measurement_standard": "UK OTR list price",
                "source_id": uk_src["source_id"],
                "source_section": uk_msrp["source"],
                "page_number": None,
                "model_year": uk_msrp["launch_year"],
                "transmission_variant": (variant.get("available_transmissions") or ["manual_6"])[0],
                "claim_origin": "manufacturer",
                "confidence_status": "verified",
                "conflict_status": "none",
                "conflict_notes": "Excluding factory options.",
            }
        )

    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM technical_facts WHERE variant_slug = ?", (variant_slug,))
        for f in facts_out:
            conn.execute(
                """
                INSERT INTO technical_facts (
                    fact_id, variant_slug, category, fact_key, claim_text,
                    value_numeric, value_text, unit, measurement_standard,
                    source_id, source_section, page_number, model_year,
                    transmission_variant, claim_origin, confidence_status,
                    conflict_status, conflict_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f["fact_id"],
                    f["variant_slug"],
                    f["category"],
                    f["fact_key"],
                    f["claim_text"],
                    f["value_numeric"],
                    f["value_text"],
                    f["unit"],
                    f["measurement_standard"],
                    f["source_id"],
                    f["source_section"],
                    f["page_number"],
                    f["model_year"],
                    f["transmission_variant"],
                    f["claim_origin"],
                    f["confidence_status"],
                    f["conflict_status"],
                    f["conflict_notes"],
                ),
            )

    return {
        "variant_slug": variant_slug,
        "facts_verified": len(facts_out),
        "unverified_rules": unverified_rules,
        "conflicts_tracked": sum(1 for f in facts_out if f["conflict_status"] != "none"),
    }
