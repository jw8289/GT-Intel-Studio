"""Cost, API quota, disk usage, and resource guardrail enforcement."""

from __future__ import annotations

import shutil
from pathlib import Path

from backend.core.config import DATA_DIR, OUTPUT_ROOT, load_limits


class ResourceLimitError(RuntimeError):
    """Raised when a job violates configured cost, API call, or disk limits."""


def get_directory_size_gb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total / (1024 ** 3)


def check_disk_budget() -> dict[str, float]:
    limits = load_limits()
    max_gb = float(limits.get("max_disk_usage_gb", 40.0))
    used_data_gb = get_directory_size_gb(DATA_DIR)
    used_output_gb = get_directory_size_gb(OUTPUT_ROOT)
    total_used = used_data_gb + used_output_gb
    free_gb = shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else Path.cwd()).free / (1024 ** 3)
    if total_used > max_gb:
        raise ResourceLimitError(
            f"Studio storage {total_used:.2f} GB exceeds max_disk_usage_gb={max_gb:.2f} GB"
        )
    return {
        "data_gb": round(used_data_gb, 3),
        "output_gb": round(used_output_gb, 3),
        "total_studio_gb": round(total_used, 3),
        "max_disk_usage_gb": max_gb,
        "host_free_gb": round(free_gb, 2),
    }


def check_api_spend_allowed(requested_cost_gbp: float, current_spend_gbp: float, current_calls: int) -> None:
    limits = load_limits()
    max_spend = float(limits.get("max_api_spend_gbp", 0.0))
    max_calls = int(limits.get("max_api_calls_per_job", 0))
    if requested_cost_gbp > 0 and (current_spend_gbp + requested_cost_gbp) > max_spend:
        raise ResourceLimitError(
            f"Requested API spend £{requested_cost_gbp:.4f} exceeds max_api_spend_gbp=£{max_spend:.2f}"
        )
    if requested_cost_gbp > 0 and (current_calls + 1) > max_calls:
        raise ResourceLimitError(
            f"API call count {current_calls + 1} exceeds max_api_calls_per_job={max_calls}"
        )
