"""Owner 2026-12-02: a done job shows the length of each video; the list never waits for ffprobe."""
import time
from studio import pipeline


def test_video_secs_probes_off_thread_then_caches(tmp_path, monkeypatch):
    f = tmp_path / "v.mp4"; f.write_bytes(b"x" * 100)
    from studio import media
    monkeypatch.setattr(media, "dur", lambda p, tries=1: 89.44)
    monkeypatch.setattr(pipeline, "_VSECS", {}); monkeypatch.setattr(pipeline, "_VTODO", [])
    assert pipeline.video_secs(str(f)) is None          # first ask: queued, not waited for
    for _ in range(50):
        if pipeline.video_secs(str(f)): break
        time.sleep(0.05)
    assert pipeline.video_secs(str(f)) == 89.4


def test_video_secs_none_for_missing_file(tmp_path):
    assert pipeline.video_secs(str(tmp_path / "nope.mp4")) is None and pipeline.video_secs("") is None
