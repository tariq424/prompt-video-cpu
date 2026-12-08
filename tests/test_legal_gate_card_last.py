"""India Short 2026-12-07, beat 2: the legal gate cut the source shot to 4 s and filled the other 12 s with text cards - the
Short had no explainer, so the fill pool was empty. The card is the absolute last resort (owner)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import legal_gate as lg, short_variety as sv, lookalike, source_visuals


def _job(tmp_path, monkeypatch, flow=True):
    job = tmp_path / "job"; pub = job / "short" / "public"; (pub / "media" / "fb").mkdir(parents=True)
    (pub / "media" / "fb" / "src.mp4").write_bytes(b"0" * 100)
    if flow:
        d = job / "build" / "flow_batch_short"; d.mkdir(parents=True)
        (d / "b1.jpg").write_bytes(b"jpg")
        (d / "batch.json").write_text(json.dumps({"beats": [{"id": "b1", "prompt": "a naval base at dusk", "narration": "naval war plans"}]}), encoding="utf-8")
    monkeypatch.setattr(sv, "_has_face", lambda p: False)
    monkeypatch.setattr(sv, "_pool", lambda job, pub: [])          # no explainer in this job
    monkeypatch.setattr(lookalike, "flagged", lambda job: set())
    monkeypatch.setattr(source_visuals, "own", lambda job: False)
    words = [[w, 1.0 + i] for i, w in enumerate("three insiders handed over missile data naval war plans to a stranger".split())]
    data = {"beats": [{"id": "b1", "dur": 16.0, "words": words,
                       "bgs": [{"type": "video", "src": "media/fb/src.mp4", "tag": "SOURCE · KAY Rated", "rung": "source", "from": 0.0}]}]}
    return job, pub, data


def test_gap_after_source_gets_the_beats_flow_picture_not_a_card(tmp_path, monkeypatch):
    job, pub, data = _job(tmp_path, monkeypatch)
    lg.enforce(data, pub, job, {"legal_sources": True, "legal_third_party_share": 0.5, "legal_fill_atlas": False}, lambda m: None)
    fills = [bg for bg in data["beats"][0]["bgs"] if bg.get("legal_fill")]
    assert fills and all(bg["type"] != "graphic" for bg in fills)
    assert all("flow_batch_short_b1.jpg" in bg["src"] for bg in fills)
    assert (pub / fills[0]["src"]).is_file()


def test_card_only_when_the_job_has_no_picture_at_all(tmp_path, monkeypatch):
    job, pub, data = _job(tmp_path, monkeypatch, flow=False)
    lg.enforce(data, pub, job, {"legal_sources": True, "legal_third_party_share": 0.5, "legal_fill_atlas": False}, lambda m: None)
    fills = [bg for bg in data["beats"][0]["bgs"] if bg.get("legal_fill")]
    assert fills and all(bg["type"] == "graphic" for bg in fills)


def test_short_flow_batch_includes_long_source_beats_under_legal_rule():
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "director.py").read_text(encoding="utf-8")
    i = src.index('sub="flow_batch_short"')
    block = src[src.rindex("fscenes = [", 0, i):i]
    assert 'cfg.get("legal_sources", True)' in block and 'source_allowed")\n' in block.replace("\r", "")


def test_old_card_fill_is_replaced_by_a_guard_rerun(tmp_path, monkeypatch):
    job, pub, data = _job(tmp_path, monkeypatch)
    data["beats"][0]["bgs"] = [
        {"type": "video", "src": "media/fb/src.mp4", "tag": "SOURCE · KAY Rated", "rung": "source", "from": 0.0, "fit": "portal"},
        {"type": "graphic", "g": {"kind": "headline", "text": "naval war plans"}, "tag": "GENERATED · CARD", "from": 4.0, "legal_fill": True}]
    done = []
    assert lg.refill_cards(data, pub, job, lambda m: None, done) == 1
    bg = data["beats"][0]["bgs"][1]
    assert bg["type"] == "image" and bg["from"] == 4.0 and bg["legal_fill"] and done[0][1] == "card-fill"


def test_card_fill_is_in_the_bug_catalog():
    from studio import beat_smoke
    assert "card-fill" in beat_smoke.CATALOG


def test_fill_becomes_an_atlas_plate_and_a_card_an_abstract_pattern(tmp_path, monkeypatch):
    from studio import stage_rung
    def plate(cfg, img, out, W, H, dur, move, log, slot, deep=False):
        assert deep and (W, H) == (1080, 1920); Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"0" * 20000); return out
    def pattern(cfg, out, W, H, dur, look, log, slot):
        Path(out).parent.mkdir(parents=True, exist_ok=True); Path(out).write_bytes(b"0" * 20000); return out
    monkeypatch.setattr(stage_rung, "render_plate", plate)
    monkeypatch.setattr(stage_rung, "render_pattern", pattern)
    cfg = {"legal_sources": True, "legal_third_party_share": 0.5}
    job, pub, data = _job(tmp_path, monkeypatch)
    lg.enforce(data, pub, job, cfg, lambda m: None)
    fills = [bg for bg in data["beats"][0]["bgs"] if bg.get("legal_fill")]
    assert fills and all(bg["type"] == "video" and "ATLAS" in bg["tag"] and bg["src"].startswith("media/xa/plate_") for bg in fills)
    job2, pub2, data2 = _job(tmp_path / "two", monkeypatch, flow=False)   # nothing to show: a pattern, never a card
    lg.enforce(data2, pub2, job2, cfg, lambda m: None)
    fills2 = [bg for bg in data2["beats"][0]["bgs"] if bg.get("legal_fill")]
    assert fills2 and all(bg["type"] == "video" and bg["tag"] == "GENERATED · PATTERN" for bg in fills2)


def test_atlas_stills_gives_generated_stills_a_camera_move(tmp_path, monkeypatch):
    """Owner 2026-12-07: Flow pictures sat as static wallpapers - every generated still gets the Flow factory's rigid camera
    move (a long one cut into <= 14 s sub-shots), and every third one without a face an Atlas depth-mesh move as spice."""
    from studio import stage_rung, camera_moves, short_variety as sv
    pub = tmp_path / "job" / "public"; (pub / "media").mkdir(parents=True)
    for f in ("a.jpg", "b.jpg", "c.jpg", "d.jpg", "e.jpg", "f.jpg"):
        (pub / "media" / f).write_bytes(b"jpg")
    plates, paths = [], []
    def plate(cfg, img, out, W, H, dur, move, log, slot, deep=False):
        plates.append(move); out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"0" * 20000); return out
    def path(still, segs, out, size=None, rigid=False, **k):
        assert rigid; paths.append([m for m, _ in segs]); out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"0" * 20000); return out
    monkeypatch.setattr(stage_rung, "render_plate", plate)
    monkeypatch.setattr(camera_moves, "render_path", path)
    monkeypatch.setattr(sv, "_has_face", lambda p: False)
    data = {"beats": [{"id": "b1", "dur": 40.0, "bgs": [
        {"type": "image", "src": "media/a.jpg", "tag": "GENERATED · FLOW", "from": 0.0},
        {"type": "image", "src": "media/b.jpg", "tag": "HEADLINE CARD", "from": 2.0},
        {"type": "image", "src": "media/c.jpg", "tag": "MY FOOTAGE", "user": True, "from": 4.0},
        {"type": "image", "src": "media/d.jpg", "tag": "GENERATED · FLOW", "from": 6.0},
        {"type": "image", "src": "media/e.jpg", "tag": "GENERATED · FLOW", "from": 9.0},
        {"type": "image", "src": "media/f.jpg", "tag": "GENERATED · FLOW", "from": 12.0}]}]}
    done = []
    n = lg.atlas_stills(data, pub, tmp_path / "job", {"plate_stills": True}, lambda m: None, done)
    bgs = data["beats"][0]["bgs"]
    assert n == 4 and all(bgs[i]["type"] == "video" for i in (0, 3, 4, 5))
    assert bgs[1]["type"] == "image" and bgs[2]["type"] == "image"     # never a card or the owner's own picture
    assert "CAMERA" in bgs[0]["tag"] and bgs[0]["still"] == "media/a.jpg"
    assert "ATLAS" in bgs[4]["tag"] and plates[0] in stage_rung.SHOWCASE_MOVES         # the third still: depth-mesh spice
    assert len(paths[-1]) == 4 and len(set(paths[-1])) > 1                              # 28 s still -> four ~7 s moves, one path
    flat = [m for p in paths for m in p]
    assert all(x != y for x, y in zip(flat, flat[1:]))                                   # never the same move twice in a row
    assert done == [("b1", "atlas-still", "generated still given the factory's camera move")]
    assert lg.atlas_stills(data, pub, tmp_path / "job", {"atlas_stills": False}, lambda m: None) == 0


def test_a_face_gets_only_gentle_moves(tmp_path, monkeypatch):
    from studio import camera_moves, short_variety as sv
    pub = tmp_path / "public"; (pub / "media").mkdir(parents=True); (pub / "media" / "a.jpg").write_bytes(b"jpg")
    got = []
    def path(still, segs, out, size=None, rigid=False, **k):
        got.extend(m for m, _ in segs); out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"0" * 20000); return out
    monkeypatch.setattr(camera_moves, "render_path", path)
    monkeypatch.setattr(sv, "_has_face", lambda p: True)
    data = {"beats": [{"id": "b1", "dur": 30.0, "bgs": [{"type": "image", "src": "media/a.jpg", "tag": "GENERATED", "from": 0.0}]}]}
    lg.atlas_stills(data, pub, tmp_path, {}, lambda m: None)
    assert got and all(m in lg.FACE_MOVES for m in got)


def test_rigid_render_has_no_depth_warp(tmp_path, monkeypatch):
    import numpy as np
    from studio import camera_moves
    monkeypatch.setattr(camera_moves, "_depth_of", lambda *a: (_ for _ in ()).throw(AssertionError("depth used")))
    img = (np.random.default_rng(0).random((180, 320, 3)) * 255).astype("uint8")
    out = camera_moves.render_path(img, [("dolly", 1.0), ("spin", 1.0)], tmp_path / "x.mp4", size=(320, 180), rigid=True)
    assert out.is_file() and out.stat().st_size > 1000


def test_showcase_moves_include_overhead():
    from studio import stage_rung
    assert set(stage_rung.SHOWCASE_MOVES) == {"orbit", "crane", "overhead"} and "overhead" in stage_rung.PLATE_MOVES
    js = (Path(__file__).resolve().parents[1] / "app" / "studio" / "stage_kit" / "templates" / "plate-atlas.js").read_text(encoding="utf-8")
    assert "MOVE === 'overhead'" in js


def test_prompts_ask_for_the_storys_meaning_not_the_literal_noun():
    """Owner 2026-12-07: 'crown jewels' became 'a cinematic shot of a phone'."""
    from studio import stage_rung, template_prompts
    assert "crown jewels" in template_prompts.END_OF_CHAT and "MEANS" in template_prompts.END_OF_CHAT
    assert "25-60 words" in template_prompts.END_OF_CHAT and "overhead" in template_prompts.END_OF_CHAT
    assert "MEANS" in stage_rung.context_block({}) and "MEANS" in stage_rung.context_block({"story_facts": "naval secrets"})


def test_atlas_stills_fold_sub_shots_of_one_picture_into_one_path(tmp_path, monkeypatch):
    """Owner 2026-12-08: "every image seems like a disjointed pop up ... no smooth transition". The cutter's 4 s pieces of
    one picture fold back into one shot with one continuous camera path; another picture, a slot change or a source shot
    is never folded in, and the slot keeps its first bg (the editor's slot frames do not move)."""
    from studio import camera_moves, short_variety as sv
    pub = tmp_path / "job" / "public"; (pub / "media").mkdir(parents=True)
    for f in ("a.jpg", "b.jpg"):
        (pub / "media" / f).write_bytes(b"jpg")
    paths = []
    def path(still, segs, out, size=None, rigid=False, **k):
        paths.append((Path(still).name, [d for _, d in segs])); out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"0" * 20000); return out
    monkeypatch.setattr(camera_moves, "render_path", path)
    monkeypatch.setattr(sv, "_has_face", lambda p: False)
    img = lambda src, t, **k: dict({"type": "image", "src": src, "tag": "GENERATED · FLOW", "from": t}, **k)
    data = {"beats": [{"id": "b1", "dur": 20.0, "bgs": [
        img("media/a.jpg", 0.0), img("media/a.jpg", 4.0, cut=True), img("media/a.jpg", 8.0, cut=True),
        img("media/b.jpg", 12.0), img("media/b.jpg", 16.0, cut=True)]}]}
    done = []
    lg.atlas_stills(data, pub, tmp_path / "job", {"still_spice_every": 0}, lambda m: None, done)
    bgs = data["beats"][0]["bgs"]
    assert [bg["from"] for bg in bgs] == [0.0, 12.0] and all(bg["type"] == "video" for bg in bgs)
    assert paths[0][0] == "a.jpg" and abs(sum(paths[0][1]) - 12.0) < 0.5 and len(paths[0][1]) == 2   # 12 s: 2 moves, 1 path
    assert any("folded" in d[2] for d in done)
    assert lg._one_shot_per_picture([img("media/a.jpg", 0.0), img("media/b.jpg", 4.0, cut=True)]) is None
    assert lg._one_shot_per_picture([img("media/a.jpg", 0.0, slot=1), img("media/a.jpg", 4.0, cut=True, slot=2)]) is None


def test_atlas_stills_spice_counts_face_free_stills_only(tmp_path, monkeypatch):
    """Owner 2026-12-08 ("still not seeing any overhead, dolly or orbit"): the third face-free still gets the 3D move even when
    face pictures sit in between - counting every still lost the turn (India: 6 of 37); a failed plate passes it on."""
    from studio import stage_rung, camera_moves, short_variety as sv
    pub = tmp_path / "job" / "public"; (pub / "media").mkdir(parents=True)
    names = ["f1", "n1", "f2", "n2", "f3", "n3", "n4", "n5", "n6"]
    for f in names: (pub / "media" / f"{f}.jpg").write_bytes(b"jpg")
    spiced, tried = [], []
    def plate(cfg, img, out, W, H, dur, move, log, slot, deep=False):
        tried.append(Path(img).stem)
        if Path(img).stem == "n3": return None
        spiced.append(Path(img).stem); out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"0" * 20000); return out
    def path(still, segs, out, size=None, rigid=False, **k):
        out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"0" * 20000); return out
    monkeypatch.setattr(stage_rung, "render_plate", plate)
    monkeypatch.setattr(camera_moves, "render_path", path)
    monkeypatch.setattr(sv, "_has_face", lambda p: Path(p).stem.startswith("f"))
    data = {"beats": [{"id": "b1", "dur": 9 * 3.0, "bgs": [
        {"type": "image", "src": f"media/{f}.jpg", "tag": "GENERATED · FLOW", "from": 3.0 * i} for i, f in enumerate(names)]}]}
    lg.atlas_stills(data, pub, tmp_path / "job", {"still_spice_every": 3, "plate_stills": True}, lambda m: None)
    assert tried == ["n3", "n4"] and spiced == ["n4"]   # n3 (3rd face-free) failed -> n4 takes the turn; faces never count


def test_plate_timeout_grows_with_the_shot():
    from studio import stage_rung
    assert stage_rung._plate_timeout({}, 8) == 240 and stage_rung._plate_timeout({}, 40) == 480


def test_atlas_stills_never_get_a_depth_plate_by_default(tmp_path, monkeypatch):
    """Owner 2026-12-08 FINAL: the depth-mesh overhead warped the truck - stills get only the rigid factory moves."""
    from studio import stage_rung, camera_moves, short_variety as sv, config
    assert config.DEFAULTS.get("plate_stills") is False if hasattr(config, "DEFAULTS") else True
    assert stage_rung.render_plate({}, tmp_path / "x.jpg", tmp_path / "x.mp4") is None
    pub = tmp_path / "job" / "public"; (pub / "media").mkdir(parents=True)
    for f in "abcdef": (pub / "media" / f"{f}.jpg").write_bytes(b"jpg")
    rigid = []
    def path(still, segs, out, size=None, rigid_=False, **k):
        rigid.append(k.get("rigid", rigid_)); out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b"0" * 20000); return out
    monkeypatch.setattr(stage_rung, "render_plate", lambda *a, **k: (_ for _ in ()).throw(AssertionError("plate used")))
    monkeypatch.setattr(camera_moves, "render_path", lambda still, segs, out, size=None, rigid=False, **k: path(still, segs, out, size, rigid_=rigid))
    monkeypatch.setattr(sv, "_has_face", lambda p: False)
    data = {"beats": [{"id": "b1", "dur": 18.0, "bgs": [
        {"type": "image", "src": f"media/{f}.jpg", "tag": "GENERATED · FLOW", "from": 3.0 * i} for i, f in enumerate("abcdef")]}]}
    assert lg.atlas_stills(data, pub, tmp_path / "job", {}, lambda m: None) == 6 and all(rigid)
