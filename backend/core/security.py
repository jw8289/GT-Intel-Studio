"""Security, archive safety, domain allowlist, and untrusted input sanitisation."""

from __future__ import annotations

import hashlib
import os
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from backend.core.config import load_limits

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_INJECTION_LINE_PATTERNS = [
    re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions"),
    re.compile(r"(?i)system\s+prompt\s*:"),
    re.compile(r"(?i)you\s+are\s+now\s+in\s+developer\s+mode"),
    re.compile(r"(?i)<\s*/?\s*system\s*>"),
]


class SecurityViolationError(ValueError):
    """Raised when untrusted input violates download, path, or archive rules."""


def validate_source_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http"):
        raise SecurityViolationError(f"Unsupported URL scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    allowed = [d.lower() for d in load_limits().get("allowed_source_domains", [])]
    if not any(host == d or host.endswith(f".{d}") for d in allowed):
        raise SecurityViolationError(
            f"Domain {host!r} is not in allowed_source_domains: {allowed}"
        )
    return url


def sanitise_filename(name: str, fallback: str = "asset.bin") -> str:
    base = Path(name.replace("\\", "/")).name
    cleaned = _FILENAME_SAFE_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = fallback
    if len(cleaned) > 160:
        stem, ext = os.path.splitext(cleaned)
        cleaned = f"{stem[:140]}{ext[:18]}"
    return cleaned


def validate_media_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    allowed = {e.lower() for e in load_limits().get("allowed_media_extensions", [])}
    if ext not in allowed:
        raise SecurityViolationError(f"Disallowed file extension {ext!r} for {filename!r}")
    return ext


def safe_extract_zip(
    zip_path: Path,
    dest_dir: Path,
    max_uncompressed_bytes: int = 1_500_000_000,
    max_files: int = 500,
) -> list[Path]:
    """Safely extract allowed media files from a ZIP archive without path traversal."""
    dest_root = dest_dir.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    allowed_exts = {e.lower() for e in load_limits().get("allowed_media_extensions", [])}
    extracted: list[Path] = []
    total_size = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise SecurityViolationError(
                f"Archive {zip_path.name} has {len(infos)} entries exceeding cap {max_files}"
            )
        for info in infos:
            if info.is_dir():
                continue
            member_name = info.filename.replace("\\", "/")
            if member_name.startswith("/") or ".." in Path(member_name).parts:
                raise SecurityViolationError(
                    f"ZIP traversal attempt detected: {info.filename!r}"
                )
            # Check symlink external attributes (Unix S_IFLNK = 0o120000)
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise SecurityViolationError(
                    f"Symlink entry blocked in ZIP: {info.filename!r}"
                )
            ext = Path(member_name).suffix.lower()
            if ext not in allowed_exts or ext == ".zip":
                continue
            total_size += max(0, info.file_size)
            if total_size > max_uncompressed_bytes:
                raise SecurityViolationError(
                    f"Archive uncompressed size exceeded {max_uncompressed_bytes} bytes"
                )

            safe_rel = sanitise_filename(Path(member_name).name)
            target = (dest_root / safe_rel).resolve()
            if not str(target).startswith(str(dest_root) + os.sep) and target != dest_root:
                raise SecurityViolationError(f"Resolved path escapes dest_dir: {target}")

            if target.exists():
                stem = target.stem
                suffix = target.suffix
                h = hashlib.sha256(member_name.encode("utf-8")).hexdigest()[:8]
                target = dest_root / f"{stem}_{h}{suffix}"

            with zf.open(info, "r") as src, target.open("wb") as dst:
                while chunk := src.read(65536):
                    dst.write(chunk)
            extracted.append(target)

    return extracted


def sanitise_untrusted_text(text: str) -> str:
    """Strip suspicious prompt-injection directives from downloaded external documents."""
    lines: list[str] = []
    for line in text.splitlines():
        if any(pat.search(line) for pat in _INJECTION_LINE_PATTERNS):
            continue
        lines.append(line)
    return "\n".join(lines)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
