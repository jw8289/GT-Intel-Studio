"""SQLite database schema and persistence layer for GT Intel Studio."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.core.config import DB_PATH, ensure_directories


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    variant_slug TEXT NOT NULL,
    title TEXT NOT NULL,
    source_type TEXT NOT NULL,
    priority_rank INTEGER NOT NULL,
    source_url TEXT NOT NULL UNIQUE,
    publication_date TEXT,
    download_date TEXT NOT NULL,
    local_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    content_type TEXT,
    byte_size INTEGER NOT NULL,
    extracted_text_path TEXT,
    attribution TEXT NOT NULL,
    permission_status TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    source_id TEXT REFERENCES sources(source_id),
    original_filename TEXT NOT NULL,
    source_url TEXT NOT NULL,
    publication_date TEXT,
    download_date TEXT NOT NULL,
    manufacturer TEXT NOT NULL DEFAULT 'Porsche',
    model_slug TEXT NOT NULL,
    generation_code TEXT NOT NULL,
    variant_slug TEXT NOT NULL,
    model_year INTEGER,
    asset_type TEXT NOT NULL,
    technical_subject TEXT NOT NULL,
    width INTEGER,
    height INTEGER,
    duration_sec REAL,
    copyright_attribution TEXT NOT NULL,
    permission_status TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    phash TEXT,
    duplicate_of_asset_id TEXT,
    relevant_chapters TEXT NOT NULL,
    quality_score REAL NOT NULL,
    original_path TEXT NOT NULL,
    derived_path TEXT,
    rejection_reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_assets_variant ON assets(variant_slug, permission_status);
CREATE INDEX IF NOT EXISTS idx_assets_sha256 ON assets(sha256);

CREATE TABLE IF NOT EXISTS technical_facts (
    fact_id TEXT PRIMARY KEY,
    variant_slug TEXT NOT NULL,
    category TEXT NOT NULL,
    fact_key TEXT NOT NULL,
    claim_text TEXT NOT NULL,
    value_numeric REAL,
    value_text TEXT NOT NULL,
    unit TEXT,
    measurement_standard TEXT,
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    source_section TEXT NOT NULL,
    page_number INTEGER,
    model_year INTEGER NOT NULL,
    transmission_variant TEXT NOT NULL,
    claim_origin TEXT NOT NULL DEFAULT 'manufacturer',
    confidence_status TEXT NOT NULL DEFAULT 'verified',
    conflict_status TEXT NOT NULL DEFAULT 'none',
    conflict_notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_facts_variant ON technical_facts(variant_slug, transmission_variant, category);

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    episode_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    variant_slug TEXT NOT NULL,
    model_year INTEGER NOT NULL,
    transmission_variant TEXT NOT NULL,
    target_duration_minutes INTEGER NOT NULL,
    narrator_voice TEXT NOT NULL,
    target_resolution TEXT NOT NULL,
    include_pdk_chapter INTEGER NOT NULL DEFAULT 1,
    sequence_filter TEXT,
    state TEXT NOT NULL,
    progress_pct REAL NOT NULL DEFAULT 0.0,
    pause_requested INTEGER NOT NULL DEFAULT 0,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    api_calls_used INTEGER NOT NULL DEFAULT 0,
    api_spend_gbp REAL NOT NULL DEFAULT 0.0,
    output_dir TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    approved_at TEXT,
    exported_at TEXT
);

CREATE TABLE IF NOT EXISTS job_stage_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    stage_name TEXT NOT NULL,
    status TEXT NOT NULL,
    input_hash TEXT,
    output_manifest TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    duration_sec REAL,
    error_detail TEXT
);

CREATE TABLE IF NOT EXISTS rendered_scenes (
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    scene_id TEXT NOT NULL,
    scene_hash TEXT NOT NULL,
    resolution TEXT NOT NULL,
    fps INTEGER NOT NULL,
    duration_sec REAL NOT NULL,
    video_path TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    cache_hit INTEGER NOT NULL DEFAULT 0,
    render_time_sec REAL NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (job_id, scene_id, resolution)
);

CREATE TABLE IF NOT EXISTS qa_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    finding_code TEXT NOT NULL,
    severity TEXT NOT NULL,
    scene_id TEXT,
    responsible_agent TEXT NOT NULL,
    summary TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cost_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    operation TEXT NOT NULL,
    cost_gbp REAL NOT NULL,
    created_at TEXT NOT NULL
);
"""


def init_db(db_path: Path | None = None) -> Path:
    ensure_directories()
    target = db_path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(target) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    return target


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    target = db_path or DB_PATH
    if not target.exists():
        init_db(target)
    conn = sqlite3.connect(target, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


def json_dumps_canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
