"""owner 2026-12-04: everything preplanned - per beat a first choice, backups, then a still, then the card."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import asset_bible, config, roadmap
import pytest


@pytest.fixture(autouse=True)
def _pre_legal(request, monkeypatch):
    """The chains below are the pre-2026-12-07 order; test_legal_chain_* run with legal_sources on."""
    if "legal" not in request.node.name:
        monkeypatch.setattr(roadmap, "_legal", lambda: False)


def test_legal_chain_hunts_stock_first_source_only_as_evidence_no_snapshot():
    c = roadmap.chain("The sailor handed over fleet movements.", src="clip", has_source=True)
    assert c[:2] == ["stock", "source"] and "snapshot" not in c and c[-1] == "card"
    plain = roadmap.chain("He sat with his mother.", has_source=True)
    assert plain[0] == "stock" and "source" not in plain   # no source backup on every beat any more
    assert roadmap.legal_head(["grok", "stock", "card"]) == ["stock", "source", "grok", "card"]


def test_every_chain_ends_with_still_then_card():
    for vo in ("He sat with his mother.", "The jet slammed into the runway and the wing broke off.", "The 737 was descending."):
        c = roadmap.chain(vo)   # 2026-12-06: the whole shared ladder, then the source still, the drawn floor, the card
        assert c[-1] == "card" and c.index("cloud") < c.index("static_image") < c.index("snapshot") and len(c) == len(set(c))


def test_dynamic_only_when_called_for_rapier_and_js_first():
    assert roadmap.chain("The jet slammed into the runway and the wing broke off.")[:2] == ["physics_react", "blender"]
    assert roadmap.chain("The flydubai 737 was descending into Dubai.")[0] == "blender"
    quiet = roadmap.chain("He sat with his mother and talked about forgiveness.")
    head = quiet[:quiet.index("snapshot")]   # the drawn floor comes only after every picture rung and the source still
    assert quiet[0] == "flow_batch" and "threejs" not in head and "motion" not in head and "blender" not in quiet


def test_flow_timeout_has_plan_b_atlas_or_rapier_only_when_the_line_calls_for_it():
    c = roadmap.chain("He sat with his mother.")
    assert "blender" not in c   # owner 2026-12-04: a plain line is never forced into a drawn scene
    c = roadmap.chain("The building collapsed.")
    assert "physics_react" in c and "blender" in c


def test_the_source_moment_is_a_backup_on_every_beat():
    c = roadmap.chain("He sat with his mother.", has_source=True)
    assert c.index("flow_batch") < c.index("source") < c.index("stock") < c.index("cloud")
    c = roadmap.chain("The building collapsed.", has_source=True)
    assert c.index("source") < c.index("stock")


def test_plan_lists_source_clips_and_rotates_bible_angles(tmp_path):
    ent = {"id": "character_kw", "kind": "character", "name": "Katt", "words": ["katt"], "file": "assets/a.jpg",
           "angles": {"front": "assets/a.jpg", "profile": "assets/b.jpg", "wide": "assets/c.jpg"}}
    vis = [{"id": f"s0_{i}", "director": {"vo": "Katt walks in.", "role": "context", "source_allowed": i == 0},
            **({"source_visual": {"start": 12.0, "duration": 6.0, "purpose": "his own words"}} if i == 0 else {})} for i in range(3)]
    rm = roadmap.plan(dict(config.DEFAULTS), tmp_path, {"sections": [{"visuals": vis}]}, {"entities": [ent]}, log=lambda *_: None)
    assert rm["extract"] == [{"beat": "s0_0", "start": 12.0, "secs": 6.0, "why": "his own words"}]
    assert rm["beats"][0]["first"] == "source"
    assert [b["bible"]["angle"] for b in rm["beats"]] == ["front", "profile", "wide"]
    assert (tmp_path / "build" / "roadmap.md").is_file()


def test_bible_sheet_has_every_angle():
    assert [a for a, _ in asset_bible.angles_of({"asset_bible_angles": 3}, "location")] == ["wide", "overhead", "detail"]
    assert "aerial" in asset_bible.prompt_of({"kind": "location", "look": "A park."}, "overhead")


def test_timeline_check_flags_flashes_and_repeats(tmp_path):
    tz = {"beats": [{"id": "s1", "start": 0, "dur": 10, "bgs": [{"type": "image", "src": "a.jpg", "from": 0},
                                                              {"type": "video", "src": "v.mp4", "from": 1.0},
                                                              {"type": "video", "src": "v.mp4", "from": 5.0}]}]}
    notes = roadmap.check_timeline(tmp_path, tz, log=lambda *_: None)
    assert any("only 1.0s" in n for n in notes) and any("same shot" in n for n in notes)
