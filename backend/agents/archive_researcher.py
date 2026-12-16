"""Agent 1 — Archive Researcher: discovers and catalogues official Porsche press sources."""

from __future__ import annotations

import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import fitz  # PyMuPDF
import httpx
from bs4 import BeautifulSoup

from backend.core.config import (
    CONFIGS_DIR,
    SOURCES_DIR,
    get_variant_info,
    load_uk_msrp_reference,
)
from backend.core.db import get_conn, utcnow_iso
from backend.core.security import (
    SecurityViolationError,
    sanitise_filename,
    sanitise_untrusted_text,
    sha256_file,
    sha256_text,
    validate_source_url,
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 GTIntelStudio/1.0"
)


def _load_model_archives() -> dict[str, Any]:
    return json.loads((CONFIGS_DIR / "model_archives.json").read_text(encoding="utf-8"))


def _extract_pdf_text_by_page(pdf_path: Path, out_txt_path: Path) -> int:
    doc = fitz.open(pdf_path)
    chunks: list[str] = []
    for i, page in enumerate(doc, start=1):
        txt = sanitise_untrusted_text(page.get_text("text"))
        chunks.append(f"=== [PAGE {i}] ===\n{txt.strip()}\n")
    out_txt_path.write_text("\n".join(chunks), encoding="utf-8")
    return len(doc)


def _extract_html_text(html: str, out_txt_path: Path) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    lines = [f"# {title}\n"] if title else []
    for el in main.find_all(["h1", "h2", "h3", "h4", "p", "li", "td", "th"]):
        txt = " ".join(el.get_text(" ", strip=True).split())
        if txt and len(txt) > 2:
            lines.append(txt)
    cleaned = sanitise_untrusted_text("\n".join(lines))
    out_txt_path.write_text(cleaned, encoding="utf-8")
    return cleaned


def _fetch_url_cached(
    client: httpx.Client,
    url: str,
    dest_path: Path,
    max_bytes: int = 400_000_000,
) -> tuple[Path, str, int]:
    validate_source_url(url)
    if dest_path.exists() and dest_path.stat().st_size > 0:
        return dest_path, "cached", dest_path.stat().st_size

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")
    total = 0
    ct = ""
    with client.stream("GET", url, follow_redirects=True, timeout=60.0) as resp:
        resp.raise_for_status()
        ct = resp.headers.get("content-type", "")
        with tmp_path.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=65536):
                total += len(chunk)
                if total > max_bytes:
                    tmp_path.unlink(missing_ok=True)
                    raise SecurityViolationError(
                        f"Download exceeded max_bytes={max_bytes} for {url}"
                    )
                fh.write(chunk)
    tmp_path.replace(dest_path)
    return dest_path, ct, total


def _upsert_source(
    *,
    source_id: str,
    variant_slug: str,
    title: str,
    source_type: str,
    priority_rank: int,
    source_url: str,
    publication_date: str | None,
    local_path: Path,
    content_type: str,
    extracted_text_path: Path | None,
    attribution: str,
    permission_status: str,
    notes: str = "",
    db_path: Path | None = None,
) -> None:
    digest = sha256_file(local_path)
    size = local_path.stat().st_size
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO sources (
                source_id, variant_slug, title, source_type, priority_rank,
                source_url, publication_date, download_date, local_path,
                sha256, content_type, byte_size, extracted_text_path,
                attribution, permission_status, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_url) DO UPDATE SET
                title = excluded.title,
                local_path = excluded.local_path,
                sha256 = excluded.sha256,
                byte_size = excluded.byte_size,
                extracted_text_path = excluded.extracted_text_path,
                permission_status = excluded.permission_status,
                notes = excluded.notes
            """,
            (
                source_id,
                variant_slug,
                title,
                source_type,
                priority_rank,
                source_url,
                publication_date,
                utcnow_iso(),
                str(local_path),
                digest,
                content_type,
                size,
                str(extracted_text_path) if extracted_text_path else None,
                attribution,
                permission_status,
                notes,
            ),
        )


def run_archive_researcher(
    variant_slug: str,
    *,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Discover, download, and index official Porsche press sources for variant_slug."""
    variant = get_variant_info(variant_slug)
    if not variant:
        raise ValueError(f"Unknown Porsche GT variant slug: {variant_slug!r}")

    archives = _load_model_archives()
    model_cfg = archives.get("models", {}).get(variant_slug)
    if not model_cfg:
        raise ValueError(
            f"No archive configuration found for {variant_slug!r} in configs/model_archives.json"
        )

    variant_src_dir = SOURCES_DIR / variant_slug
    variant_src_dir.mkdir(parents=True, exist_ok=True)
    exclude_kw = [k.lower() for k in model_cfg.get("exclude_keywords", [])]

    discovered_zips: list[dict[str, Any]] = []
    discovered_images: list[dict[str, Any]] = []
    discovered_videos: list[dict[str, Any]] = []
    inaccessible_sources: list[dict[str, str]] = []
    registered_sources: list[dict[str, Any]] = []

    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.9"}
    discovered_subpages: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    with httpx.Client(headers=headers, follow_redirects=True, timeout=45.0) as client:
        # 1. Fetch primary configured entry URLs
        for entry in model_cfg.get("primary_entry_urls", []):
            url = entry["url"]
            if url in seen_urls:
                continue
            seen_urls.add(url)
            stype = entry["source_type"]
            sid = f"src-{sha256_text(url)[:10]}"
            try:
                if stype.endswith("_pdf") or url.lower().endswith(".pdf"):
                    fname = sanitise_filename(url.split("/")[-1].split("?")[0] or f"{sid}.pdf")
                    if not fname.lower().endswith(".pdf"):
                        fname += ".pdf"
                    local_pdf = variant_src_dir / fname
                    _, ct, _ = _fetch_url_cached(client, url, local_pdf)
                    txt_path = local_pdf.with_suffix(".txt")
                    pages = _extract_pdf_text_by_page(local_pdf, txt_path)
                    _upsert_source(
                        source_id=sid,
                        variant_slug=variant_slug,
                        title=entry["title"],
                        source_type=stype,
                        priority_rank=entry["priority_rank"],
                        source_url=url,
                        publication_date=entry.get("publication_date"),
                        local_path=local_pdf,
                        content_type=ct or "application/pdf",
                        extracted_text_path=txt_path,
                        attribution="© Dr. Ing. h.c. F. Porsche AG",
                        permission_status="verified_press_archive",
                        notes=f"Extracted {pages} pages",
                        db_path=db_path,
                    )
                    registered_sources.append(
                        {"source_id": sid, "title": entry["title"], "url": url, "type": stype}
                    )
                else:
                    fname = sanitise_filename(f"{sid}_{url.split('/')[-1] or 'index.html'}")
                    if not fname.lower().endswith(".html"):
                        fname += ".html"
                    local_html = variant_src_dir / fname
                    _, ct, _ = _fetch_url_cached(client, url, local_html)
                    html = local_html.read_text(encoding="utf-8", errors="ignore")
                    txt_path = local_html.with_suffix(".txt")
                    _extract_html_text(html, txt_path)
                    _upsert_source(
                        source_id=sid,
                        variant_slug=variant_slug,
                        title=entry["title"],
                        source_type=stype,
                        priority_rank=entry["priority_rank"],
                        source_url=url,
                        publication_date=entry.get("publication_date"),
                        local_path=local_html,
                        content_type=ct or "text/html",
                        extracted_text_path=txt_path,
                        attribution="© Dr. Ing. h.c. F. Porsche AG",
                        permission_status="verified_press_archive",
                        db_path=db_path,
                    )
                    registered_sources.append(
                        {"source_id": sid, "title": entry["title"], "url": url, "type": stype}
                    )

                    # Discover linked subpages, PDFs, ZIPs, and media inside press_kit_hub or press_release_html
                    if stype in ("press_kit_hub", "press_release_html"):
                        soup = BeautifulSoup(html, "html.parser")
                        base_prefix = url.rsplit(".html", 1)[0] + "/"
                        if stype == "press_kit_hub":
                            for a in soup.find_all("a", href=True):
                                abs_url = urljoin(url, a["href"])
                                link_txt = " ".join(a.get_text(" ", strip=True).split())
                                if abs_url.startswith(base_prefix) and abs_url.endswith(".html"):
                                    if abs_url not in seen_urls:
                                        seen_urls.add(abs_url)
                                        discovered_subpages.append(
                                            {
                                                "url": abs_url,
                                                "title": link_txt or abs_url.split("/")[-1],
                                                "publication_date": entry.get("publication_date"),
                                            }
                                        )
                                elif "newsroom.porsche.com/download/?id=" in abs_url:
                                    label_el = a.find_parent("li") or a.parent
                                    label = " ".join(label_el.get_text(" ", strip=True).split())[:160] if label_el else link_txt
                                    lower_label = label.lower()
                                    excluded_hit = [
                                        kw for kw in exclude_kw if kw in lower_label and variant["short_name"].lower() not in lower_label
                                    ]
                                    discovered_zips.append(
                                        {
                                            "url": abs_url,
                                            "label": label,
                                            "excluded_reason": f"Matched sibling/excluded keyword: {excluded_hit}" if excluded_hit else None,
                                        }
                                    )
                                elif abs_url.lower().endswith((".mp4", ".mov")):
                                    discovered_videos.append({"url": abs_url, "label": link_txt})
                            for va in soup.find_all("a", class_=lambda c: c and "lightbox-video" in str(c)):
                                raw_vurl = (va.get("data-url") or "").strip()
                                vtitle = " ".join((va.get("data-title") or va.get_text(" ", strip=True)).split())
                                low_vt = vtitle.lower()
                                if any(kw in low_vt for kw in exclude_kw) and variant["short_name"].lower() not in low_vt:
                                    continue
                                if "newstv.porsche.com" in raw_vurl:
                                    embed_en = raw_vurl.replace("/de/embed/", "/en/embed/")
                                    try:
                                        validate_source_url(embed_en)
                                        ev_resp = client.get(embed_en, timeout=20.0)
                                        if ev_resp.status_code == 200:
                                            m_pl = re.search(r"playlist\s*=\s*'([A-Za-z0-9+/=]+)'", ev_resp.text)
                                            if m_pl:
                                                pl = json.loads(base64.b64decode(m_pl.group(1)).decode("utf-8"))
                                                for item in pl if isinstance(pl, list) else [pl]:
                                                    cdn = {c.get("quality"): c.get("url") for c in item.get("cdn", []) if c.get("url")}
                                                    best_u = cdn.get("1080p") or cdn.get("720p") or cdn.get("original")
                                                    if best_u:
                                                        validate_source_url(best_u)
                                                        discovered_videos.append({
                                                            "url": best_u,
                                                            "label": vtitle or item.get("headline", "Official Porsche Press Video"),
                                                            "duration_sec": item.get("duration_seconds"),
                                                            "publication_date": entry.get("publication_date"),
                                                            "embed_id": str(item.get("id", "")),
                                                        })
                                    except Exception:
                                        pass

                        for img in soup.find_all("img"):
                            src = img.get("src") or img.get("data-src")
                            if not src:
                                continue
                            abs_img = urljoin(url, src)
                            if "/dam/press-kits/" in abs_img or "/dam/pnr/" in abs_img or "flowcenter" in abs_img:
                                discovered_images.append(
                                    {
                                        "url": abs_img,
                                        "alt": img.get("alt", ""),
                                        "page_url": url,
                                    }
                                )
            except Exception as exc:
                inaccessible_sources.append({"url": url, "reason": str(exc)})

        # 2. Fetch discovered press-kit subpages concurrently
        def _fetch_subpage(sp: dict[str, Any]) -> dict[str, Any]:
            u = sp["url"]
            sid = f"src-{sha256_text(u)[:10]}"
            fname = sanitise_filename(f"{sid}_{u.split('/')[-1]}")
            local_html = variant_src_dir / fname
            _, ct, _ = _fetch_url_cached(client, u, local_html)
            html = local_html.read_text(encoding="utf-8", errors="ignore")
            txt_path = local_html.with_suffix(".txt")
            _extract_html_text(html, txt_path)
            soup = BeautifulSoup(html, "html.parser")
            imgs: list[dict[str, str]] = []
            for img in soup.find_all("img"):
                src = img.get("src") or img.get("data-src")
                if src and ("/dam/press-kits/" in src or "/dam/pnr/" in src):
                    imgs.append(
                        {
                            "url": urljoin(u, src),
                            "alt": img.get("alt", ""),
                            "page_url": u,
                        }
                    )
            return {
                "source_id": sid,
                "url": u,
                "title": f"Press Kit — {sp['title']}",
                "publication_date": sp.get("publication_date"),
                "local_path": local_html,
                "content_type": ct or "text/html",
                "txt_path": txt_path,
                "imgs": imgs,
            }

        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(_fetch_subpage, sp) for sp in discovered_subpages]
            for fut in as_completed(futs):
                try:
                    res = fut.result()
                    _upsert_source(
                        source_id=res["source_id"],
                        variant_slug=variant_slug,
                        title=res["title"],
                        source_type="press_kit_subpage",
                        priority_rank=3,
                        source_url=res["url"],
                        publication_date=res["publication_date"],
                        local_path=res["local_path"],
                        content_type=res["content_type"],
                        extracted_text_path=res["txt_path"],
                        attribution="© Dr. Ing. h.c. F. Porsche AG",
                        permission_status="verified_press_archive",
                        db_path=db_path,
                    )
                    registered_sources.append(
                        {
                            "source_id": res["source_id"],
                            "title": res["title"],
                            "url": res["url"],
                            "type": "press_kit_subpage",
                        }
                    )
                    discovered_images.extend(res["imgs"])
                except Exception as exc:
                    inaccessible_sources.append({"url": "subpage", "reason": str(exc)})

    # 3. Record verified Porsche Cars GB UK launch MSRP provenance
    uk_msrp = load_uk_msrp_reference().get("variants", {}).get(variant_slug)
    if uk_msrp:
        uk_sid = f"src-uk-msrp-{variant_slug}"
        uk_doc = variant_src_dir / f"{variant_slug}_uk_launch_pricing.txt"
        uk_doc.write_text(
            (
                f"Variant: {variant['official_name']}\n"
                f"Launch Year: {uk_msrp['launch_year']}\n"
                f"Original UK Base OTR Price: £{uk_msrp['base_msrp_gbp']:,}\n"
                f"Source Attribution: {uk_msrp['source']}\n"
                f"Note: Authenticated press.porsche.co.uk Press Portal requires accredited press login; "
                f"base UK launch OTR pricing verified via Porsche Cars GB launch release record.\n"
            ),
            encoding="utf-8",
        )
        _upsert_source(
            source_id=uk_sid,
            variant_slug=variant_slug,
            title=f"{uk_msrp['source']} — UK Base OTR Pricing",
            source_type="uk_pricing_reference",
            priority_rank=1,
            source_url=f"urn:gt-intel:uk-msrp:{variant_slug}",
            publication_date=model_cfg.get("launch_date"),
            local_path=uk_doc,
            content_type="text/plain",
            extracted_text_path=uk_doc,
            attribution=uk_msrp["source"],
            permission_status="verified_press_archive",
            db_path=db_path,
        )
        registered_sources.append(
            {"source_id": uk_sid, "title": uk_msrp["source"], "url": f"urn:gt-intel:uk-msrp:{variant_slug}", "type": "uk_pricing_reference"}
        )

    # Log that accredited Porsche UK Press Portal requires login (never bypassed)
    if variant_slug == "982-718-cayman-gt4":
        inaccessible_sources.append(
            {
                "url": "https://press.porsche.co.uk/prod/presse_pag/PressResources.nsf/Content?ReadForm&languageversionid=995129&hl=events-718-cayman-gt4-718-spyder",
                "reason": "Porsche Cars GB Press Portal requires accredited journalist login; authentication not bypassed per SOURCE_POLICY.md.",
            }
        )

    # Persist discovery manifest for Agent 2
    manifest = {
        "variant_slug": variant_slug,
        "discovered_at": utcnow_iso(),
        "registered_sources": registered_sources,
        "discovered_zips": discovered_zips,
        "discovered_images": discovered_images,
        "discovered_videos": discovered_videos,
        "inaccessible_sources": inaccessible_sources,
    }
    manifest_path = variant_src_dir / "discovery_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest
