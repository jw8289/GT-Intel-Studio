"""Tests for pronunciation dictionary, asset model isolation, script verification, and adversarial QA."""

from __future__ import annotations

from backend.agents.asset_librarian import _classify_asset
from backend.agents.audio_engineer import apply_pronunciation_dictionary
from backend.agents.scriptwriter import verify_script


def test_pronunciation_dictionary_covers_all_required_terms():
    sample = "Porsche Weissach Nürburgring Nordschleife Cayman PASM PDK PCCB Clubsport."
    spoken = apply_pronunciation_dictionary(sample)
    for orig in ("Porsche", "Weissach", "Nürburgring", "Nordschleife", "Cayman", "PASM", "PDK", "PCCB", "Clubsport"):
        assert orig not in spoken, f"Term {orig!r} was not phonetically mapped in {spoken!r}"


def test_asset_librarian_rejects_sibling_spyder_and_gt4_rs():
    _, _, _, rej_spyder = _classify_asset("P19_0564_a3_rgb.jpg", "Technical illustrations", 5040, 3564, "982-718-cayman-gt4")
    assert rej_spyder is not None and "Spyder" in rej_spyder

    _, _, _, rej_rs = _classify_asset("S21_5254_fine.jpg", "718 Cayman GT4 RS", 4961, 3307, "982-718-cayman-gt4")
    assert rej_rs is not None and "GT4 RS" in rej_rs

    atype, subj, _, rej_ok = _classify_asset("P19_0440_a3_rgb.jpg", "Technical illustrations", 5040, 3564, "982-718-cayman-gt4")
    assert rej_ok is None
    assert atype == "engineering_illustration"
    assert subj == "engine_architecture"


def test_script_verifier_catches_missing_citations_and_pdk_leak():
    bad_script = {
        "chapters": [
            {
                "chapter_number": 2,
                "is_pdk_evolution": False,
                "paragraphs": [
                    {
                        "paragraph_id": "p1",
                        "narration": "Peak torque reaches 430 Nm and 0 to 100 takes 3.9 seconds.",
                        "transmission_variant": "manual_6",
                        "fact_ids": [],
                        "source_ids": [],
                    }
                ],
            }
        ]
    }
    issues = verify_script(bad_script)
    codes = {i["code"] for i in issues}
    assert "SCRIPT_MISSING_CITATION" in codes
    assert "TRANSMISSION_CONFLATION" in codes


def test_central_branding_assets_and_permanent_episode_registry():
    from backend.agents.branding import BRAND_INTRO_4K, BRAND_SONIC_10S, BRAND_SONIC_4S, BRAND_TRAILER_4K, load_brand_spec
    from backend.core.config import get_permanent_episode_number

    assert get_permanent_episode_number("982-718-cayman-gt4") == 1
    assert get_permanent_episode_number("992-1-gt3") == 2
    assert get_permanent_episode_number("981-cayman-gt4") == 3
    assert get_permanent_episode_number("unlisted-future-gt") >= 23

    spec = load_brand_spec()
    assert "Not an official Porsche publication" in spec["disclaimer"]
    assert BRAND_SONIC_10S.exists() and BRAND_SONIC_10S.stat().st_size > 100_000
    assert BRAND_SONIC_4S.exists() and BRAND_SONIC_4S.stat().st_size > 50_000
    assert BRAND_INTRO_4K.exists() and BRAND_INTRO_4K.stat().st_size > 100_000
    assert BRAND_TRAILER_4K.exists() and BRAND_TRAILER_4K.stat().st_size > 50_000

