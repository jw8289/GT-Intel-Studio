"""PTPA-PC typography, bundled under SIL OFL 1.1 for offline video rendering."""
from __future__ import annotations

import base64
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "branding" / "fonts"
TYPOGRAPHY_VERSION = "ptpa-barlow-v1"
FONT_SANS = FONT_DIR / "Barlow-Regular.ttf"
FONT_BOLD = FONT_DIR / "BarlowSemiCondensed-Bold.ttf"
FONT_INST = FONT_DIR / "BarlowSemiCondensed-Regular.ttf"
FONT_INST_BOLD = FONT_DIR / "BarlowSemiCondensed-SemiBold.ttf"

FACE_FILES = (
    ("Barlow", 300, "Barlow-Light.ttf"),
    ("Barlow", 400, "Barlow-Regular.ttf"),
    ("Barlow", 700, "Barlow-Bold.ttf"),
    ("Barlow", 800, "Barlow-ExtraBold.ttf"),
    ("Barlow Semi Condensed", 400, "BarlowSemiCondensed-Regular.ttf"),
    ("Barlow Semi Condensed", 600, "BarlowSemiCondensed-SemiBold.ttf"),
    ("Barlow Semi Condensed", 700, "BarlowSemiCondensed-Bold.ttf"),
)

def font_face_css() -> str:
    """Inline fonts so Chromium renders deterministically without network access."""
    rules = []
    for family, weight, filename in FACE_FILES:
        data = base64.b64encode((FONT_DIR / filename).read_bytes()).decode("ascii")
        rules.append(f'@font-face {{font-family:"{family}";font-weight:{weight};font-style:normal;src:url(data:font/ttf;base64,{data}) format("truetype");}}')
    return "\n".join(rules)
