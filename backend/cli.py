"""Command-line interface for GT Intel Studio autonomous documentary production."""

from __future__ import annotations

import argparse
import json
import sys

from backend.core.config import get_permanent_episode_number, get_variant_info, list_all_variants
from backend.core.db import init_db
from backend.core.state_machine import approve_job, create_job, export_job, get_job
from backend.pipeline.orchestrator import execute_production_job


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gt-intel-studio", description="GT Intel Studio CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-models", help="List supported Porsche GT variants from taxonomy")

    p_prod = sub.add_parser("produce", help="Generate a complete documentary")
    p_prod.add_argument("--variant", default="982-718-cayman-gt4")
    p_prod.add_argument("--year", type=int, default=2019)
    p_prod.add_argument("--transmission", default="manual_6")
    p_prod.add_argument("--duration", type=int, default=20)
    p_prod.add_argument("--voice", default="bm_daniel")
    p_prod.add_argument("--resolution", default="4k", choices=["4k", "1080p", "720p"])
    p_prod.add_argument("--episode", type=int, default=None, help="Permanent Factory Archive episode number (auto-resolved from registry when omitted)")
    p_prod.add_argument("--sequence", default=None, help="Optional sequence filter e.g. engine_90s")
    p_prod.add_argument("--no-pdk", action="store_true", help="Exclude subsequent PDK chapter")

    p_res = sub.add_parser("resume", help="Resume an interrupted or queued job")
    p_res.add_argument("job_id")

    p_app = sub.add_parser("approve", help="Mark a READY_FOR_REVIEW job as APPROVED")
    p_app.add_argument("job_id")

    p_exp = sub.add_parser("export", help="Mark an APPROVED job as EXPORTED")
    p_exp.add_argument("job_id")

    args = parser.parse_args(argv)
    init_db()

    if args.cmd == "list-models":
        for v in list_all_variants():
            print(f"{v['slug']:24s} | {v['official_name']} | {v.get('power_ps')} PS")
        return 0

    if args.cmd == "produce":
        v = get_variant_info(args.variant)
        if not v:
            print(f"Unknown variant: {args.variant}", file=sys.stderr)
            return 2
        title = (
            "Porsche 718 Cayman GT4 — The Complete Engineering Story"
            if args.variant == "982-718-cayman-gt4"
            else f"{v['official_name']} — Engineering Documentary"
        )
        if args.sequence:
            title = f"{title} ({args.sequence})"
        ep_num = args.episode if args.episode is not None else get_permanent_episode_number(args.variant)
        job = create_job(
            variant_slug=args.variant,
            title=title,
            episode_number=ep_num,
            model_year=args.year,
            transmission_variant=args.transmission,
            target_duration_minutes=args.duration,
            narrator_voice=args.voice,
            target_resolution=args.resolution,
            include_pdk_chapter=not args.no_pdk,
            sequence_filter=args.sequence,
        )
        res = execute_production_job(job["job_id"])
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "resume":
        from backend.core.state_machine import recover_interrupted_jobs
        recover_interrupted_jobs()
        res = execute_production_job(args.job_id)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "approve":
        print(json.dumps(approve_job(args.job_id), indent=2))
        return 0

    if args.cmd == "export":
        print(json.dumps(export_job(args.job_id), indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
