"""physics_react rung (owner 2026-12-04): real Rapier physics as its own clip, just below STAGE, only for literal physics."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from studio import physics_react, rung_walk, rungs, qc_repair, config  # noqa: E402


class FakeLLM:
    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def trace(self, _k):
        return self

    def chat_json(self, system, user, max_tokens=0, check=None, web=False):
        self.calls += 1
        if check: check(self.answer)
        return self.answer


def test_sits_just_below_stage_everywhere():
    names = list(rungs.SHARED_RUNG_NAMES)
    assert names.index("physics_react") == names.index("blender") + 1
    # owner 2026-12-04 eve: Rapier and .js FIRST for a beat that calls for movement; Blender/atlas never a fall-through
    for line in ("The tower collapsed onto the street.", "Birds fly south in winter."):
        w = rung_walk.walk_names(line)
        assert w.index("physics_react") < w.index("blender"), line
    assert "blender" not in rung_walk.walk_names("The committee met on Tuesday.")
    # above every flat fallback and the drawn floor
    w = rung_walk.walk_names("The wall shattered.")
    for floor in ("studio3d", "physics", "motion", "hyperframes", "threejs", "illustration", "card"):
        assert w.index("physics_react") < w.index(floor)
    assert rungs.physics_after_stage(["source", "blender", "x", "physics_react", "card"]) == ["source", "physics_react", "blender", "x", "card"]
    assert [n for n, _ in qc_repair.RUNGS].index("physics_react") == [n for n, _ in qc_repair.RUNGS].index("blender") + 1


def test_word_gate():
    for yes in ("The wall shattered as the truck smashed into it.", "Rubble and debris rained down.", "The bridge collapsed.",
                "The first domino toppled the next.", "The ball bounced off the floor."):
        assert physics_react.triggered(yes), yes
    for no in ("Birds fly south.", "The committee voted.", "Revenue grew 12 percent."):
        assert not physics_react.triggered(no), no


def test_no_word_means_no_model_call():
    llm = FakeLLM({"physical": True, "scene": "shatter", "look": "glass"})
    spec, why = physics_react.plan({}, "The committee voted on Tuesday.", llm=llm)
    assert spec is None and rungs.not_here(why) and llm.calls == 0


def test_figurative_line_is_skipped_not_failed():
    llm = FakeLLM({"physical": False, "why": "a market crash is figurative"})
    spec, why = physics_react.plan({}, "The market crashed in 2008.", llm=llm)
    assert spec is None and rungs.not_here(why) and llm.calls == 1


def test_literal_line_gets_scene_look_and_stable_seed():
    llm = FakeLLM({"physical": True, "scene": "collapse", "look": "blueprint", "why": "a building comes down"})
    a, _ = physics_react.plan({}, "The old tower collapsed in seconds.", llm=llm)
    b, _ = physics_react.plan({}, "The old tower collapsed in seconds.", llm=llm)
    assert a == b and a["scene"] == "collapse" and a["look"] == "blueprint" and 1 <= a["seed"] <= 997


def test_bad_scene_is_rejected_by_check():
    import pytest
    with pytest.raises(ValueError):
        physics_react._check({"physical": True, "scene": "explosion", "look": "glass"})
    with pytest.raises(ValueError):
        physics_react._check({"physical": True, "scene": "shatter", "look": "sepia"})


def test_switch_and_default():
    assert config.DEFAULTS["physics_react_on"] is True
    clip, why = physics_react.make({"physics_react_on": False}, "The wall shattered.", 6, 1920, 1080, ".")
    assert clip is None and rung_walk.OFF_REASON.search(why)


def test_render_is_its_own_clip(tmp_path, monkeypatch):
    from studio import short
    seen = {}

    class P:
        returncode, stdout, stderr = 0, "", ""

    def fake_run(cmd, cwd=None, **kw):
        seen["cmd"] = cmd
        Path(cmd[5]).write_bytes(b"x" * 20000)
        return P()
    monkeypatch.setattr(physics_react.subprocess, "run", fake_run)
    from studio import review
    from PIL import Image
    monkeypatch.setattr(review, "_bundle", lambda log: (tmp_path, tmp_path / "_preview_bundle"))
    monkeypatch.setattr(short, "_npx", lambda: "npx")
    pic = tmp_path / "place.png"; Image.new("RGB", (2000, 1000), (40, 90, 160)).save(pic)
    clip, why = physics_react.render({"scene": "shatter", "look": "neon", "seed": 5}, 5.0, 1920, 1080, tmp_path / "out" / "p.mp4", picture=pic)
    # rendered from the shared pre-built bundle (every second counts), never re-bundling src/Root.tsx per clip
    assert clip and clip.name == "p.mp4" and "PhysicsReact" in seen["cmd"] and str(tmp_path / "_preview_bundle") in seen["cmd"]
    assert "src/Root.tsx" not in seen["cmd"] and not any(a.startswith("--public-dir=") for a in seen["cmd"])
    props = json.loads((tmp_path / "out" / "p.props.json").read_text())
    pic_url = props.pop("picture")
    assert props == {"scene": "shatter", "look": "neon", "seed": 5, "secs": 5.0, "w": 1920, "h": 1080}
    assert pic_url.startswith("data:image/jpeg;base64,") and len(pic_url) < 400_000 and "the beat picture" in why


def test_attempt_skips_a_non_physics_line(tmp_path, monkeypatch):
    monkeypatch.setattr(rung_walk, "_apply_motion", lambda *a: (_ for _ in ()).throw(AssertionError("must not apply")))
    st, why, payload = rung_walk.production_attempt("physics_react", {"cfg": {}, "prompt": "The committee voted.", "work": tmp_path})
    assert st == "skipped" and payload is None


def test_attempt_fires_and_tags_generated(tmp_path, monkeypatch):
    clip = tmp_path / "c.mp4"; clip.write_bytes(b"x")
    monkeypatch.setattr(physics_react, "make", lambda *a, **k: (clip, "physics shatter (glass look), rendered in 50 s"))
    tags = []
    monkeypatch.setattr(rung_walk, "_apply_motion", lambda ctx, c, tag: tags.append(tag))
    st, why, payload = rung_walk.production_attempt("physics_react", {"cfg": {}, "prompt": "The wall shattered.", "work": tmp_path})
    assert st == "fired" and payload["clip"] == str(clip) and tags == ["GENERATED · PHYSICS"]


def test_picture_is_an_object_or_place_never_a_face(tmp_path):
    face, place, thing = (tmp_path / n for n in ("face.jpg", "place.jpg", "thing.jpg"))
    for f in (face, place, thing): f.write_bytes(b"j")
    assert rung_walk.physics_picture({"seed": str(face), "seed_kind": "character", "backdrop": str(place)}) == str(place)
    assert rung_walk.physics_picture({"seed": str(face), "seed_kind": "character"}) is None
    assert rung_walk.physics_picture({"seed": str(thing), "seed_kind": "object", "backdrop": str(place)}) == str(thing)


def test_shared_walk_counts_a_non_physics_line_as_skipped(monkeypatch):
    monkeypatch.setattr(qc_repair, "_rung_physics_react", lambda ctx: (None, None, f"{physics_react.NOT_HERE} (no physical event named)"))
    st, why, _ = rung_walk._fire_picture({"prompt": "x"}, "physics_react", None, None, f"{physics_react.NOT_HERE} (x)")
    assert st == "skipped"
