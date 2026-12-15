"""Autonomous end-to-end documentary production orchestrator (Agents 1-9)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from backend.agents.archive_researcher import run_archive_researcher
from backend.agents.asset_librarian import run_asset_librarian
from backend.agents.director import run_director
from backend.agents.qa_engineer import run_adversarial_qa
from backend.agents.scriptwriter import run_scriptwriter, verify_script
from backend.agents.technical_researcher import run_technical_researcher
from backend.agents.video_renderer import render_and_assemble_documentary
from backend.core.config import load_limits
from backend.core.db import get_conn, init_db, utcnow_iso
from backend.core.hardware import detect_hardware_capabilities
from backend.core.limits import check_disk_budget
from backend.core.security import sha256_text
from backend.core.state_machine import (
    JobCancelledException,
    JobPausedException,
    ProductionState,
    check_job_interrupts,
    get_completed_stage_checkpoint,
    get_job,
    record_stage_finish,
    record_stage_start,
    set_job_state,
)


def _run_stage(
    job_id: str,
    stage: ProductionState,
    input_payload: Any,
    fn,
    *,
    db_path: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    check_job_interrupts(job_id, db_path=db_path)
    input_hash = sha256_text(json.dumps(input_payload, sort_keys=True, default=str))
    if not force:
        ckpt = get_completed_stage_checkpoint(job_id, stage, input_hash, db_path=db_path)
        if ckpt and isinstance(ckpt.get("output_manifest"), dict):
            set_job_state(job_id, stage, db_path=db_path)
            return ckpt["output_manifest"]

    set_job_state(job_id, stage, db_path=db_path)
    run_id = record_stage_start(job_id, stage, input_hash, db_path=db_path)
    t0 = time.time()
    try:
        out = fn()
        dur = time.time() - t0
        record_stage_finish(run_id, "completed", output_manifest=out, duration_sec=dur, db_path=db_path)
        return out
    except (JobPausedException, JobCancelledException) as exc:
        record_stage_finish(run_id, "interrupted", duration_sec=time.time() - t0, error_detail=str(exc), db_path=db_path)
        raise
    except Exception as exc:
        record_stage_finish(run_id, "failed", duration_sec=time.time() - t0, error_detail=str(exc), db_path=db_path)
        raise


def execute_production_job(job_id: str, *, db_path: Path | None = None) -> dict[str, Any]:
    """Execute or resume a documentary production job through all 9 agents and QA gates."""
    init_db(db_path)
    job = get_job(job_id, db_path=db_path)
    variant_slug = job["variant_slug"]
    out_dir = Path(job["output_dir"])
    work_dir = out_dir / "_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    limits = load_limits()
    max_retries = int(limits.get("max_production_retries", 3))
    t_job_start = time.time()

    try:
        disk_info = check_disk_budget()

        # Agent 1: Discover Sources
        src_manifest = _run_stage(
            job_id,
            ProductionState.DISCOVERING_SOURCES,
            {"variant_slug": variant_slug},
            lambda: run_archive_researcher(variant_slug, db_path=db_path),
            db_path=db_path,
        )

        # Agent 2: Download & Verify Assets
        asset_summary = _run_stage(
            job_id,
            ProductionState.DOWNLOADING_ASSETS,
            {"variant_slug": variant_slug, "sources": len(src_manifest.get("registered_sources", []))},
            lambda: run_asset_librarian(variant_slug, db_path=db_path),
            db_path=db_path,
        )
        _run_stage(
            job_id,
            ProductionState.VERIFYING_ASSETS,
            asset_summary,
            lambda: {
                "verified_usable": asset_summary["verified_usable"],
                "rejected": asset_summary["rejected"],
                "duplicates_superseded": asset_summary["duplicates_superseded"],
            },
            db_path=db_path,
        )
        if asset_summary["verified_usable"] < 1:
            raise RuntimeError("VERIFYING_ASSETS failed: zero verified assets available.")

        # Agent 3: Extract & Validate Technical Facts
        fact_summary = _run_stage(
            job_id,
            ProductionState.EXTRACTING_FACTS,
            {"variant_slug": variant_slug, "sources": len(src_manifest.get("registered_sources", []))},
            lambda: run_technical_researcher(variant_slug, db_path=db_path),
            db_path=db_path,
        )
        _run_stage(
            job_id,
            ProductionState.VALIDATING_FACTS,
            fact_summary,
            lambda: {"facts_verified": fact_summary["facts_verified"], "conflicts_tracked": fact_summary["conflicts_tracked"]},
            db_path=db_path,
        )

        script_path = work_dir / "script.json"
        storyboard_path = work_dir / "storyboard_raw.json"

        def _write_script() -> dict[str, Any]:
            sc = run_scriptwriter(
                variant_slug,
                episode_number=job["episode_number"],
                target_duration_minutes=job["target_duration_minutes"],
                include_pdk_chapter=bool(job["include_pdk_chapter"]),
                sequence_filter=job.get("sequence_filter"),
                db_path=db_path,
            )
            script_path.write_text(json.dumps(sc, indent=2, ensure_ascii=False), encoding="utf-8")
            return {"word_count": sc["word_count"], "estimated_minutes": sc["estimated_duration_minutes"], "script_path": str(script_path)}

        script_meta = _run_stage(
            job_id,
            ProductionState.WRITING_SCRIPT,
            {
                "variant_slug": variant_slug,
                "facts": fact_summary["facts_verified"],
                "duration": job["target_duration_minutes"],
                "pdk": job["include_pdk_chapter"],
                "seq": job.get("sequence_filter"),
            },
            _write_script,
            db_path=db_path,
        )
        script = json.loads(script_path.read_text(encoding="utf-8"))

        def _verify_script() -> dict[str, Any]:
            issues = verify_script(script)
            crit = [i for i in issues if i["severity"] == "CRITICAL"]
            if crit:
                raise RuntimeError(f"Script verification blocked by {len(crit)} critical issue(s): {crit}")
            return {"issues": issues, "critical": 0}

        _run_stage(
            job_id,
            ProductionState.VERIFYING_SCRIPT,
            {"word_count": script["word_count"], "chapters": len(script["chapters"])},
            _verify_script,
            db_path=db_path,
        )

        def _build_storyboard() -> dict[str, Any]:
            sb = run_director(script, db_path=db_path)
            storyboard_path.write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
            return {"total_scenes": sb["total_scenes"], "estimated_sec": sb["estimated_total_duration_sec"], "storyboard_path": str(storyboard_path)}

        sb_meta = _run_stage(
            job_id,
            ProductionState.BUILDING_STORYBOARD,
            {"script_hash": sha256_text(script_path.read_text(encoding="utf-8")), "assets": asset_summary["verified_usable"]},
            _build_storyboard,
            db_path=db_path,
        )
        storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))

        # Bounded QA & Defect Correction Loop across Agents 6, 7, 8, 9
        render_summary: dict[str, Any] = {}
        qa_result: dict[str, Any] = {}

        for attempt in range(max_retries + 1):
            set_job_state(job_id, ProductionState.GENERATING_NARRATION, db_path=db_path)
            check_job_interrupts(job_id, db_path=db_path)
            set_job_state(job_id, ProductionState.GENERATING_GRAPHICS, db_path=db_path)
            check_job_interrupts(job_id, db_path=db_path)
            set_job_state(job_id, ProductionState.RENDERING_SCENES, db_path=db_path)

            render_summary = _run_stage(
                job_id,
                ProductionState.ASSEMBLING_MASTER,
                {
                    "storyboard_hash": sha256_text(storyboard_path.read_text(encoding="utf-8")),
                    "voice": job["narrator_voice"],
                    "resolution": job["target_resolution"],
                    "attempt": attempt,
                },
                lambda: render_and_assemble_documentary(job, storyboard, script, db_path=db_path),
                db_path=db_path,
                force=(attempt > 0),
            )

            qa_result = _run_stage(
                job_id,
                ProductionState.RUNNING_QA,
                {"master": render_summary["master_video"], "attempt": attempt},
                lambda: run_adversarial_qa(job, storyboard, script, render_summary, db_path=db_path),
                db_path=db_path,
                force=(attempt > 0),
            )

            if qa_result["passed"]:
                break

            if attempt < max_retries:
                set_job_state(job_id, ProductionState.CORRECTING_DEFECTS, db_path=db_path)
                with get_conn(db_path) as conn:
                    conn.execute("UPDATE jobs SET retry_count = retry_count + 1 WHERE job_id = ?", (job_id,))
                # Auto-remediate script/storyboard fallback if needed and re-run
                storyboard = run_director(script, db_path=db_path)
                storyboard_path.write_text(json.dumps(storyboard, indent=2, ensure_ascii=False), encoding="utf-8")
            else:
                raise RuntimeError(
                    f"QA blocked release after {max_retries} retry attempts ({qa_result['critical_count']} critical finding(s))."
                )

        total_elapsed = round(time.time() - t_job_start, 2)
        prod_report = {
            "job_id": job_id,
            "variant_slug": variant_slug,
            "title": job["title"],
            "completed_at": utcnow_iso(),
            "total_elapsed_sec": total_elapsed,
            "operating_cost_gbp": 0.0,
            "api_calls_used": 0,
            "hardware": detect_hardware_capabilities(),
            "storage": disk_info,
            "sources_registered": len(src_manifest.get("registered_sources", [])),
            "assets_summary": asset_summary,
            "facts_summary": fact_summary,
            "render_summary": render_summary,
            "qa_summary": {
                "passed": qa_result["passed"],
                "critical_count": qa_result["critical_count"],
                "warning_count": qa_result["warning_count"],
                "loudness": qa_result["loudness"],
            },
        }
        (out_dir / "production-report.json").write_text(
            json.dumps(prod_report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        set_job_state(job_id, ProductionState.READY_FOR_REVIEW, progress_pct=100.0, db_path=db_path)
        return prod_report

    except JobPausedException as exc:
        # Leave current state intact so resume picks up cleanly
        with get_conn(db_path) as conn:
            conn.execute(
                "UPDATE jobs SET error_message = ?, updated_at = ? WHERE job_id = ?",
                (str(exc), utcnow_iso(), job_id),
            )
        return {"job_id": job_id, "status": "paused", "detail": str(exc)}
    except Exception as exc:
        set_job_state(job_id, ProductionState.FAILED, progress_pct=0.0, error_message=str(exc), db_path=db_path)
        raise
