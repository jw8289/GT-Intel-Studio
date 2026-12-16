"""Benchmark uncached baseline vs cached single-scene edit regeneration speedup."""

from __future__ import annotations

import json
import time
from pathlib import Path

from backend.core.db import get_conn, init_db
from backend.core.state_machine import create_job
from backend.pipeline.orchestrator import execute_production_job


def run_benchmark(variant_slug: str = "982-718-cayman-gt4", resolution: str = "720p") -> dict[str, float]:
    init_db()
    job1 = create_job(
        variant_slug=variant_slug,
        title="Benchmark Baseline Run",
        episode_number=98,
        narrator_voice="bm_george",
        target_resolution=resolution,
        sequence_filter="engine_90s",
    )
    t0 = time.time()
    res1 = execute_production_job(job1["job_id"])
    t_baseline = round(time.time() - t0, 2)

    # Modify a single scene narration and re-run through the same orchestrator
    sb_path = Path(job1["output_dir"]) / "_work" / "storyboard_raw.json"
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    sb["scenes"][0]["narration"] = sb["scenes"][0]["narration"] + " This sentence verifies single-scene cache invalidation."
    sb_path.write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")

    # Force re-run of assembly stage using modified storyboard while preserving unaffected scene caches
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM job_stage_runs WHERE job_id = ? AND stage_name IN ('ASSEMBLING_MASTER', 'RUNNING_QA')",
            (job1["job_id"],),
        )
    t1 = time.time()
    res2 = execute_production_job(job1["job_id"])
    t_incremental = round(time.time() - t1, 2)

    speedup_pct = round(((t_baseline - t_incremental) / max(0.01, t_baseline)) * 100.0, 2)
    report = {
        "baseline_sec": t_baseline,
        "incremental_single_scene_sec": t_incremental,
        "speedup_pct": speedup_pct,
        "scenes_total": res2["render_summary"]["scenes_total"],
        "scenes_cache_hits": res2["render_summary"]["scenes_cache_hits"],
    }
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    run_benchmark()
