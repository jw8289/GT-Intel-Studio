"""Portable configuration and path resolution for GT Intel Studio."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIGS_DIR = PROJECT_ROOT / "configs"
DATA_DIR = PROJECT_ROOT / "data"
SOURCES_DIR = DATA_DIR / "sources"
ASSETS_DIR = DATA_DIR / "assets"
ASSETS_ORIGINALS_DIR = ASSETS_DIR / "originals"
ASSETS_DERIVED_DIR = ASSETS_DIR / "derived"
CACHE_DIR = DATA_DIR / "cache"
AUDIO_CACHE_DIR = CACHE_DIR / "audio"
GRAPHICS_CACHE_DIR = CACHE_DIR / "graphics"
SCENES_CACHE_DIR = CACHE_DIR / "scenes"
MODELS_DIR = DATA_DIR / "models"
BRANDING_ASSETS_DIR = PROJECT_ROOT / "assets" / "branding"
OUTPUT_ROOT = PROJECT_ROOT / "output" / "GT-Intel-Factory-Archive"
DB_PATH = Path(os.environ.get("GT_STUDIO_DB_PATH", str(DATA_DIR / "studio.db")))


def ensure_directories() -> None:
    for d in (
        DATA_DIR,
        SOURCES_DIR,
        ASSETS_ORIGINALS_DIR,
        ASSETS_DERIVED_DIR,
        AUDIO_CACHE_DIR,
        GRAPHICS_CACHE_DIR,
        SCENES_CACHE_DIR,
        MODELS_DIR,
        BRANDING_ASSETS_DIR,
        OUTPUT_ROOT,
    ):
        d.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def load_limits() -> dict[str, Any]:
    data = json.loads((CONFIGS_DIR / "studio_limits.json").read_text(encoding="utf-8"))
    if "GT_STUDIO_MAX_API_SPEND_GBP" in os.environ:
        data["max_api_spend_gbp"] = float(os.environ["GT_STUDIO_MAX_API_SPEND_GBP"])
    if "GT_STUDIO_ALLOW_PAID_VIDEO" in os.environ:
        data["allow_paid_video_generation"] = (
            os.environ["GT_STUDIO_ALLOW_PAID_VIDEO"].strip().lower() == "true"
        )
    if "GT_STUDIO_ALLOW_EXTERNAL_LLM" in os.environ:
        data["allow_external_llm"] = (
            os.environ["GT_STUDIO_ALLOW_EXTERNAL_LLM"].strip().lower() == "true"
        )
    if "GT_STUDIO_VIDEO_ENGINE" in os.environ:
        data["video_engine"] = os.environ["GT_STUDIO_VIDEO_ENGINE"].strip()
    return data


@lru_cache(maxsize=1)
def load_taxonomy() -> dict[str, Any]:
    return json.loads((CONFIGS_DIR / "porsche_gt_taxonomy.v1.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_uk_msrp_reference() -> dict[str, Any]:
    return json.loads((CONFIGS_DIR / "uk_msrp_reference.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_pronunciation_dictionary() -> dict[str, Any]:
    return json.loads(
        (CONFIGS_DIR / "pronunciation_dictionary.json").read_text(encoding="utf-8")
    )


@lru_cache(maxsize=1)
def load_visual_identity() -> dict[str, Any]:
    return json.loads((CONFIGS_DIR / "visual_identity.json").read_text(encoding="utf-8"))


def get_variant_info(variant_slug: str) -> dict[str, Any] | None:
    tax = load_taxonomy()
    for model in tax.get("models", []):
        for gen in model.get("generations", []):
            for var in gen.get("variants", []):
                if var["slug"] == variant_slug:
                    return {
                        **var,
                        "model_slug": model["model_slug"],
                        "model_name": model["model_name"],
                        "generation_code": gen["code"],
                        "chassis_family": gen["chassis_family"],
                        "generation_display": gen["display_name"],
                    }
    return None


def list_all_variants() -> list[dict[str, Any]]:
    tax = load_taxonomy()
    out: list[dict[str, Any]] = []
    for model in tax.get("models", []):
        for gen in model.get("generations", []):
            for var in gen.get("variants", []):
                out.append(
                    {
                        **var,
                        "model_slug": model["model_slug"],
                        "model_name": model["model_name"],
                        "generation_code": gen["code"],
                        "chassis_family": gen["chassis_family"],
                        "generation_display": gen["display_name"],
                    }
                )
    return out


def load_episode_registry() -> dict[str, Any]:
    reg_path = CONFIGS_DIR / "episode_registry.json"
    if not reg_path.exists():
        return {"series": "GT Intel Factory Archive", "episodes": {}}
    return json.loads(reg_path.read_text(encoding="utf-8"))


def get_permanent_episode_number(variant_slug: str) -> int:
    reg = load_episode_registry()
    eps = reg.get("episodes", {})
    if variant_slug in eps:
        return int(eps[variant_slug])
    return (max(eps.values()) if eps else 0) + 1

