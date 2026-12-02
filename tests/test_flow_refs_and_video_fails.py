"""2026-12-02 test 4: Flow's Eisman was a different man from the Asset Bible's, and Meta timed out on all 7 beats."""
import json
from pathlib import Path

from studio import asset_bible, flow_batch, mediaroutes

BIBLE = {"done": True, "entities": [
    {"id": "character_steve_eisman", "kind": "character", "name": "Steve Eisman", "words": ["eisman"],
     "look": "a white man in his 60s, graying hair", "file": "assets/character_steve_eisman.jpg"},
    {"id": "location_data_center", "kind": "location", "name": "AI data center", "words": ["data center"],
     "look": "a vast server hall", "file": "assets/location_data_center.jpg"},
    {"id": "object_chip", "kind": "object", "name": "chip", "words": ["chip"], "look": "a chip"},   # no picture made
]}


def _bible_job(tmp_path, saved=("character_steve_eisman", "location_data_center")):
    wd = tmp_path / "build" / "asset_bible"; wd.mkdir(parents=True)
    (wd / "batch.json").write_text(json.dumps({"beats": [{"id": e["id"]} for e in BIBLE["entities"]]}), encoding="utf-8")
    (wd / "result.json").write_text(json.dumps({"project": "https://flow.google.com/project/abc", "saved": list(saved)}),
                                    encoding="utf-8")
    return tmp_path


def test_flow_refs_titles_in_bible_order(tmp_path):
    project, labels = asset_bible.flow_refs(_bible_job(tmp_path), BIBLE)
    assert project == "https://flow.google.com/project/abc"
    assert labels == {"character_steve_eisman": "S01", "location_data_center": "S02"}


def test_flow_refs_none_without_a_bible_batch(tmp_path):
    assert asset_bible.flow_refs(tmp_path, BIBLE) == (None, {})


def test_refs_for_names_only_what_the_line_says():
    labels = {"character_steve_eisman": "S01", "location_data_center": "S02"}
    assert asset_bible.refs_for(BIBLE, "Eisman walks the data center floor.", labels) == [
        {"label": "S01", "name": "Steve Eisman"}, {"label": "S02", "name": "AI data center"}]
    assert asset_bible.refs_for(BIBLE, "Moody's sees a shortfall.", labels) == []


def test_batch_json_carries_project_only_with_refs(tmp_path, monkeypatch):
    monkeypatch.setattr(flow_batch, "enabled", lambda cfg: (True, ""))
    seen = {}

    class P:
        stdout = iter(())
        def wait(self, timeout=None): return 0

    def fake_popen(cmd, **kw):
        seen.update(json.loads(Path(cmd[3]).read_text(encoding="utf-8"))); return P()

    monkeypatch.setattr(flow_batch.subprocess, "Popen", fake_popen)
    beats = [{"id": f"s{i}", "prompt": "p", "narration": "n", "refs": [{"label": "S01", "name": "Eisman"}] if i == 0 else []}
             for i in range(3)]
    flow_batch.run({}, tmp_path, beats, lambda m: None, project="https://flow.google.com/project/abc", first_n=3)
    assert seen["project"] == "https://flow.google.com/project/abc" and seen["first_n"] == 3
    for b in beats: b["refs"] = []
    seen.clear()
    flow_batch.run({}, tmp_path / "b", beats, lambda m: None, project="https://flow.google.com/project/abc", first_n=3)
    assert "project" not in seen


def test_video_failures_count_per_job_not_per_beat(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(mediaroutes, "available", lambda cfg, route=None: True)
    monkeypatch.setattr(mediaroutes, "run", lambda cfg, route, *a, **k: calls.append(route) or None)
    monkeypatch.setattr(mediaroutes, "_vfails", {})
    seed = tmp_path / "seed.jpg"; seed.write_bytes(b"x")
    for beat in ("s0_0", "s1_0", "s2_0", "s3_0", "s4_0", "s5_0"):
        sd = tmp_path / "build" / "director" / beat / "work" / "video"
        mediaroutes.video_rung({}, sd, {"vo": "x"}, beat, lambda m: None, image=seed)
    # Meta twice, then Grok twice, then nothing for the rest of the job
    assert calls == ["r7", "r7", "r16", "r16"]


def test_video_timeout_default_is_120(tmp_path, monkeypatch):
    got = {}
    monkeypatch.setattr(mediaroutes, "available", lambda cfg, route=None: True)
    monkeypatch.setattr(mediaroutes, "run", lambda cfg, route, *a, **k: got.update(k) or None)
    monkeypatch.setattr(mediaroutes, "_vfails", {})
    seed = tmp_path / "seed.jpg"; seed.write_bytes(b"x")
    mediaroutes.video_rung({}, tmp_path / "build" / "director" / "s0" / "v", {"vo": "x"}, "s0", lambda m: None, image=seed)
    assert got["timeout"] == 120
