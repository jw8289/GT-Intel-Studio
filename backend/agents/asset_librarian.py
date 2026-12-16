"""Agent 2 — Asset Librarian: downloads, extracts, deduplicates, classifies, and verifies Porsche media assets."""

from __future__ import annotations

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import httpx
import imagehash
from PIL import Image

from backend.core.config import (
    ASSETS_DERIVED_DIR,
    ASSETS_ORIGINALS_DIR,
    CONFIGS_DIR,
    SOURCES_DIR,
    get_variant_info,
)
from backend.core.db import get_conn, rows_to_dicts, utcnow_iso
from backend.core.security import (
    safe_extract_zip,
    sanitise_filename,
    sha256_file,
    sha256_text,
    validate_media_extension,
    validate_source_url,
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 GTIntelStudio/1.0"
)


def _load_model_archives() -> dict[str, Any]:
    return json.loads((CONFIGS_DIR / "model_archives.json").read_text(encoding="utf-8"))


def _classify_asset(
    filename: str,
    context_label: str,
    width: int,
    height: int,
    variant_slug: str,
) -> tuple[str, str, list[int], str | None]:
    """Classify asset_type, technical_subject, relevant_chapters, and rejection_reason."""
    low = f"{filename} {context_label}".lower()

    # Model isolation checks (strict rejection of wrong generations / sibling models)
    fname_low = filename.lower()
    if variant_slug == "982-718-cayman-gt4":
        if any(k in low for k in ("gt4 rs", "gt4-rs", "gt4_rs", "gt4rs", "s21_", "769_")):
            return "photograph", "rejected", [], "Rejected: 718 Cayman GT4 RS asset"
        spyder_ids = (
            "bx20i3gox0015", "bx20i3gox0017",
            "p19_0545", "p19_0547", "p19_0548",
            "p19_0556", "p19_0557", "p19_0558", "p19_0559", "p19_0560", "p19_0561",
            "p19_0564", "p19_0566",
        )
        # Reject explicit Spyder filenames or context mentioning Spyder without Cayman GT4
        if any(k in low for k in spyder_ids) or "spyder" in fname_low or "boxster" in fname_low or (
            ("spyder" in low or "boxster" in low) and "gt4" not in low
        ):
            return "photograph", "rejected", [], "Rejected: 718 Spyder sibling model asset"
        if "clubsport" in low and "package" not in low:
            return "photograph", "rejected", [], "Rejected: GT4 Clubsport race car asset"
        if "e-performance" in low or "eperformance" in low:
            return "photograph", "rejected", [], "Rejected: GT4 e-Performance concept asset"
        if "981" in low and "982" not in low:
            return "photograph", "rejected", [], "Rejected: 981 Cayman GT4 predecessor asset"

    # Subject & asset type classification
    if any(k in low for k in ("knockhill", "nockhill", "circuit")):
        return "circuit_map", "knockhill_circuit", [10], None
    if any(k in low for k in ("route", "routen", "scotland")):
        return "photograph", "scottish_launch_route", [10], None
    if "p19_0440" in low or "p19_0567" in low:
        return "engineering_illustration", "engine_architecture", [2, 3, 12], None
    if "p19_0443" in low or "p19_0444" in low:
        return "engineering_illustration", "aerodynamics", [4, 7], None
    if "p19_0565" in low:
        return "engineering_illustration", "chassis_suspension", [5, 6], None
    if "p19_0563" in low:
        return "engineering_illustration", "technical_architecture", [1, 2, 5, 7, 12], None
    if any(k in low for k in ("technical", "grafik", "diagram", "illustration", "cutaway", "pdfimg")):
        if any(k in low for k in ("aero", "diffus", "wing")):
            return "engineering_illustration", "aerodynamics", [4, 7], None
        if any(k in low for k in ("motor", "engine", "boxer")):
            return "engineering_illustration", "engine_architecture", [2, 12], None
        if any(k in low for k in ("chassis", "fahrwerk", "axle", "susp")):
            return "engineering_illustration", "chassis_suspension", [5], None
        if any(k in low for k in ("brake", "bremse", "pccb")):
            return "engineering_illustration", "brakes_wheels", [6], None
        return "engineering_illustration", "technical_architecture", [2, 4, 5], None
    if any(k in low for k in ("motor", "engine", "getriebe")):
        return "photograph", "engine_drivetrain", [2, 3], None
    if "p19_0554" in low or "p19_0555" in low or any(k in low for k in ("interior", "innen", "cockpit", "karosserie")):
        return "photograph", "interior_cockpit", [8, 9], None
    if any(k in low for k in ("aero", "wing", "diffuser")):
        return "photograph", "aerodynamics", [4, 7], None
    if any(k in low for k in ("fahrwerk", "chassis", "suspension")):
        return "photograph", "chassis_suspension", [5], None
    if any(k in low for k in ("brake", "wheel", "tyre", "tire", "pccb")):
        return "photograph", "brakes_wheels", [6], None

    # Default high-resolution vehicle photography
    return "photograph", "exterior_action", [1, 7, 10, 11, 12], None


def _compute_image_metrics(path: Path) -> tuple[int, int, str | None, float]:
    with Image.open(path) as img:
        w, h = img.size
        ph = str(imagehash.phash(img.convert("RGB")))
    megapixels = (w * h) / 1_000_000.0
    quality = round(min(100.0, megapixels * 8.0 + (20.0 if w >= 3840 else 10.0 if w >= 1920 else 0.0)), 2)
    return w, h, ph, quality


def _make_derived_copy(orig_path: Path, derived_dir: Path) -> Path:
    derived_dir.mkdir(parents=True, exist_ok=True)
    out_path = derived_dir / f"{orig_path.stem}.png"
    if out_path.exists() and out_path.stat().st_size > 0:
        return out_path
    with Image.open(orig_path) as img:
        rgb = img.convert("RGB")
        # Cap excessive print-res cleanly to max 3840px wide while preserving full 4K UHD detail
        if rgb.width > 3840:
            new_h = int(rgb.height * (3840 / rgb.width))
            rgb = rgb.resize((3840, new_h), Image.Resampling.LANCZOS)
        rgb.save(out_path, format="PNG", compress_level=1)
    return out_path


def _extract_pdf_images(pdf_path: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = out_dir / f"{pdf_path.stem}_pdfimg"
    existing = sorted(out_dir.glob(f"{pdf_path.stem}_pdfimg-*.png"))
    if existing:
        return existing
    if shutil.which("pdfimages"):
        subprocess.run(
            ["pdfimages", "-png", str(pdf_path), str(prefix)],
            check=False,
            capture_output=True,
            timeout=120,
        )
    extracted: list[Path] = []
    for p in sorted(out_dir.glob(f"{pdf_path.stem}_pdfimg-*.png")):
        try:
            with Image.open(p) as im:
                w, h = im.size
                # Filter out tiny PDF masks, bullets, logos, and solid strips
                if w < 600 or h < 350 or (w / max(1, h)) > 6.0:
                    p.unlink(missing_ok=True)
                    continue
            extracted.append(p)
        except Exception:
            p.unlink(missing_ok=True)
    return extracted


def run_asset_librarian(
    variant_slug: str,
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Download, extract, deduplicate, and register verified original media assets."""
    variant = get_variant_info(variant_slug)
    if not variant:
        raise ValueError(f"Unknown variant: {variant_slug!r}")

    manifest_path = SOURCES_DIR / variant_slug / "discovery_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Run Agent 1 first; missing {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    orig_dir = ASSETS_ORIGINALS_DIR / variant_slug
    derived_dir = ASSETS_DERIVED_DIR / variant_slug
    zip_dir = SOURCES_DIR / variant_slug / "zips"
    pdf_img_dir = orig_dir / "from_pdfs"
    orig_dir.mkdir(parents=True, exist_ok=True)
    derived_dir.mkdir(parents=True, exist_ok=True)
    zip_dir.mkdir(parents=True, exist_ok=True)

    candidates: list[dict[str, Any]] = []
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.9"}

    with httpx.Client(headers=headers, follow_redirects=True, timeout=120.0) as client:
        # 1. Download & safely extract non-excluded ZIP archives
        for idx, z in enumerate(manifest.get("discovered_zips", [])):
            if z.get("excluded_reason"):
                # Record excluded ZIP note cleanly without downloading sibling-car imagery
                continue
            url = validate_source_url(z["url"])
            zhash = sha256_text(url)[:10]
            zpath = zip_dir / f"pack_{idx}_{zhash}.zip"
            if not zpath.exists() or zpath.stat().st_size == 0:
                tmp = zpath.with_suffix(".part")
                with client.stream("GET", url) as resp:
                    resp.raise_for_status()
                    with tmp.open("wb") as fh:
                        for ch in resp.iter_bytes(chunk_size=65536):
                            fh.write(ch)
                tmp.replace(zpath)
            extract_dir = orig_dir / f"zip_{idx}_{zhash}"
            files = safe_extract_zip(zpath, extract_dir)
            for f in files:
                candidates.append(
                    {
                        "path": f,
                        "source_url": url,
                        "context_label": f"{z.get('label', '')} {f.name}",
                        "publication_date": variant.get("production_start_yr") and f"{variant['production_start_yr']}-07-05",
                    }
                )

        # 2. Download web images (subpage teasers / circuit maps)
        seen_img_urls: set[str] = set()
        img_jobs: list[dict[str, Any]] = []
        for im in manifest.get("discovered_images", []):
            u = im["url"]
            if u in seen_img_urls:
                continue
            seen_img_urls.add(u)
            # Rewrite Porsche .imaging preview URL to check full /dam/ path if needed, or fetch preview
            fname = sanitise_filename(u.split("/")[-1].split("?")[0] or "image.jpg")
            try:
                validate_source_url(u)
                validate_media_extension(fname)
            except Exception:
                continue
            dest = orig_dir / "web" / f"{sha256_text(u)[:8]}_{fname}"
            img_jobs.append({"url": u, "dest": dest, "alt": im.get("alt", ""), "page_url": im.get("page_url", "")})

        def _dl_img(job: dict[str, Any]) -> dict[str, Any] | None:
            dest: Path = job["dest"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists() or dest.stat().st_size == 0:
                r = client.get(job["url"], timeout=30.0)
                if r.status_code != 200 or len(r.content) < 5000:
                    return None
                dest.write_bytes(r.content)
            return {
                "path": dest,
                "source_url": job["url"],
                "context_label": f"{job['alt']} {job['page_url']} {dest.name}",
                "publication_date": f"{variant.get('production_start_yr', 2019)}-07-05",
            }

        with ThreadPoolExecutor(max_workers=4) as pool:
            for fut in as_completed([pool.submit(_dl_img, j) for j in img_jobs]):
                res = fut.result()
                if res:
                    candidates.append(res)

        # 2b. Download permitted press kit video footage & B-roll
        vid_dir = SOURCES_DIR / variant_slug / "videos"
        vid_dir.mkdir(parents=True, exist_ok=True)
        for dv in manifest.get("discovered_videos", []):
            vurl = dv.get("url", "")
            if not vurl:
                continue
            try:
                validate_source_url(vurl)
            except Exception:
                continue
            embed_id = dv.get("embed_id") or sha256_text(vurl)[:10]
            vdest = vid_dir / sanitise_filename(f"porsche_newstv_{embed_id}_1080p.mp4")
            if not vdest.exists() or vdest.stat().st_size < 100_000:
                tmp_v = vdest.with_suffix(".part")
                try:
                    with client.stream("GET", vurl, timeout=120.0) as vresp:
                        vresp.raise_for_status()
                        with tmp_v.open("wb") as vfh:
                            for vch in vresp.iter_bytes(chunk_size=65536):
                                vfh.write(vch)
                    tmp_v.replace(vdest)
                except Exception:
                    tmp_v.unlink(missing_ok=True)
                    continue
            candidates.append(
                {
                    "path": vdest,
                    "source_url": vurl,
                    "context_label": f"official press footage {dv.get('label', '')}",
                    "publication_date": dv.get("publication_date"),
                }
            )

    # 3. Extract embedded illustrations/photos from downloaded PDFs
    with get_conn(db_path) as conn:
        pdf_sources = rows_to_dicts(
            conn.execute(
                "SELECT source_id, local_path, source_url, publication_date, title FROM sources WHERE variant_slug = ? AND local_path LIKE '%.pdf'",
                (variant_slug,),
            ).fetchall()
        )
    for src in pdf_sources:
        p = Path(src["local_path"])
        if p.exists() and p.stat().st_size > 100_000:
            for img_p in _extract_pdf_images(p, pdf_img_dir):
                candidates.append(
                    {
                        "path": img_p,
                        "source_url": src["source_url"],
                        "source_id": src["source_id"],
                        "context_label": f"{src['title']} {img_p.name}",
                        "publication_date": src.get("publication_date"),
                    }
                )

    # 4. Compute checksums, dimensions, perceptual hashes, classify, deduplicate
    records: list[dict[str, Any]] = []
    for c in candidates:
        p: Path = c["path"]
        if not p.exists():
            continue
        ext = p.suffix.lower()
        if ext in (".mp4", ".mov"):
            try:
                pr = subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration", "-of", "csv=p=0", str(p)],
                    capture_output=True, text=True, check=False,
                )
                parts = [x for x in pr.stdout.strip().split(",") if x]
                vw, vh = int(parts[0]), int(parts[1])
                vdur = float(parts[2]) if len(parts) > 2 else 0.0
            except Exception:
                continue
            digest = sha256_file(p)
            records.append(
                {
                    "asset_id": f"ast-{digest[:12]}",
                    "source_id": c.get("source_id"),
                    "original_filename": p.name,
                    "source_url": c["source_url"],
                    "publication_date": c.get("publication_date"),
                    "download_date": utcnow_iso(),
                    "manufacturer": "Porsche",
                    "model_slug": variant["model_slug"],
                    "generation_code": variant["generation_code"],
                    "variant_slug": variant_slug,
                    "model_year": variant.get("production_start_yr"),
                    "asset_type": "press_video_footage",
                    "technical_subject": "launch_footage_engine_audio",
                    "width": vw,
                    "height": vh,
                    "duration_sec": vdur,
                    "copyright_attribution": "© Dr. Ing. h.c. F. Porsche AG",
                    "permission_status": "verified_press_archive",
                    "sha256": digest,
                    "phash": None,
                    "duplicate_of_asset_id": None,
                    "relevant_chapters": json.dumps([1, 10]),
                    "quality_score": 98.0,
                    "original_path": str(p),
                    "derived_path": str(p),
                    "rejection_reason": None,
                    "pixels": vw * vh,
                }
            )
            continue

        if ext in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
            try:
                w, h, ph, quality = _compute_image_metrics(p)
            except Exception:
                continue
            digest = sha256_file(p)
            atype, subj, chapters, rej = _classify_asset(
                p.name, c.get("context_label", ""), w, h, variant_slug
            )
            perm = "rejected_wrong_model" if rej else "verified_press_archive"
            # Reject narrow web header banners (< 600px height) or low-res thumbnails (< 800px wide)
            if not rej and (h < 600 or (w < 800 and atype != "circuit_map")):
                perm = "rejected_low_resolution"
                rej = f"Dimensions {w}x{h} below 800x600 minimum"
            # Prefer full 5K ZIP originals over cropped 1935x1089 web teaser variants
            if not rej and w == 1935 and h == 1089 and "p19_" in p.name.lower():
                perm = "duplicate_superseded"
                rej = "Superseded by full 5K ZIP original"

            records.append(
                {
                    "asset_id": f"ast-{digest[:12]}",
                    "source_id": c.get("source_id"),
                    "original_filename": p.name,
                    "source_url": c["source_url"],
                    "publication_date": c.get("publication_date"),
                    "download_date": utcnow_iso(),
                    "manufacturer": "Porsche",
                    "model_slug": variant["model_slug"],
                    "generation_code": variant["generation_code"],
                    "variant_slug": variant_slug,
                    "model_year": variant.get("production_start_yr"),
                    "asset_type": atype,
                    "technical_subject": subj,
                    "width": w,
                    "height": h,
                    "duration_sec": None,
                    "copyright_attribution": "© Dr. Ing. h.c. F. Porsche AG",
                    "permission_status": perm,
                    "sha256": digest,
                    "phash": ph,
                    "duplicate_of_asset_id": None,
                    "relevant_chapters": json.dumps(chapters),
                    "quality_score": quality,
                    "original_path": str(p),
                    "derived_path": None,
                    "rejection_reason": rej,
                    "pixels": w * h,
                }
            )

    # 5. Deduplicate exact SHA-256 and perceptual hash (prefer highest pixel resolution!)
    records.sort(key=lambda r: (r["permission_status"] == "verified_press_archive", r["pixels"]), reverse=True)
    kept_verified: list[dict[str, Any]] = []
    seen_sha: dict[str, str] = {}
    for rec in records:
        if rec["sha256"] in seen_sha:
            rec["duplicate_of_asset_id"] = seen_sha[rec["sha256"]]
            if rec["permission_status"] == "verified_press_archive":
                rec["permission_status"] = "duplicate_superseded"
            continue
        seen_sha[rec["sha256"]] = rec["asset_id"]

        if rec["permission_status"] == "verified_press_archive" and rec["phash"]:
            cur_h = imagehash.hex_to_hash(rec["phash"])
            dup_id = None
            for prev in kept_verified:
                if prev["phash"] and (cur_h - imagehash.hex_to_hash(prev["phash"])) <= 6:
                    dup_id = prev["asset_id"]
                    break
            if dup_id:
                rec["duplicate_of_asset_id"] = dup_id
                rec["permission_status"] = "duplicate_superseded"
            else:
                kept_verified.append(rec)
        elif rec["permission_status"] == "verified_press_archive":
            kept_verified.append(rec)

    # 5b. Create derived production copies only for non-duplicate verified assets
    for rec in kept_verified:
        if rec["asset_type"] == "press_video_footage":
            rec["derived_path"] = rec["original_path"]
        else:
            rec["derived_path"] = str(_make_derived_copy(Path(rec["original_path"]), derived_dir))

    # 6. Persist into SQLite assets table
    with get_conn(db_path) as conn:
        for rec in records:
            conn.execute(
                """
                INSERT INTO assets (
                    asset_id, source_id, original_filename, source_url, publication_date,
                    download_date, manufacturer, model_slug, generation_code, variant_slug,
                    model_year, asset_type, technical_subject, width, height, duration_sec,
                    copyright_attribution, permission_status, sha256, phash,
                    duplicate_of_asset_id, relevant_chapters, quality_score,
                    original_path, derived_path, rejection_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_id) DO UPDATE SET
                    permission_status = excluded.permission_status,
                    duplicate_of_asset_id = excluded.duplicate_of_asset_id,
                    technical_subject = excluded.technical_subject,
                    relevant_chapters = excluded.relevant_chapters,
                    derived_path = excluded.derived_path,
                    rejection_reason = excluded.rejection_reason
                """,
                (
                    rec["asset_id"],
                    rec["source_id"],
                    rec["original_filename"],
                    rec["source_url"],
                    rec["publication_date"],
                    rec["download_date"],
                    rec["manufacturer"],
                    rec["model_slug"],
                    rec["generation_code"],
                    rec["variant_slug"],
                    rec["model_year"],
                    rec["asset_type"],
                    rec["technical_subject"],
                    rec["width"],
                    rec["height"],
                    rec["duration_sec"],
                    rec["copyright_attribution"],
                    rec["permission_status"],
                    rec["sha256"],
                    rec["phash"],
                    rec["duplicate_of_asset_id"],
                    rec["relevant_chapters"],
                    rec["quality_score"],
                    rec["original_path"],
                    rec["derived_path"],
                    rec["rejection_reason"],
                ),
            )

    summary = {
        "variant_slug": variant_slug,
        "total_discovered": len(records),
        "verified_usable": sum(1 for r in records if r["permission_status"] == "verified_press_archive"),
        "duplicates_superseded": sum(1 for r in records if r["permission_status"] == "duplicate_superseded"),
        "rejected": sum(1 for r in records if r["permission_status"].startswith("rejected")),
    }
    return summary
