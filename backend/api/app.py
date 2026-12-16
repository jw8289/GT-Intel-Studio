"""Localhost-bound FastAPI production control server for GT Intel Studio."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.core.config import get_permanent_episode_number, get_variant_info, list_all_variants, load_limits
from backend.core.db import get_conn, init_db, rows_to_dicts
from backend.core.hardware import detect_hardware_capabilities
from backend.core.limits import check_disk_budget
from backend.core.security import sanitise_filename
from backend.core.state_machine import (
    ProductionState,
    approve_job,
    clear_pause_and_resume,
    create_job,
    export_job,
    get_job,
    list_jobs,
    recover_interrupted_jobs,
    request_cancel,
    request_pause,
    set_job_state,
)
from backend.pipeline.orchestrator import execute_production_job

app = FastAPI(title="GT Intel Studio API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_ACTIVE_THREADS: dict[str, threading.Thread] = {}


@app.on_event("startup")
def _on_startup() -> None:
    init_db()
    recover_interrupted_jobs()


class CreateJobRequest(BaseModel):
    variant_slug: str = Field(default="982-718-cayman-gt4")
    model_year: int = Field(default=2019, ge=1970, le=2030)
    transmission_variant: str = Field(default="manual_6")
    target_duration_minutes: int = Field(default=20, ge=1, le=60)
    narrator_voice: str = Field(default="bm_daniel")
    target_resolution: str = Field(default="4k", pattern="^(4k|1080p|720p)$")
    include_pdk_chapter: bool = Field(default=True)
    sequence_filter: str | None = Field(default=None)
    episode_number: int | None = Field(default=None, ge=1, le=999)


class EditSceneRequest(BaseModel):
    narration: str | None = None
    asset_id: str | None = None


def _spawn_job_worker(job_id: str) -> None:
    def _run() -> None:
        try:
            execute_production_job(job_id)
        except Exception:
            pass

    t = threading.Thread(target=_run, name=f"job-{job_id}", daemon=True)
    _ACTIVE_THREADS[job_id] = t
    t.start()


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "hardware": detect_hardware_capabilities(),
        "limits": load_limits(),
        "storage": check_disk_budget(),
    }


@app.get("/api/models")
def models() -> dict[str, Any]:
    return {"variants": list_all_variants()}


@app.get("/api/sources/{variant_slug}")
def get_sources(variant_slug: str) -> dict[str, Any]:
    with get_conn() as conn:
        rows = rows_to_dicts(
            conn.execute(
                "SELECT * FROM sources WHERE variant_slug = ? ORDER BY priority_rank ASC",
                (variant_slug,),
            ).fetchall()
        )
    return {"variant_slug": variant_slug, "sources": rows}


@app.get("/api/facts/{variant_slug}")
def get_facts(variant_slug: str) -> dict[str, Any]:
    with get_conn() as conn:
        rows = rows_to_dicts(
            conn.execute(
                "SELECT * FROM technical_facts WHERE variant_slug = ? ORDER BY category, fact_key",
                (variant_slug,),
            ).fetchall()
        )
    return {"variant_slug": variant_slug, "facts": rows}


@app.get("/api/assets/{variant_slug}")
def get_assets(variant_slug: str) -> dict[str, Any]:
    with get_conn() as conn:
        rows = rows_to_dicts(
            conn.execute(
                "SELECT asset_id, original_filename, source_url, asset_type, technical_subject, width, height, permission_status, sha256, duplicate_of_asset_id, quality_score, rejection_reason FROM assets WHERE variant_slug = ? ORDER BY permission_status, quality_score DESC",
                (variant_slug,),
            ).fetchall()
        )
    return {"variant_slug": variant_slug, "assets": rows}


@app.get("/api/jobs")
def get_jobs() -> dict[str, Any]:
    return {"jobs": list_jobs()}


@app.post("/api/jobs")
def start_job(req: CreateJobRequest) -> dict[str, Any]:
    v = get_variant_info(req.variant_slug)
    if not v:
        raise HTTPException(status_code=404, detail=f"Unknown variant: {req.variant_slug}")
    title = (
        "Porsche 718 Cayman GT4 — The Complete Engineering Story"
        if req.variant_slug == "982-718-cayman-gt4"
        else f"{v['official_name']} — Engineering Documentary"
    )
    if req.sequence_filter:
        title = f"{title} ({req.sequence_filter})"
    ep_num = req.episode_number or get_permanent_episode_number(req.variant_slug)
    job = create_job(
        variant_slug=req.variant_slug,
        title=title,
        episode_number=ep_num,
        model_year=req.model_year,
        transmission_variant=req.transmission_variant,
        target_duration_minutes=req.target_duration_minutes,
        narrator_voice=req.narrator_voice,
        target_resolution=req.target_resolution,
        include_pdk_chapter=req.include_pdk_chapter,
        sequence_filter=req.sequence_filter,
    )
    _spawn_job_worker(job["job_id"])
    return {"job": job}


@app.get("/api/jobs/{job_id}")
def job_detail(job_id: str) -> dict[str, Any]:
    try:
        job = get_job(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    out_dir = Path(job["output_dir"])
    storyboard = None
    for cand in (out_dir / "storyboard.json", out_dir / "_work" / "storyboard_raw.json"):
        if cand.exists():
            storyboard = json.loads(cand.read_text(encoding="utf-8"))
            break

    prod_report = None
    if (out_dir / "production-report.json").exists():
        prod_report = json.loads((out_dir / "production-report.json").read_text(encoding="utf-8"))

    with get_conn() as conn:
        qa = rows_to_dicts(conn.execute("SELECT * FROM qa_findings WHERE job_id = ?", (job_id,)).fetchall())
        scenes_cache = rows_to_dicts(conn.execute("SELECT * FROM rendered_scenes WHERE job_id = ?", (job_id,)).fetchall())

    exports = []
    for fname in (
        "documentary-4k.mp4",
        "documentary-1080p.mp4",
        "preview-720p.mp4",
        "trailer-30s.mp4",
        "trailer-60s.mp4",
        "thumbnail.jpg",
        "subtitles.srt",
        "subtitles.vtt",
        "chapters.txt",
        "transcript.md",
        "qa-report.html",
        "credits.txt",
        "youtube-description.md",
        "production-report.json",
    ):
        p = out_dir / fname
        if p.exists():
            exports.append({"filename": fname, "bytes": p.stat().st_size})

    return {
        "job": job,
        "storyboard": storyboard,
        "qa_findings": qa,
        "rendered_scenes": scenes_cache,
        "production_report": prod_report,
        "exports": exports,
    }


@app.post("/api/jobs/{job_id}/pause")
def pause_job(job_id: str) -> dict[str, Any]:
    request_pause(job_id)
    return {"job": get_job(job_id)}


@app.post("/api/jobs/{job_id}/resume")
def resume_job(job_id: str) -> dict[str, Any]:
    clear_pause_and_resume(job_id)
    _spawn_job_worker(job_id)
    return {"job": get_job(job_id)}


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    request_cancel(job_id)
    return {"job": get_job(job_id)}


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: str) -> dict[str, Any]:
    clear_pause_and_resume(job_id)
    set_job_state(job_id, ProductionState.QUEUED, progress_pct=0.0, error_message=None)
    _spawn_job_worker(job_id)
    return {"job": get_job(job_id)}


@app.post("/api/jobs/{job_id}/approve")
def api_approve_job(job_id: str) -> dict[str, Any]:
    try:
        return {"job": approve_job(job_id)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/jobs/{job_id}/export")
def api_export_job(job_id: str) -> dict[str, Any]:
    try:
        return {"job": export_job(job_id)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/api/jobs/{job_id}/scenes/{scene_id}")
def edit_scene(job_id: str, scene_id: str, req: EditSceneRequest) -> dict[str, Any]:
    """Optional advanced editing mode: modify a single scene and regenerate only affected scene."""
    job = get_job(job_id)
    out_dir = Path(job["output_dir"])
    sb_path = out_dir / "_work" / "storyboard_raw.json"
    if not sb_path.exists():
        raise HTTPException(status_code=404, detail="Storyboard not yet generated")
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    found = False
    for sc in sb.get("scenes", []):
        if sc["scene_id"] == scene_id:
            if req.narration is not None:
                sc["narration"] = req.narration.strip()
            if req.asset_id is not None:
                with get_conn() as conn:
                    row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (req.asset_id,)).fetchone()
                    if not row:
                        raise HTTPException(status_code=404, detail="Asset not found")
                    sc["asset_ids"] = [req.asset_id]
                    sc["asset_path"] = row["derived_path"] or row["original_path"]
            found = True
            break
    if not found:
        raise HTTPException(status_code=404, detail=f"Scene {scene_id} not found")
    sb_path.write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
    clear_pause_and_resume(job_id)
    _spawn_job_worker(job_id)
    return {"status": "regenerating_affected_scene", "scene_id": scene_id}


@app.get("/api/jobs/{job_id}/media/{filename}")
def get_job_media(job_id: str, filename: str) -> FileResponse:
    """Safely serve finished deliverables from the job's output directory only."""
    safe_name = sanitise_filename(filename)
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    job = get_job(job_id)
    out_dir = Path(job["output_dir"]).resolve()
    target = (out_dir / safe_name).resolve()
    if target.parent != out_dir or not target.exists():
        raise HTTPException(status_code=404, detail="Output file not found")
    return FileResponse(target)
