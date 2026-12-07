"""owner 2026-12-06 (AI reckoning Short): "Shorts must use the same Asset Bible and depth-mesh variety as the Explainers. If a
Short has to show the same picture twice, it must use a different camera move (orbit, dolly, crane)"."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import beat_smoke, camera_moves as cm, short_variety  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _pre_legal(monkeypatch):
    """These pin the pre-2026-12-07 behaviour of other modules; the legal gate (test_legal_gate.py) is tested on its own."""
    from studio import legal_gate
    monkeypatch.setattr(legal_gate, "enforce", lambda *a, **k: 0.0)
    monkeypatch.setattr(legal_gate, "manifest", lambda *a, **k: {})



def _img(p, seed=0):
    import numpy as np, cv2
    p.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(p), (np.random.default_rng(seed).random((360, 640, 3)) * 255).astype("uint8"))
    return p


def _words(text, t0, step=0.4):
    return [[w, round(t0 + k * step, 2), round(t0 + k * step + 0.35, 2)] for k, w in enumerate(text.split())]


def _job(tmp_path, bible=False):
    job = tmp_path / "job"; pub = job / "short" / "public"; ep = job / "build" / "public"
    _img(ep / "img" / "spreads.jpg", 1); _img(ep / "img" / "tokens.jpg", 2); _img(ep / "img" / "grid.jpg", 3)
    ex = {"beats": [{"id": "s1", "start": 0, "dur": 12, "bgs": [
        {"type": "image", "src": "img/spreads.jpg", "from": 0}, {"type": "image", "src": "img/tokens.jpg", "from": 4},
        {"type": "video", "src": "vid/podcast.mp4", "from": 8, "tag": "SOURCE · X"}],
        "words": _words("credit spreads widened sharply", 0.5) + _words("token consumption from startups", 4.5) + _words("he said", 8.5)}]}
    ep.mkdir(parents=True, exist_ok=True); (ep / "teaser.json").write_text(json.dumps(ex), encoding="utf-8")
    if bible:
        _img(job / "assets" / "location_grid.jpg", 4)
        (job / "assets" / "bible.json").write_text(json.dumps({"entities": [{"id": "location_grid", "kind": "location", "name": "power grid",
            "words": ["power grid", "grid"], "file": "assets/location_grid.jpg"}]}), encoding="utf-8")
    (pub / "media" / "fb").mkdir(parents=True)
    vo = ("the warning sign is in credit spreads which widened sharply this year while token consumption comes from startups "
          "spending investor money and the power grid cannot keep up with demand at all anymore")
    data = {"beats": [{"id": "b5", "start": 0, "dur": 30.0, "graphics": [], "words": _words(vo, 0.2, 0.8),
                       "bgs": [{"type": "video", "src": "media/fb/talk.mp4", "from": 0, "rate": 1.0, "fit": "frame", "tag": "SOURCE · The Diary"}]}]}
    return job, pub, data


def test_catalog_has_the_variety_rules():
    assert {"source-run", "repeat-move"} <= set(beat_smoke.CATALOG)


def test_a_long_source_shot_gets_cutaways_of_what_is_said(tmp_path):
    job, pub, data = _job(tmp_path, bible=True)
    done = []
    n = short_variety.cutaways(data, pub, job, lambda m: None, done, probe=lambda s: 60.0)
    bgs = data["beats"][0]["bgs"]
    cuts = [bg for bg in bgs if "/xa/" in bg["src"]]
    srcs = [bg for bg in bgs if bg["src"] == "media/fb/talk.mp4"]
    assert n == len(cuts) >= 3 and all((pub / bg["src"]).is_file() for bg in cuts)
    assert not any("podcast" in bg["src"] for bg in bgs)                       # never another source clip as a cutaway
    assert srcs[0]["from"] == 0 and all(s["start"] == s["from"] for s in srcs[1:])   # the source plays on, no jump back
    assert len({bg["src"] for bg in cuts}) == len(cuts)                       # no picture twice while fresh ones remain
    assert any("bible_location_grid" in bg["src"] for bg in cuts)             # the Asset Bible picture where "grid" is said
    first = next(bg for bg in cuts); assert "spreads" in first["src"]          # "credit spreads" -> that picture
    assert [bg["from"] for bg in bgs] == sorted(bg["from"] for bg in bgs) and done[0][1] == "source-run"


def test_short_source_shots_and_explainers_are_left_alone(tmp_path):
    job, pub, data = _job(tmp_path)
    data["beats"][0]["dur"] = 8.0
    assert short_variety.cutaways(data, pub, job, lambda m: None) == 0
    job, pub, data = _job(tmp_path / "x")
    assert short_variety.cutaways(data, job / "build" / "public", job, lambda m: None) == 0


def test_the_guard_runs_it_on_shorts(tmp_path):
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "beat_smoke.py").read_text(encoding="utf-8")
    assert "short_variety.cutaways(data, pub, job, log, done" in src


def test_a_picture_shown_again_gets_a_move_it_has_not_had(tmp_path, monkeypatch):
    pub = tmp_path / "short" / "public"
    _img(pub / "media" / "a.jpg", 1); _img(pub / "media" / "b.jpg", 2)
    data = {"beats": [{"id": "b0", "start": 0, "dur": 9.0, "words": [], "graphics": [], "bgs": [
        {"type": "image", "src": "media/a.jpg", "from": 0, "cam": "push"},
        {"type": "image", "src": "media/b.jpg", "from": 3, "cam": "wide"},
        {"type": "image", "src": "media/a.jpg", "from": 6, "cam": "push"}]}]}
    monkeypatch.setattr(cm, "render_path", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no render in tests")))
    cm.framed_copy(data, pub, {"camera_moves": "framed", "atlas_subshots": False, "reframe": False, "cpu_parallax": True})
    a1, _, a2 = (bg["cam"] for bg in data["beats"][0]["bgs"])
    assert a1 == "push" and a2 != "push" and a2 in cm.REPEAT_MOVES


def test_a_picture_with_a_face_is_never_a_cutaway(tmp_path, monkeypatch):
    """2026-12-06: the first cutaways put the explainer's AI 'J.P. Morgan office' trio beside lines about Cembalest - an AI
    lookalike of a real person (owner 2026-12-04: real people come from the source)."""
    job, pub, data = _job(tmp_path, bible=True)
    monkeypatch.setattr(short_variety, "_has_face", lambda p: "spreads" in str(p))
    short_variety.cutaways(data, pub, job, lambda m: None, [], probe=lambda s: 60.0)
    assert not any("spreads" in bg["src"] for bg in data["beats"][0]["bgs"])
    b = json.loads((job / "assets" / "bible.json").read_text(encoding="utf-8"))
    b["entities"][0]["kind"] = "character"; (job / "assets" / "bible.json").write_text(json.dumps(b), encoding="utf-8")
    assert not any(it["kind"] == "bible" for it in short_variety._pool(job, pub))   # a person's reference picture: never


def test_a_face_cutaway_already_in_a_timeline_is_replaced(tmp_path, monkeypatch):
    job, pub, data = _job(tmp_path, bible=True)
    short_variety.cutaways(data, pub, job, lambda m: None, [], probe=lambda s: 60.0)
    assert any("spreads" in bg["src"] for bg in data["beats"][0]["bgs"])
    monkeypatch.setattr(short_variety, "_has_face", lambda p: "spreads" in str(p))
    done = []
    short_variety.cutaways(data, pub, job, lambda m: None, done, probe=lambda s: 60.0)
    bgs = data["beats"][0]["bgs"]
    assert not any("spreads" in bg["src"] for bg in bgs) and any("/xa/" in bg["src"] for bg in bgs)
    srcs = [bg for bg in bgs if bg["src"] == "media/fb/talk.mp4"]
    assert srcs[0]["from"] == 0 and all(s["start"] == s["from"] for s in srcs[1:])
    assert any("face taken out" in w for _, _, w in done)
