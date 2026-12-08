"""Gemini judge 2026-12-05 (AI reckoning Short, 16 findings): each confirmed finding became a beat_smoke catalog entry with a
guard and a backup (owner: "whenever you find a bug, it becomes a smoke test with a backup"), plus the pipeline fix at its
cause (director card placement, Short source clips as long as their beat)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import beat_smoke, director, gemini_judge, media  # noqa: E402


def _clip(p, secs, size="320x180"):
    p.parent.mkdir(parents=True, exist_ok=True)
    media.ff("-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30", "-t", secs, "-c:v", "libx264", "-pix_fmt", "yuv420p", p)
    return p


def _job(tmp_path):
    job = tmp_path / "job"; pub = job / "short" / "public"; (pub / "media" / "fb").mkdir(parents=True)
    return job, pub


def test_catalog_has_the_gemini_findings():
    for cid in ("held-clip", "recovered-still", "same-pose", "card-repeat", "stat-rounds-away"):
        assert cid in beat_smoke.CATALOG


def test_a_card_repeated_in_the_next_beat_is_dropped_and_a_fraction_reads_as_percent(tmp_path):
    job, pub = _job(tmp_path)
    stat = {"kind": "stat", "value": 0.33, "decimals": 0, "prefix": "~", "suffix": "", "label": "of GDP growth"}
    data = {"beats": [{"id": "b0", "dur": 5, "bgs": [], "graphics": [{"at": 0.3, "g": dict(stat)}]},
                      {"id": "b1", "dur": 5, "bgs": [], "graphics": [{"at": 0.3, "g": dict(stat)}, {"at": 2, "g": {"kind": "quote", "text": "x"}}]}]}
    done = beat_smoke.guard(data, pub, log=lambda m: None)
    g0 = data["beats"][0]["graphics"][0]["g"]
    assert g0["value"] == 33.0 and g0["suffix"] == "%"
    assert [g["g"]["kind"] for g in data["beats"][1]["graphics"]] == ["quote"]
    assert {c for _, c, _ in done} >= {"card-repeat", "stat-rounds-away"}
    g = {"kind": "stat", "value": 2.4, "decimals": 0}; beat_smoke._fix_stat(g); assert g["decimals"] == 1
    g = {"kind": "stat", "value": 40.0, "decimals": 0}; assert beat_smoke._fix_stat(g) is None


def test_slots_of_one_clip_start_at_different_moments(tmp_path):
    job, pub = _job(tmp_path)
    _clip(pub / "media" / "fb" / "d.mp4", 6)
    data = {"beats": [{"id": "b4", "dur": 10.8, "graphics": [], "bgs": [
        {"type": "video", "src": "media/fb/d.mp4", "from": f, "rate": 1.0} for f in (0, 2.7, 5.4, 8.1)]}]}
    beat_smoke.guard(data, pub, log=lambda m: None)
    starts = [bg.get("start", 0) for bg in data["beats"][0]["bgs"]]
    assert len(set(starts)) == 4 and starts[0] == 0


def test_a_short_source_clip_is_recut_as_long_as_its_slot_and_a_recovered_still_goes_back_to_its_clip(tmp_path, monkeypatch):
    from studio import config
    _load = config.load
    monkeypatch.setattr(config, "load", lambda *a, **k: dict(_load(*a, **k), legal_sources=False))   # the legal gate has its own tests
    job, pub = _job(tmp_path)
    (job / "src").mkdir(); _clip(job / "src" / "source_video.mp4", 60)
    ex = job / "short" / "source_excerpts"
    _clip(ex / "aaa.mp4", 6); _clip(ex / "bbb.mp4", 6)
    (ex / "usage.json").write_text(json.dumps({"b1": {"kind": "clip", "start": 5.0, "duration": 6, "asset": "aaa.mp4"},
                                               "b3": {"kind": "clip", "start": 40.0, "duration": 6, "asset": "bbb.mp4"}}), encoding="utf-8")
    for n in ("aaa", "bbb"): (pub / "media" / "fb" / f"{n}.mp4").write_bytes((ex / f"{n}.mp4").read_bytes())
    from PIL import Image
    (pub / "img").mkdir(); Image.new("RGB", (64, 36)).save(pub / "img" / "bbb_still.jpg")
    data = {"beats": [{"id": "b1", "dur": 20, "graphics": [], "bgs": [
                {"type": "video", "src": "media/fb/aaa.mp4", "from": 0, "rate": 1.0, "freezeAt": 5.87, "tag": "SOURCE · X", "fit": "frame"}]},
                      {"id": "b3", "dur": 12, "graphics": [], "bgs": [{"type": "image", "src": "img/bbb_still.jpg", "from": 0, "tag": "SOURCE · X"}]}]}
    done = beat_smoke.guard(data, pub, log=lambda m: None)
    b1 = data["beats"][0]["bgs"][0]; b3 = data["beats"][1]["bgs"][0]
    assert b1["src"] != "media/fb/aaa.mp4" and (pub / b1["src"]).is_file()
    assert beat_smoke._probe(pub / b1["src"])[2] >= 20      # plays for the whole beat
    assert b3["type"] == "video" and "bbb" in b3["src"] and beat_smoke._probe(pub / b3["src"])[2] >= 12
    assert {c for _, c, _ in done} >= {"held-clip", "recovered-still"}
    # never into another beat's moment: b1's clip (5 s) stops before b3's (40 s)
    assert beat_smoke._probe(pub / b1["src"])[2] < 35.1


def test_split_beat_cards_go_to_one_piece_each():
    pieces = [{"vo": "Our take: when the richest companies start borrowing, the bill lands somewhere."},
              {"vo": "Big Tech stopped paying with its own cash and started borrowing. Spreads hit 40 percent."}]
    vis = [{"chart": {"kind": "hook", "lines": ["BIG TECH", "IS NOW", "BORROWING"]}, "at": None},
           {"chart": {"kind": "stat", "value": 40, "label": "credit spreads"}, "at": "Spreads"}]
    director._home_cards(vis, pieces)
    assert [v["chart"]["kind"] for v in pieces[0]["visuals"]] == ["hook"]
    assert [v["chart"]["kind"] for v in pieces[1]["visuals"]] == ["stat"]


def test_the_short_lengthens_source_clips_to_the_beat():
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "short.py").read_text(encoding="utf-8")
    assert "fb = _lengthen_source(job, sd, fb, d - cap(clips), log)" in src and "source_visuals.extend_excerpt(" in src


def test_judge_answer_maps_to_beats():
    ans = 'Sure. {"issues": [{"start": "0:14", "end": "0:34", "kind": "freeze", "detail": "frozen"},' \
          ' {"start": "2:40", "end": "2:47", "kind": "Jump Cut", "detail": "same pose"}]}'
    got = gemini_judge.to_beats(gemini_judge.parse(ans), [("b0", 0, 267), ("b1", 267, 1038), ("b8", 4710, 5034)])
    assert got[0]["beats"] == ["b1"] and got[0]["kind"] == "freeze"
    assert got[1]["kind"] == "other" and got[1]["beats"] == ["b8"]


def test_the_pipeline_runs_the_judge_after_the_smoke_test():
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "pipeline.py").read_text(encoding="utf-8")
    i = src.index("j.save(smoke_open=smoke)")
    assert src.index("gemini_judge.judge(cfg, j.dir, k, mp4, tz, units, log)") > i and "j.save(judge_open=judged)" in src


def test_a_clip_blocked_by_the_next_beats_moment_grows_backward(tmp_path):
    from studio import source_visuals
    job = tmp_path / "job"; (job / "src").mkdir(parents=True); _clip(job / "src" / "source_video.mp4", 80)
    ex = job / "short" / "source_excerpts"; _clip(ex / "b5.mp4", 6); _clip(ex / "b6.mp4", 6)
    (ex / "usage.json").write_text(json.dumps({"b2": {"kind": "clip", "start": 10.0, "duration": 6, "asset": "b2.mp4"},
                                               "b5": {"kind": "clip", "start": 50.0, "duration": 6, "asset": "b5.mp4"},
                                               "b6": {"kind": "clip", "start": 56.0, "duration": 6, "asset": "b6.mp4"}}), encoding="utf-8")
    got = source_visuals.extend_excerpt(job, ex / "b5.mp4", 25, log=lambda m: None)
    assert got and 24 <= beat_smoke._probe(got)[2] <= 26.5      # 50 - ~19 s .. 56: the lead-up, not b6's moment
    assert beat_smoke._excerpt_of(job, "media/fb/" + got.name) == ex / "b5.mp4"


def test_a_card_shown_a_beat_early_moves_to_where_its_words_are_spoken(tmp_path):
    job, pub = _job(tmp_path)
    q = {"kind": "quote", "text": "Getting them to adopt AI is like turning the Titanic with a paddle.", "who": "a CTO"}
    data = {"beats": [{"id": "b6", "dur": 9, "bgs": [], "words": [["a", 0, 1], ["rented", 1, 2], ["audience", 2, 3]],
                       "graphics": [{"at": 0.3, "g": q}]},
                      {"id": "b7", "dur": 30, "bgs": [], "graphics": [],
                       "words": [["Turning", 12, 12.4], ["the", 12.4, 12.5], ["Titanic", 12.5, 13], ["with", 13, 13.2], ["a", 13.2, 13.3], ["paddle", 13.3, 14]]}]}
    done = beat_smoke.guard(data, pub, log=lambda m: None)
    assert data["beats"][0]["graphics"] == [] and data["beats"][1]["graphics"][0]["g"] == q
    assert 11 < data["beats"][1]["graphics"][0]["at"] < 12.5 and any(c == "card-early" for _, c, _ in done)
