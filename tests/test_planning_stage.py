"""Planning stage (owner 2026-12-08): beats made side by side under per-engine limits, every last-second render made before the
timeline walk, and the walk at assembly reports anything it had to make."""
import json
import threading
import time

import pytest

from studio import director, premake, gpu_lock, pipeline


def test_each_engine_runs_at_most_its_own_number_at_once():
    limited = director.engine_limits({})
    live, peak, lock = {}, {}, threading.Lock()
    def attempt(name):
        eng = director.ENGINE.get(name, name)
        with lock:
            live[eng] = live.get(eng, 0) + 1; peak[eng] = max(peak.get(eng, 0), live[eng])
        time.sleep(0.05)
        with lock: live[eng] -= 1
        return "fired", name, None
    run = limited(attempt)
    names = ["unreal"] * 4 + ["blender"] * 6 + ["grok"] * 3
    ts = [threading.Thread(target=run, args=(n,)) for n in names]
    for t in ts: t.start()
    for t in ts: t.join()
    assert peak["unreal"] == 1 and peak["grok"] == 1 and peak["atlas"] == 2


def test_a_wrapped_attempt_inside_a_wrapped_attempt_does_not_wait_on_itself():
    limited = director.engine_limits({})
    inner = limited(lambda name: ("fired", "inner", None))
    outer = limited(lambda name: inner(name))   # pass 2's second() calls pass 1's attempt() for the same rung
    done = []
    t = threading.Thread(target=lambda: done.append(outer("stock"))); t.start(); t.join(2)
    assert done and done[0][0] == "fired"


def test_beats_run_side_by_side_and_the_first_stop_is_raised():
    seen, lock = [], threading.Lock()
    def fn(sec, v):
        with lock: seen.append(v)
        time.sleep(0.05)
    t0 = time.time()
    director._run_beats({"beat_parallel": 3}, lambda *_: None, [(None, i) for i in range(6)], fn, [])
    assert sorted(seen) == list(range(6)) and time.time() - t0 < 0.25
    def bad(sec, v):
        if v == 1: raise RuntimeError("cancelled")
        time.sleep(0.02)
    with pytest.raises(RuntimeError, match="cancelled"):
        director._run_beats({"beat_parallel": 2}, lambda *_: None, [(None, i) for i in range(8)], bad, [])


def test_gpu_hold_is_lent_down_the_chain():
    """the walk holds the GPU; a beat worker borrows it, and a rung worker inside the beat borrows from the beat worker"""
    main = threading.get_ident(); res = {}
    def rung_worker(beat_tid):
        gpu_lock.lend_to_me(beat_tid); res["rung"] = gpu_lock._lent.get(threading.get_ident()); gpu_lock.unlend()
    def beat_worker():
        gpu_lock.lend_to_me(main)
        t = threading.Thread(target=rung_worker, args=(threading.get_ident(),)); t.start(); t.join()
        gpu_lock.unlend()
    t = threading.Thread(target=beat_worker); t.start(); t.join()
    assert res["rung"] == main


def test_premake_comes_before_assembly_in_both_videos():
    long_, short_ = pipeline.stages_for("long"), pipeline.stages_for("short")
    assert long_.index("stills") < long_.index("premake") < long_.index("assemble")
    assert short_.index("short_review") < short_.index("short_premake") < short_.index("short_render")


def test_the_walk_at_assembly_names_anything_it_had_to_make(tmp_path):
    job = tmp_path / "job"; pub = job / "build" / "public" / "media"; pub.mkdir(parents=True)
    (pub / "a.jpg").write_bytes(b"x"); logs = []
    before = premake.files(job)
    assert premake.check(job, before, logs.append) == [] and "nothing made at assembly" in logs[-1]
    (pub / "late.mp4").write_bytes(b"x"); (job / "build" / "_chunks").mkdir(); (job / "build" / "_chunks" / "p0.mp4").write_bytes(b"x")
    assert premake.check(job, before, logs.append) == ["build/public/media/late.mp4"] and "not planned" in logs[-1]


def test_the_manifest_lists_missing_timeline_files(tmp_path):
    job = tmp_path / "job"; root = job / "build"; (root / "public" / "img").mkdir(parents=True)
    (root / "public" / "img" / "a.jpg").write_bytes(b"x")
    tl = {"beats": [{"bgs": [{"src": "img/a.jpg"}, {"src": "img/b.jpg?v=3"}, {"src": "http://x/y.jpg"}]}]}
    man = premake._write(job, root, {"sections": []}, tl, set(), 1.0, "short")
    assert man["timeline_media"] == ["img/a.jpg", "img/b.jpg"] and man["missing"] == ["img/b.jpg"]
    assert json.loads((root / "plan_assets.json").read_text(encoding="utf-8"))["missing"] == ["img/b.jpg"]


def test_short_cards_are_drawn_over_the_nearest_picture(tmp_path):
    from PIL import Image
    from studio import cards
    pub = tmp_path / "pub"; (pub / "img").mkdir(parents=True)
    Image.new("RGB", (400, 700), (30, 90, 160)).save(pub / "img" / "a.jpg")
    data = {"w": 1080, "h": 1920, "beats": [
        {"id": "b0", "bgs": [{"type": "image", "src": "img/a.jpg", "from": 0}]},
        {"id": "b1", "bgs": [{"type": "graphic", "from": 0, "g": {"kind": "headline", "text": "The door faces north"}}]},
        {"id": "end", "bgs": [{"type": "graphic", "g": {"kind": "headline", "text": "Subscribe"}}]}]}
    assert cards.cards_over_pictures(data, pub, print, size=(1080, 1920)) == 1
    bg = data["beats"][1]["bgs"][0]
    assert bg["type"] == "image" and bg["tag"] == "CARD" and Image.open(pub / bg["src"]).size == (1080, 1920)
    assert data["beats"][2]["bgs"][0]["type"] == "graphic"   # the end card is not touched


def test_cc_by_media_is_credited_as_modified_and_public_domain_is_not():
    from studio import open_sources, open_fill
    assert open_sources.modified("by") == " · modified" and open_sources.modified("by-sa") == " · modified"
    assert open_sources.modified("pd") == "" and open_sources.modified("cc0") == ""
    x = {"title": "Pad", "author": "Someone", "license": "by", "license_name": "CC BY 4.0", "src": "Wikimedia Commons", "page": "p"}
    assert "(modified: cropped, reframed)" in open_fill._credit(x)
    assert "modified" not in open_fill._credit(dict(x, license="pd", license_name="Public domain"))


def test_round_two_is_matched_by_slot_and_each_file_is_spliced_once(tmp_path):
    from studio import open_fill
    pub = tmp_path / "build" / "public"; (pub / "media" / "of").mkdir(parents=True)
    (pub / "media" / "of" / "of_a.jpg").write_bytes(b"x"); (pub / "media" / "of" / "of_b.jpg").write_bytes(b"x")
    moved = r"F:\elsewhere\job\build\public\media\of"   # the job folder moved since the plan: found under this job anyway
    rows = [{"id": "s1_2", "text": "nothing in common here at all", "item": {"local": moved + r"\of_a.jpg"}},
            {"id": "s2_0", "text": "the same picture again for another line", "item": {"local": moved + r"\of_a.jpg"}},
            {"id": "s3_1", "text": "words that match the temple door story", "item": {"local": moved + r"\of_b.jpg"}}]
    sc = [{"beat": "s1", "i": 0, "a": 0.0, "e": 9.0, "text": "a line about the island and its owner", "slot": "s1_2"},
          {"beat": "s2", "i": 0, "a": 0.0, "e": 8.0, "text": "the same picture again for another line", "slot": "s2_0"},
          {"beat": "s9", "i": 1, "a": 3.0, "e": 9.0, "text": "the temple door story words that match", "slot": None}]
    m = open_fill._match_plan(sc, rows, pub=pub)
    assert m["s1@0.00"]["item"]["local"].endswith("of_a.jpg")          # its own slot, though no word is shared
    assert "s2@0.00" not in m                                            # of_a.jpg already used: never twice
    assert m["s9@3.00"]["item"]["local"].endswith("of_b.jpg")           # no slot: shared words
    assert open_fill._SLOT.search("framed_s5_1_pic_24f8f4ee63.mp4").group(1) == "s5_1"


def test_a_source_clip_gets_the_same_panel_verdict_in_every_pass(tmp_path, monkeypatch):
    """the read cap counts only new reads: a second pass (the walk at assembly) used to read further and re-cut the clip"""
    from studio import source_panels as sp
    calls = []
    def plan_(reader, *a):
        calls.append(1)
        if len(calls) == 1: raise TimeoutError("14 reads")
        return [(0.0, 2.0), (5.0, 9.0)], [(2.0, 5.0, "A fact box")]
    monkeypatch.setattr(sp, "best_plan", plan_)
    monkeypatch.setattr(sp, "clip_origin", lambda job, src: (tmp_path / "src.mp4", 100.0, []))
    import studio.source_visuals as sv
    monkeypatch.setattr(sv, "_quick_dur", lambda p: 900)
    b, cfg = {"id": "s3", "words": []}, {}
    for _ in range(2):
        assert sp.check(b, {"src": "vid/0123456789abcdef.mp4", "from": 0}, 6.0, tmp_path, tmp_path, cfg, lambda *_: None, []) is False
    assert len(calls) == 1
