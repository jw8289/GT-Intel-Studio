"""Persistent 19-state production state machine with checkpointing and crash recovery."""

from __future__ import annotations

import json
import time
import uuid
from enum import Enum
from pathlib import Path
from typing import Any

from backend.core.config import OUTPUT_ROOT
from backend.core.db import get_conn, rows_to_dicts, utcnow_iso


class ProductionState(str, Enum):
    QUEUED = "QUEUED"
    DISCOVERING_SOURCES = "DISCOVERING_SOURCES"
    DOWNLOADING_ASSETS = "DOWNLOADING_ASSETS"
    VERIFYING_ASSETS = "VERIFYING_ASSETS"
    EXTRACTING_FACTS = "EXTRACTING_FACTS"
    VALIDATING_FACTS = "VALIDATING_FACTS"
    WRITING_SCRIPT = "WRITING_SCRIPT"
    VERIFYING_SCRIPT = "VERIFYING_SCRIPT"
    BUILDING_STORYBOARD = "BUILDING_STORYBOARD"
    GENERATING_NARRATION = "GENERATING_NARRATION"
    GENERATING_GRAPHICS = "GENERATING_GRAPHICS"
    RENDERING_SCENES = "RENDERING_SCENES"
    ASSEMBLING_MASTER = "ASSEMBLING_MASTER"
    RUNNING_QA = "RUNNING_QA"
    CORRECTING_DEFECTS = "CORRECTING_DEFECTS"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    APPROVED = "APPROVED"
    EXPORTED = "EXPORTED"
    FAILED = "FAILED"


PIPELINE_SEQUENCE: list[ProductionState] = [
    ProductionState.DISCOVERING_SOURCES,
    ProductionState.DOWNLOADING_ASSETS,
    ProductionState.VERIFYING_ASSETS,
    ProductionState.EXTRACTING_FACTS,
    ProductionState.VALIDATING_FACTS,
    ProductionState.WRITING_SCRIPT,
    ProductionState.VERIFYING_SCRIPT,
    ProductionState.BUILDING_STORYBOARD,
    ProductionState.GENERATING_NARRATION,
    ProductionState.GENERATING_GRAPHICS,
    ProductionState.RENDERING_SCENES,
    ProductionState.ASSEMBLING_MASTER,
    ProductionState.RUNNING_QA,
]

STAGE_PROGRESS: dict[ProductionState, float] = {
    ProductionState.QUEUED: 0.0,
    ProductionState.DISCOVERING_SOURCES: 6.0,
    ProductionState.DOWNLOADING_ASSETS: 14.0,
    ProductionState.VERIFYING_ASSETS: 22.0,
    ProductionState.EXTRACTING_FACTS: 30.0,
    ProductionState.VALIDATING_FACTS: 36.0,
    ProductionState.WRITING_SCRIPT: 44.0,
    ProductionState.VERIFYING_SCRIPT: 50.0,
    ProductionState.BUILDING_STORYBOARD: 56.0,
    ProductionState.GENERATING_NARRATION: 66.0,
    ProductionState.GENERATING_GRAPHICS: 74.0,
    ProductionState.RENDERING_SCENES: 86.0,
    ProductionState.ASSEMBLING_MASTER: 93.0,
    ProductionState.RUNNING_QA: 97.0,
    ProductionState.CORRECTING_DEFECTS: 92.0,
    ProductionState.READY_FOR_REVIEW: 100.0,
    ProductionState.APPROVED: 100.0,
    ProductionState.EXPORTED: 100.0,
    ProductionState.FAILED: 0.0,
}


class JobPausedException(Exception):
    """Raised cleanly when pause_requested is detected between stages or scenes."""


class JobCancelledException(Exception):
    """Raised cleanly when cancel_requested is detected."""


def create_job(
    *,
    variant_slug: str,
    title: str,
    episode_number: int = 1,
    model_year: int = 2019,
    transmission_variant: str = "manual_6",
    target_duration_minutes: int = 20,
    narrator_voice: str = "bm_daniel",
    target_resolution: str = "4k",
    include_pdk_chapter: bool = True,
    sequence_filter: str | None = None,
    job_id: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    jid = job_id or f"job-{uuid.uuid4().hex[:10]}"
    now = utcnow_iso()
    from backend.core.config import get_variant_info
    vinfo = get_variant_info(variant_slug)
    short_part = vinfo["short_name"].replace(" ", "-") if vinfo else variant_slug
    folder_slug = f"{episode_number:03d}-{short_part}"
    if sequence_filter:
        folder_slug = f"{folder_slug}-{sequence_filter}"
    out_dir = str((OUTPUT_ROOT / folder_slug).resolve())
    Path(out_dir).mkdir(parents=True, exist_ok=True)

    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO jobs (
                job_id, episode_number, title, variant_slug, model_year,
                transmission_variant, target_duration_minutes, narrator_voice,
                target_resolution, include_pdk_chapter, sequence_filter,
                state, progress_pct, output_dir, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                jid,
                episode_number,
                title,
                variant_slug,
                model_year,
                transmission_variant,
                target_duration_minutes,
                narrator_voice,
                target_resolution,
                1 if include_pdk_chapter else 0,
                sequence_filter,
                ProductionState.QUEUED.value,
                0.0,
                out_dir,
                now,
                now,
            ),
        )
    return get_job(jid, db_path=db_path)


def get_job(job_id: str, db_path: Path | None = None) -> dict[str, Any]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        if not row:
            raise KeyError(f"Job not found: {job_id}")
        job = dict(row)
        stages = rows_to_dicts(
            conn.execute(
                "SELECT * FROM job_stage_runs WHERE job_id = ? ORDER BY id ASC",
                (job_id,),
            ).fetchall()
        )
        job["stage_runs"] = stages
        return job


def list_jobs(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
        return rows_to_dicts(rows)


def set_job_state(
    job_id: str,
    state: ProductionState,
    *,
    progress_pct: float | None = None,
    error_message: str | None = None,
    db_path: Path | None = None,
) -> None:
    pct = progress_pct if progress_pct is not None else STAGE_PROGRESS.get(state, 0.0)
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE jobs
            SET state = ?, progress_pct = ?, error_message = ?, updated_at = ?
            WHERE job_id = ?
            """,
            (state.value, pct, error_message, utcnow_iso(), job_id),
        )


def check_job_interrupts(job_id: str, db_path: Path | None = None) -> None:
    job = get_job(job_id, db_path=db_path)
    if job.get("cancel_requested"):
        raise JobCancelledException(f"Job {job_id} cancelled by operator")
    if job.get("pause_requested"):
        raise JobPausedException(f"Job {job_id} paused cleanly at state {job['state']}")


def request_pause(job_id: str, db_path: Path | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET pause_requested = 1, updated_at = ? WHERE job_id = ?",
            (utcnow_iso(), job_id),
        )


def clear_pause_and_resume(job_id: str, db_path: Path | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET pause_requested = 0, cancel_requested = 0, updated_at = ? WHERE job_id = ?",
            (utcnow_iso(), job_id),
        )


def request_cancel(job_id: str, db_path: Path | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET cancel_requested = 1, updated_at = ? WHERE job_id = ?",
            (utcnow_iso(), job_id),
        )


def record_stage_start(
    job_id: str,
    stage: ProductionState,
    input_hash: str,
    db_path: Path | None = None,
) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO job_stage_runs (job_id, stage_name, status, input_hash, started_at)
            VALUES (?, ?, 'running', ?, ?)
            """,
            (job_id, stage.value, input_hash, utcnow_iso()),
        )
        return int(cur.lastrowid)


def record_stage_finish(
    stage_run_id: int,
    status: str,
    *,
    output_manifest: dict[str, Any] | None = None,
    duration_sec: float = 0.0,
    error_detail: str | None = None,
    db_path: Path | None = None,
) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE job_stage_runs
            SET status = ?, output_manifest = ?, completed_at = ?, duration_sec = ?, error_detail = ?
            WHERE id = ?
            """,
            (
                status,
                json.dumps(output_manifest or {}, ensure_ascii=False),
                utcnow_iso(),
                round(duration_sec, 3),
                error_detail,
                stage_run_id,
            ),
        )


def get_completed_stage_checkpoint(
    job_id: str, stage: ProductionState, input_hash: str, db_path: Path | None = None
) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM job_stage_runs
            WHERE job_id = ? AND stage_name = ? AND status = 'completed' AND input_hash = ?
            ORDER BY id DESC LIMIT 1
            """,
            (job_id, stage.value, input_hash),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        if d.get("output_manifest"):
            d["output_manifest"] = json.loads(d["output_manifest"])
        return d


def approve_job(job_id: str, db_path: Path | None = None) -> dict[str, Any]:
    job = get_job(job_id, db_path=db_path)
    if job["state"] != ProductionState.READY_FOR_REVIEW.value:
        raise RuntimeError(
            f"Cannot approve job {job_id} in state {job['state']}; must be READY_FOR_REVIEW"
        )
    now = utcnow_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET state = ?, approved_at = ?, updated_at = ? WHERE job_id = ?",
            (ProductionState.APPROVED.value, now, now, job_id),
        )
    return get_job(job_id, db_path=db_path)


def export_job(job_id: str, db_path: Path | None = None) -> dict[str, Any]:
    job = get_job(job_id, db_path=db_path)
    if job["state"] != ProductionState.APPROVED.value:
        raise RuntimeError(
            f"Cannot export job {job_id} in state {job['state']}; must be APPROVED by owner first"
        )
    now = utcnow_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE jobs SET state = ?, exported_at = ?, updated_at = ? WHERE job_id = ?",
            (ProductionState.EXPORTED.value, now, now, job_id),
        )
    return get_job(job_id, db_path=db_path)


def recover_interrupted_jobs(db_path: Path | None = None) -> list[str]:
    """On startup after crash/restart, reset any mid-flight 'running' stage runs cleanly."""
    recovered: list[str] = []
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT job_id, state FROM jobs WHERE state NOT IN (?, ?, ?, ?)",
            (
                ProductionState.QUEUED.value,
                ProductionState.READY_FOR_REVIEW.value,
                ProductionState.APPROVED.value,
                ProductionState.EXPORTED.value,
            ),
        ).fetchall()
        for r in rows:
            jid = r["job_id"]
            conn.execute(
                "UPDATE job_stage_runs SET status = 'interrupted', completed_at = ? WHERE job_id = ? AND status = 'running'",
                (utcnow_iso(), jid),
            )
            recovered.append(jid)
    return recovered
