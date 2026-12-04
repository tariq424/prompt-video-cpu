"""Owner review of the Katt explainer, 2026-12-04: a cut-off director answer, comments that cut away from the source moment, AI
drawings of the source's people, 2.4x pushes with a depth-warped face, one clip stretched over 57 s, and a text card where a
clip could not be read."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import director, explainer, render_media  # noqa: E402


def _src(tmp_path, own=False):
    src = tmp_path / "src"; src.mkdir()
    (src / "meta.json").write_text(json.dumps({"own_footage": own}))
    (src / "source_cues.json").write_text(json.dumps([{"start": 30 + 3 * i, "end": 33 + 3 * i, "text": f"cue number {i}"} for i in range(60)]))


class _Fake:
    """An LLM that answers at most `cap` rows per call and drops beat ids in `skip` the first time it sees them."""
    calls = []
    def __init__(self, *a): pass
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def chat_json(self, system, user, max_tokens=0):
        beats = json.loads(user)["beats"]; _Fake.calls.append([b["id"] for b in beats])
        rows = []
        for b in beats[:_Fake.cap]:
            if b["id"] in _Fake.skip: _Fake.skip.discard(b["id"]); continue
            rows.append({"id": b["id"], "role": "context", "reason": "ok"})
        return {"beats": rows}


def test_director_asks_in_batches_and_asks_again_for_missing_beats(tmp_path, monkeypatch):
    _src(tmp_path, own=True)
    _Fake.calls, _Fake.cap, _Fake.skip = [], 1000, {"b7", "b130"}
    monkeypatch.setattr(director, "LLM", _Fake)
    plan = {"sections": [{"id": f"b{i}", "vo": f"Line number {i} of the story."} for i in range(198)]}
    director.route_plan(tmp_path, plan, {}, lambda m: None)
    assert max(len(c) for c in _Fake.calls) <= 40
    assert all(s["director"]["reason"] == "ok" for s in plan["sections"])   # nobody fell to the silent fallback
    assert ["b7", "b130"] == sorted(_Fake.calls[-1], key=lambda x: int(x[1:]))


def test_a_cached_fallback_is_asked_again(tmp_path, monkeypatch):
    _src(tmp_path, own=True)
    _Fake.calls, _Fake.cap, _Fake.skip = [], 1000, {"b1"}
    monkeypatch.setattr(director, "LLM", _Fake)
    plan = {"sections": [{"id": "b0", "vo": "One line."}, {"id": "b1", "vo": "Another line."}]}
    class Dead(_Fake):
        def chat_json(self, *a, **k): return {"beats": [{"id": "b0", "role": "context", "reason": "ok"}]}
    monkeypatch.setattr(director, "LLM", Dead)
    director.route_plan(tmp_path, plan, {}, lambda m: None)
    assert plan["sections"][1]["director"]["reason"] == director_no_answer()
    monkeypatch.setattr(director, "LLM", _Fake); _Fake.skip = set()
    director.route_plan(tmp_path, plan, {}, lambda m: None)
    assert plan["sections"][1]["director"]["reason"] == "ok"


def director_no_answer():
    return "no verified evidence decision; full ladder"


def test_a_comment_after_a_source_moment_keeps_showing_it(tmp_path, monkeypatch):
    _src(tmp_path, own=False)
    class M(_Fake):
        def chat_json(self, *a, **k):
            return {"beats": [{"id": "b0", "role": "evidence", "cue_index": 10, "reason": "shown"},
                              {"id": "b1", "role": "joke", "reason": "a joke"}, {"id": "b2", "role": "context", "reason": "x"}]}
    monkeypatch.setattr(director, "LLM", M)
    plan = {"sections": [{"id": "b0", "vo": "He quit car theft."}, {"id": "b1", "vo": "LinkedIn will love that."},
                         {"id": "b2", "vo": "Later he moved to Miami."}]}
    director.route_plan(tmp_path, plan, {}, lambda m: None)
    a, b, c = plan["sections"]
    assert a["source_visual"]["start"] == 60 and b["director"]["source_allowed"]
    assert b["source_visual"]["start"] == 66                 # the next seconds of the same moment
    assert not c["director"]["source_allowed"]               # only the beat right after; no chains of follow-ons


def test_cast_names_are_real_people_of_the_source(tmp_path):
    (tmp_path / "story_facts.json").write_text(json.dumps({"cast": [{"role": "Katt Williams"}, {"role": "Steven Bartlett"}, {"role": "his parents"}]}))
    bible = {"entities": [{"kind": "character", "name": "Prince Rogers Nelson", "file": "p.jpg"},
                          {"kind": "character", "name": "Katt Williams", "file": "k.jpg"}]}
    names = director._cast_names(tmp_path, bible, in_source=lambda e: e["name"] == "Katt Williams")
    assert "Katt Williams" in names and "Bartlett" in names and "Williams" in names
    assert not any("Prince" in n or "Nelson" in n or "parents" in n for n in names)


def test_time_is_shared_so_no_clip_holds_for_long():
    lens, short = explainer.fill_slots(129, [None, 6.7, 6.7, 6.7, None, 6.7, 6.7, 10])
    assert short == 0 and abs(sum(lens) - 129) < 1e-6
    assert lens[7] == 10 and lens[1] == 6.7 and abs(lens[0] - lens[4]) < 1e-6
    lens, short = explainer.fill_slots(60, [10, 10, 10])        # nothing can fill it: even, proportional holds
    assert short == 30 and lens == [20, 20, 20]


def test_an_unreadable_clip_becomes_a_still_of_itself_not_a_card(tmp_path):
    pub = tmp_path / "public"; (pub / "vid").mkdir(parents=True)
    clip = pub / "vid" / "s1_7.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=24:duration=2", "-pix_fmt", "yuv420p", str(clip)], check=True)
    tl = pub / "teaser_render.json"
    tl.write_text(json.dumps({"beats": [{"id": "s1", "words": [["Research", 0, 1]], "bgs": [
        {"type": "video", "src": "vid/s1_7.mp4", "from": 71.5, "tag": "GENERATED", "decoder": "browser"}]}]}))
    assert render_media.fallback_failed_video(tl, pub, "Could not extract frame from /public/vid/s1_7.mp4", lambda m: None)
    bg = json.loads(tl.read_text())["beats"][0]["bgs"][0]
    assert bg["type"] == "image" and bg["src"].startswith("img/") and bg["from"] == 71.5 and (pub / bg["src"]).is_file()


def test_flow_reuses_a_picture_only_for_the_same_prompt_and_never_sends_twice(tmp_path, monkeypatch):
    from studio import flow_batch
    monkeypatch.setattr(flow_batch, "enabled", lambda cfg: (True, ""))
    wd = tmp_path / "build" / "flow_batch"; wd.mkdir(parents=True)
    (wd / "batch.json").write_text(json.dumps({"beats": [{"id": "s2_9", "prompt": "Katt Williams in a podcast studio"},
                                                        {"id": "s3_1", "prompt": "A parked sedan at night"}]}))
    (wd / "result.json").write_text("{}")
    for n in ("s2_9", "s3_1"): (wd / f"{n}.jpg").write_bytes(b"x" * 10)
    def boom(*a, **k): raise AssertionError("a second Flow batch was sent")
    monkeypatch.setattr(flow_batch.subprocess, "Popen", boom)
    got = flow_batch.run({}, tmp_path, [{"id": "s2_9", "prompt": "A dark street. No recognisable people."},
                                        {"id": "s3_1", "prompt": "A parked sedan at night"},
                                        {"id": "s4_0", "prompt": "A comedy club stage"}], lambda m: None)
    assert list(got) == ["s3_1"]
