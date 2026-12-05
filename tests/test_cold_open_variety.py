"""Owner 2026-12-04: a cold open, real-3D variety on repeated pictures, close-ups on podcast grids."""
import json
from pathlib import Path

from studio import cutting, cold_open, camera_moves, stage_rung, config


def test_grid_clips_get_speaker_close_ups(monkeypatch, tmp_path):
    from studio import reframe
    monkeypatch.setattr(reframe, "_frames", lambda p, k=1, width=960: ["frame"])
    monkeypatch.setattr(reframe, "faces", lambda im, min_frac=0.04: [(0.1, 0.1, 0.2, 0.25), (0.6, 0.55, 0.7, 0.7)])
    data = {"beats": [{"bgs": [{"type": "video", "src": f"vid/{i}.mp4", "tag": "SOURCE · Show", "from": 0}]} for i in range(4)]}
    assert cutting.face_punches(data, tmp_path, lambda m: None) == 2
    pun = [b["bgs"][0].get("punch") for b in data["beats"]]
    assert pun[0] is None and pun[2] is None and pun[1] and pun[3]           # every other shot stays the whole grid
    assert 1.6 <= pun[1]["s"] <= 3.0 and all(0 <= pun[1][k] <= 1 for k in "xy")


def test_one_face_clip_is_left_whole(monkeypatch, tmp_path):
    from studio import reframe
    monkeypatch.setattr(reframe, "_frames", lambda p, k=1, width=960: ["frame"])
    monkeypatch.setattr(reframe, "faces", lambda im, min_frac=0.04: [(0.4, 0.2, 0.6, 0.6)])
    data = {"beats": [{"bgs": [{"type": "video", "src": "a.mp4", "tag": "SOURCE · Show", "from": 0}]} for _ in range(2)]}
    assert cutting.face_punches(data, tmp_path, lambda m: None) == 0


def test_cold_open_needs_two_shots(tmp_path):
    job = tmp_path / "job"; (job / "motion").mkdir(parents=True)
    plan = {"sections": [{"id": "s0", "visuals": [{"id": "s0_0"}]}]}
    assert cold_open.shots(job, plan, {}, 1920, 1080, lambda m: None) == []
    assert cold_open.shots(job, plan, {"cold_open": False}, 1920, 1080, lambda m: None) == []


def test_six_real_moves_and_depth_by_default():
    assert set(stage_rung.PLATE_MOVES) >= {"dolly", "pan", "crane", "orbit", "pull", "close"}
    assert set(camera_moves.ATLAS_MOVE.values()) <= set(stage_rung.PLATE_MOVES)
    assert config.DEFAULTS["camera_moves"] == "static" and camera_moves.mode({"camera_moves": "static"}) == "legacy" and camera_moves.mode({"camera_moves": "atlas"}) == "framed"


def test_chapters_pair_by_section_id_with_a_cold_open():
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "explainer.py").read_text(encoding="utf-8")
    assert 'chap = [(by_id[s["id"]], s["title"]) for s in plan["sections"] if s["id"] in by_id]' in src
    assert "chap[0] = (0.0, chap[0][1])" in src


def test_cold_open_never_uses_the_opening_pictures(tmp_path):
    """Owner 2026-12-04: the AI-network hall closed the cold open and filled the first beat after the title."""
    job = tmp_path / "job"; (job / "stills").mkdir(parents=True)
    secs = []
    for i in range(4):
        vis = []
        for k in range(2):
            bid = f"s{i}_{k}"; (job / "stills" / f"{bid}_pic.jpg").write_bytes(b"x")
            vis.append({"id": bid, "picture": f"stills/{bid}_pic.jpg"})
        secs.append({"id": f"s{i}", "vo": "word " * 20, "visuals": vis})
    got = [b for _, _, b in cold_open._candidates(job, {"sections": secs})]
    assert not any(b.startswith("s0_") for b in got) and got
