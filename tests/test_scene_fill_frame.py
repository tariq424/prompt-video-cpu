"""Owner 2026-12-02: the Moody's glass scene was empty for its first second, tiny, and never showed the $120B it was about."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import scene_beats as sb  # noqa: E402

MOODY = "Moody's Analytics projects a one hundred twenty billion dollar AI revenue shortfall by twenty thirty."


def _scene(objs):
    return {"look": "glass", "title": "Shortfall", "objects": objs}


def test_figure_label():
    assert sb.figure_label(MOODY) == "$120B"
    assert sb.figure_label("It rose to forty percent.") == "40%"
    assert sb.figure_label("Revenue of 72 million dollars.") == "$72M"
    assert sb.figure_label("He waited for years.") is None


def test_the_headline_figure_is_shown_and_the_scene_starts_at_once():
    out = sb.clean(_scene([{"kind": "path", "points": [[-1, 0, 0], [1, 0, 0.5]], "enter": 1.2, "size": "m"},
                           {"kind": "question", "enter": 2.4, "size": "s"}]), 6.0, MOODY)
    scr = [o for o in out["objects"] if o["kind"] == "screen"]
    assert scr and scr[0]["text"] == "$120B" and scr[0]["size"] == "l"
    assert min(o["enter"] for o in out["objects"]) <= 0.4


def test_a_year_on_the_screen_gives_way_to_the_figure():
    out = sb.clean(_scene([{"kind": "document", "enter": 0.3}, {"kind": "screen", "text": "2030", "enter": 3.0}]), 6.0, MOODY)
    assert [o["text"] for o in out["objects"] if o["kind"] == "screen"] == ["$120B"]


def test_a_late_scene_is_pulled_forward_and_small_objects_grow():
    out = sb.clean(_scene([{"kind": "document", "enter": 2.0, "size": "s"}, {"kind": "check", "enter": 3.0, "size": "m"}]), 6.0,
                   "The report was confirmed.")
    assert [o["enter"] for o in out["objects"]] == [0.3, 1.3] and [o["size"] for o in out["objects"]] == ["m", "l"]


def test_the_scene_panel_sits_above_the_captions():
    js = (Path(__file__).resolve().parents[1] / "app" / "studio" / "stage_kit" / "templates" / "scene-atlas.js").read_text(encoding="utf-8")
    assert "const top = (PORTRAIT ? 220 : 70) * u + pad;" in js and "line0 = '';" in js


def test_the_ais_own_figure_screen_is_not_doubled():
    out = sb.clean(_scene([{"kind": "screen", "text": "120B", "enter": 0.3}, {"kind": "document", "enter": 0.5}]), 6.0, MOODY)
    assert [o["text"] for o in out["objects"] if o["kind"] == "screen"] == ["$120B"]
