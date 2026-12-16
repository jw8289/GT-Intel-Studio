"""Conservative pre-production capacity assessment; no network or rendering."""
from collections import defaultdict
from math import isfinite

def audit_storyboard(plan, assets):
    """Assets require chapter_id, content_hash, rights, verified, usable_seconds.
    usable_seconds must be editorially assessed, not raw file duration.
    Duplicate content is allocated only once across the entire plan.
    """
    chapters = plan["chapters"]
    ids = [c["id"] for c in chapters]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate chapter IDs")
    capacity = defaultdict(float)
    seen = set()
    rejected = []
    for asset in assets:
        key = asset.get("content_hash")
        chapter = asset.get("chapter_id")
        seconds = asset.get("usable_seconds", 0)
        if (not key or chapter not in ids or asset.get("verified") is not True
                or asset.get("rights") != "cleared" or not isinstance(seconds, (int, float))
                or not isfinite(seconds) or seconds <= 0 or key in seen):
            rejected.append(asset.get("id"))
            continue
        seen.add(key)
        capacity[chapter] += seconds
    rows = []
    for chapter in chapters:
        target = chapter["target_seconds"]
        if not isinstance(target, (int, float)) or not isfinite(target) or target <= 0:
            raise ValueError("Invalid chapter duration")
        usable = capacity[chapter["id"]]
        rows.append({"id": chapter["id"], "target_seconds": target,
                     "usable_seconds": usable, "gap_seconds": max(0, target - usable)})
    return {"decision": "DISCOVER_MORE" if not rows or any(r["gap_seconds"] for r in rows) else "READY_FOR_REVIEW",
            "supported_seconds": sum(min(r["target_seconds"], r["usable_seconds"]) for r in rows),
            "chapters": rows, "rejected_asset_ids": rejected,
            "publication_approved": False}
