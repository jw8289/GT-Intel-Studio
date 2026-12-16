from backend.core.preproduction import audit_storyboard

def test_material_gate():
    plan = {"chapters": [{"id": "engine", "target_seconds": 20}]}
    asset = {"id": "a", "chapter_id": "engine", "content_hash": "hash",
             "verified": True, "rights": "cleared", "usable_seconds": 10}
    result = audit_storyboard(plan, [asset, dict(asset, id="duplicate")])
    assert result["decision"] == "DISCOVER_MORE"
    assert result["supported_seconds"] == 10
    assert result["rejected_asset_ids"] == ["duplicate"]
    assert audit_storyboard(plan, [dict(asset, rights="unknown")])["supported_seconds"] == 0
    ready = audit_storyboard(plan, [dict(asset, usable_seconds=20)])
    assert ready["decision"] == "READY_FOR_REVIEW"
    assert ready["publication_approved"] is False
