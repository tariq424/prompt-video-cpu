"""Owner 2026-12-05: "make sure all assets are good before assembly", "backups in tow", and "whenever you find a bug, it
becomes a smoke test with a backup". asset_gate.gate runs at the end of render_media.sanitize_timeline."""
import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import asset_gate, beat_smoke, media  # noqa: E402


def _job(tmp_path):
    pub = tmp_path / "job" / "build" / "public"; (pub / "img").mkdir(parents=True); (pub / "media").mkdir()
    return tmp_path / "job", pub


def _png(p, color="red"):
    p.parent.mkdir(parents=True, exist_ok=True); Image.new("RGB", (64, 36), color).save(p)


def test_a_missing_picture_is_copied_back_from_the_job(tmp_path):
    job, pub = _job(tmp_path)
    _png(job / "stills" / "a.png")   # a stage wrote it outside the render folder
    data = {"beats": [{"id": "s1", "bgs": [{"type": "image", "src": "img/a.png", "from": 0}]}]}
    done = asset_gate.gate(data, pub, log=lambda m: None)
    assert (pub / "img" / "a.png").is_file() and data["beats"][0]["bgs"][0]["src"] == "img/a.png"
    assert [c for _, c, _ in done] == ["asset-missing"]


def test_a_lost_picture_falls_to_the_previous_picture_then_a_card(tmp_path):
    job, pub = _job(tmp_path)
    _png(pub / "img" / "ok.png"); (pub / "img" / "bad.png").write_bytes(b"not a picture" * 40)
    data = {"beats": [{"id": "s1", "words": [["Money", 0, 1]], "bgs": [
        {"type": "image", "src": "img/ok.png", "from": 0}, {"type": "image", "src": "img/bad.png", "from": 2}]},
        {"id": "s2", "words": [["Debt", 0, 1]], "bgs": [{"type": "image", "src": "img/gone.png", "from": 0}]}]}
    asset_gate.gate(data, pub, log=lambda m: None)
    assert data["beats"][0]["bgs"][1]["src"] == "img/ok.png" and data["beats"][0]["bgs"][1]["from"] == 2
    assert data["beats"][1]["bgs"][0]["type"] == "graphic"


def test_every_clip_gets_a_backup_still_before_the_bundle_and_its_index_moved_to_the_front(tmp_path):
    job, pub = _job(tmp_path)
    clip = pub / "media" / "c.mp4"
    media.ff("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30", "-frames:v", 60, "-c:v", "libx264", "-pix_fmt", "yuv420p", clip)
    assert asset_gate._moov_at_end(clip)   # ffmpeg writes the index last unless told otherwise
    data = {"beats": [{"id": "b1", "bgs": [{"type": "video", "src": "media/c.mp4", "from": 0}]}]}
    done = asset_gate.gate(data, pub, log=lambda m: None)
    bg = data["beats"][0]["bgs"][0]
    assert bg["type"] == "video" and (pub / bg["backup"]).is_file()
    assert not asset_gate._moov_at_end(clip)
    assert any(c == "moov-at-end" for _, c, _ in done)


def test_the_gate_fixes_are_in_the_bug_catalog():
    for cid in ("asset-missing", "moov-at-end", "backup-after-bundle"):
        assert cid in beat_smoke.CATALOG
