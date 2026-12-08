"""Owner 2026-12-07 (India explainer: 19 Grok stills took 23.7 min): a beat that needs no movement takes the fast static AI
image (Cloudflare FLUX first) before Grok; Grok only where a moving clip is needed."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import roadmap, rung_walk, physics_react, atlas_beats

PLAIN = "He kept the phone in a drawer at home for five months."


def test_plain_line_static_image_before_grok(monkeypatch):
    for names in (roadmap.chain(PLAIN, has_source=True), rung_walk.walk_names(PLAIN)):
        assert names.index("ai_image") < names.index("grok"), names


def test_movement_line_keeps_grok_ahead(monkeypatch):
    monkeypatch.setattr(physics_react, "triggered", lambda vo: True)
    names = rung_walk.walk_names("The missile launches and the debris falls.")
    assert names.index("grok") < names.index("ai_image")
    assert rung_walk.motion_needed("anything") is True


def test_no_text_keeps_the_shared_order():
    names = rung_walk.walk_names()
    assert names.index("grok") < names.index("ai_image")
