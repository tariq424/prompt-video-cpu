"""Source quotes in a portal, people as real clips not cut-outs, review labels by section id (owner 2026-12-04)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from studio import quotes, source_visuals, cutting, edit, explainer  # noqa: E402


def _job(tmp, cues):
    (tmp / "src").mkdir(parents=True)
    (tmp / "src" / "source_cues.json").write_text(json.dumps(cues), encoding="utf-8")
    (tmp / "src" / "meta.json").write_text(json.dumps({"channel": "Some Show", "webpage_url": "https://youtube.com/watch?v=x"}), encoding="utf-8")
    return tmp


CUES = [{"start": 5.0, "text": "Welcome back to the show."},
        {"start": 20.0, "text": "My father left when I was"}, {"start": 22.0, "text": ""},
        {"start": 22.1, "text": "thirteen. I had nowhere to sleep,"}, {"start": 25.0, "text": "so I slept in the park"},
        {"start": 28.0, "text": "every single night that winter."}, {"start": 31.0, "text": "And comedy saved me."},
        {"start": 60.0, "text": "Forgiveness is for me, not for them."}, {"start": 63.0, "text": "I put the anger down."},
        {"start": 66.0, "text": "It was too heavy to carry."}]


def _cl(): return [(c["start"], c["text"]) for c in CUES if c["text"]]


def test_windows_are_whole_sentences_within_limits_and_skip_intro():
    ws = quotes.windows(_cl())
    assert ws and all(quotes.MIN_S <= e - a <= quotes.MAX_S for a, e, _, _ in ws)
    assert all(a >= 15 for a, *_ in ws)
    assert all(t[:1].isupper() and t.rstrip()[-1] in ".?!" for _, _, t, _ in ws)
    assert not quotes.windows([(20.0, "no punctuation here at all"), (23.0, "so no whole sentence either")])


def test_candidates_match_the_boundary(tmp_path):
    job = _job(tmp_path, CUES)
    plan = {"sections": [{"id": "s0", "vo": "He grew up fast. His father left him at thirteen."},
                         {"id": "s1", "vo": "He slept in a park every night. Our take: that winter built the comic."},
                         {"id": "s2", "vo": "He forgives them anyway. The anger was too heavy."}]}
    c = quotes.candidates(job, plan)
    assert "s1" in c and "s2" in c
    assert any("park" in w[2] for w in c["s1"])
    assert any("anger" in w[2] or "heavy" in w[2] for w in c["s2"])
    starts = [w[0] for ws in c.values() for w in ws]
    assert len(starts) == len(set(starts))   # an excerpt is offered once


def test_beat_words_follow_their_times():
    ws = quotes.windows(_cl())
    a, e, text, words = next(w for w in ws if w[2].startswith("Forgiveness"))   # 2026-12-06: quotes are 8 s or more
    q = {"before": "s2", "start": a, "end": e, "words": words}
    bw = quotes.beat_words(q, e - a + 0.4)
    assert [x[0] for x in bw][:3] == ["Forgiveness", "is", "for"]
    assert abs(bw[0][1] - quotes.PAD_IN) < 0.01 and all(x[1] < x[2] for x in bw)


def test_quotes_off_or_no_source_mean_none(tmp_path):
    job = _job(tmp_path, CUES)
    plan = {"sections": [{"id": "s0", "vo": "a"}, {"id": "s1", "vo": "b"}]}
    assert quotes.plan_quotes({"source_quotes": False}, job, plan, print) == []
    assert quotes.plan_quotes({"source_quotes": True}, job, plan, print) == []   # no source video in src/


def test_person_request_falls_back_to_the_beats_place_and_avoids_taken(tmp_path):
    job = _job(tmp_path, CUES)
    r = source_visuals.person_request(job, "zzz qqq", frac=0.9)
    assert r and r["start"] >= 60 and len(r["purpose"].split()) >= 4
    r2 = source_visuals.person_request(job, "zzz qqq", frac=0.9, taken=(r["start"],))
    assert r2 and abs(r2["start"] - r["start"]) >= 6
    r3 = source_visuals.person_request(job, "the park every single night", frac=0.1)
    assert r3 and 22 <= r3["start"] <= 28   # word match first


def test_quote_and_portal_clips_are_never_cut_or_punched():
    data = {"beats": [{"id": "quote_s1", "dur": 8.0, "bgs": [{"type": "video", "src": "vid/q.mp4", "from": 0, "fit": "portal", "quote": True,
                                                              "tag": "SOURCE · QUOTE"}]},
                      {"id": "s1", "dur": 12.0, "bgs": [{"type": "video", "src": "vid/p.mp4", "from": 0, "fit": "portal", "tag": "SOURCE · X"}]}]}
    cutting.split(data, 4.0, lambda s: 6.0, print)
    q = data["beats"][0]["bgs"]
    assert len(q) == 1 and "punch" not in q[0] and q[0].get("rate", 1.0) == 1.0
    assert all("punch" not in b for b in data["beats"][1]["bgs"])
    assert not cutting.still_ok({"type": "image", "src": "x.jpg", "fit": "portal"})


def test_review_labels_match_sections_by_id(tmp_path, monkeypatch):
    tz = {"beats": [{"id": "cold_open", "start": 0, "dur": 16, "words": [], "bgs": [{"type": "video", "src": "a", "from": 0}]},
                    {"id": "s0", "start": 16, "dur": 10, "words": [], "bgs": [{"type": "image", "src": "t", "from": 0}, {"type": "image", "src": "b", "from": 3}]},
                    {"id": "quote_s1", "quote": True, "start": 26, "dur": 6, "words": [], "bgs": [{"type": "video", "src": "q", "from": 0}]},
                    {"id": "s1", "start": 32, "dur": 10, "words": [], "bgs": [{"type": "image", "src": "c", "from": 0}]},
                    {"id": "end", "start": 42, "dur": 5, "words": [], "bgs": []}]}
    plan = {"sections": [{"id": "s0", "title": "A", "vo": "a", "visuals": [{"id": "s0_0"}]},
                         {"id": "s1", "title": "B", "vo": "b", "visuals": [{"id": "s1_0"}]}]}
    monkeypatch.setattr(edit, "_tl_json", lambda job, k: tz)
    import studio.pipeline as P
    monkeypatch.setattr(P, "Job", lambda job: type("J", (), {"plan": lambda self: plan})())
    lay = edit.explainer_layout(tmp_path)
    by = {x["id"]: x for x in lay}
    assert by["s1_0"]["start"] == 32 and by["s1_0"]["visual"]["id"] == "s1_0" and by["s1_0"]["si"] == 1
    assert by["s0_1"]["visual"]["id"] == "s0_0" and by["s0_1"]["start"] == 19


def test_aspect_of_a_picture(tmp_path):
    from PIL import Image
    Image.new("RGB", (1080, 1920)).save(tmp_path / "p.jpg")
    assert abs(explainer.aspect_of(tmp_path / "p.jpg") - 0.5625) < 1e-3
    assert explainer.aspect_of(tmp_path / "missing.mp4") == 0.0


def test_editing_a_slot_with_sub_shots_replaces_that_slot(tmp_path, monkeypatch):
    """since shot cuts a slot can hold several sub-shots; the edit must replace exactly that slot's frames"""
    tz = {"total": 30.0, "audio": "voice.wav", "beats": [
        {"id": "s0", "start": 0, "dur": 30, "words": [], "bgs": [
            {"type": "image", "src": "t", "from": 0}, {"type": "image", "src": "a", "from": 4}, {"type": "image", "src": "a", "from": 8, "cut": True},
            {"type": "image", "src": "b", "from": 12}, {"type": "image", "src": "b", "from": 16, "cut": True}, {"type": "image", "src": "c", "from": 20}]}]}
    plan = {"sections": [{"id": "s0", "title": "A", "vo": "a", "visuals": [{"id": "v1"}, {"id": "v2"}, {"id": "v3"}]}]}
    monkeypatch.setattr(edit, "_tl_json", lambda job, k: json.loads(json.dumps(tz)))
    import studio.pipeline as P
    monkeypatch.setattr(P, "Job", lambda job: type("J", (), {"plan": lambda self: plan})())
    b = json.loads(json.dumps(tz["beats"][0]))
    for sl, ix in edit._slots(b):
        for i in ix: b["bgs"][i].setdefault("slot", sl)
    assert [g["slot"] for g in b["bgs"]] == [0, 1, 1, 2, 2, 3]
    assert [x for x in edit._frames_of(tz)[0] if x[0] == "s0_2"][0][1:] == (edit._fr(12), edit._fr(20))
