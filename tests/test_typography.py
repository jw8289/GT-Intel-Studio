from PIL import ImageFont

from backend.core.typography import FACE_FILES, FONT_DIR, font_face_css

def test_bundled_barlow_fonts_load():
    for family, _, filename in FACE_FILES:
        font = ImageFont.truetype(str(FONT_DIR / filename), 24)
        assert font.getname()[0] == family
    css = font_face_css()
    assert css.count("@font-face") == len(FACE_FILES)
    assert "data:font/ttf;base64," in css
