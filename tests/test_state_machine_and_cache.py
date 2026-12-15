"""State machine, crash recovery, approval gate, and multi-model taxonomy tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.core.config import get_variant_info, list_all_variants
from backend.core.db import init_db
from backend.core.state_machine import (
    ProductionState,
    approve_job,
    clear_pause_and_resume,
    create_job,
    export_job,
    get_completed_stage_checkpoint,
    get_job,
    record_stage_finish,
    record_stage_start,
    recover_interrupted_jobs,
    request_pause,
    set_job_state,
)


def test_taxonomy_compatibility_covers_all_required_gt_models():
    slugs = {v["slug"] for v in list_all_variants()}
    for required in (
        "996-1-gt3",
        "996-2-gt3",
        "996-gt3-rs",
        "996-gt2",
        "997-1-gt3",
        "997-2-gt3-rs",
        "997-gt3-rs-4-0",
        "997-gt2-rs",
        "991-1-gt3",
        "991-2-gt3-rs",
        "991-2-gt2-rs",
        "981-cayman-gt4",
        "982-718-cayman-gt4",
        "982-718-cayman-gt4-rs",
        "992-1-gt3",
        "992-1-gt3-rs",
        "992-2-gt3",
    ):
        assert required in slugs, f"Missing taxonomy slug {required}"
    gt4 = get_variant_info("982-718-cayman-gt4")
    assert gt4 is not None
    assert gt4["power_ps"] == 420
    assert gt4["displacement_cc"] == 3995


def test_state_machine_checkpoints_pause_recovery_and_approval_gate(tmp_path: Path):
    db = tmp_path / "test.db"
    init_db(db)
    job = create_job(
        variant_slug="982-718-cayman-gt4",
        title="Test GT4 Job",
        db_path=db,
    )
    jid = job["job_id"]
    assert job["state"] == ProductionState.QUEUED.value

    set_job_state(jid, ProductionState.DISCOVERING_SOURCES, db_path=db)
    rid = record_stage_start(jid, ProductionState.DISCOVERING_SOURCES, "hash-abc", db_path=db)
    record_stage_finish(rid, "completed", output_manifest={"count": 5}, duration_sec=1.2, db_path=db)

    ckpt = get_completed_stage_checkpoint(jid, ProductionState.DISCOVERING_SOURCES, "hash-abc", db_path=db)
    assert ckpt is not None
    assert ckpt["output_manifest"]["count"] == 5

    # Simulate interrupted running stage and crash recovery
    set_job_state(jid, ProductionState.RENDERING_SCENES, db_path=db)
    record_stage_start(jid, ProductionState.RENDERING_SCENES, "hash-render", db_path=db)
    recovered = recover_interrupted_jobs(db_path=db)
    assert jid in recovered

    # Pause & Resume
    request_pause(jid, db_path=db)
    assert get_job(jid, db_path=db)["pause_requested"] == 1
    clear_pause_and_resume(jid, db_path=db)
    assert get_job(jid, db_path=db)["pause_requested"] == 0

    # Approval gate: cannot export before READY_FOR_REVIEW -> APPROVED
    with pytest.raises(RuntimeError):
        export_job(jid, db_path=db)
    set_job_state(jid, ProductionState.READY_FOR_REVIEW, progress_pct=100.0, db_path=db)
    approve_job(jid, db_path=db)
    exported = export_job(jid, db_path=db)
    assert exported["state"] == ProductionState.EXPORTED.value
