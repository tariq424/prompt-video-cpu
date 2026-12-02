"""Owner 2026-12-01: the video rung makes ONE seeded attempt per beat and moves on; no seed -> nothing is tried."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import mediaroutes as mr


def _setup(monkeypatch, results):
    calls = []
    def fake_run(cfg, route, desc, aspect, out, log, image=None, timeout=None):
        calls.append((route, image, timeout))
        ok = results.pop(0) if results else False
        if ok:
            Path(out).write_bytes(b"x" * 5000); return {"output": Path(out), "note": ""}
        return None
    monkeypatch.setattr(mr, "run", fake_run)
    monkeypatch.setattr(mr, "available", lambda cfg, route=None: True)
    from studio import media
    monkeypatch.setattr(media, "ok", lambda p: Path(p).is_file() and Path(p).stat().st_size > 1000)
    mr._vfails.clear()
    return calls


def test_no_seed_tries_nothing(tmp_path, monkeypatch):
    calls = _setup(monkeypatch, [])
    assert mr.video_rung({}, tmp_path, {"vo": "x"}, "b1", lambda m: None) == (None, None, None)
    assert calls == []


def test_one_attempt_per_beat_with_the_seed(tmp_path, monkeypatch):
    calls = _setup(monkeypatch, [False])
    seed = tmp_path / "s.jpg"; seed.write_bytes(b"j")
    assert mr.video_rung({}, tmp_path, {"vo": "x"}, "b1", lambda m: None, image=seed) == (None, None, None)
    assert len(calls) == 1 and calls[0][0] == "r7" and Path(calls[0][1]) == seed and calls[0][2] == 120


def test_service_failing_twice_is_skipped_for_the_job(tmp_path, monkeypatch):
    calls = _setup(monkeypatch, [False, False, True])
    seed = tmp_path / "s.jpg"; seed.write_bytes(b"j")
    for k in ("b1", "b2"): mr.video_rung({}, tmp_path, {"vo": "x"}, k, lambda m: None, image=seed)
    clip, tag, rung = mr.video_rung({}, tmp_path, {"vo": "x"}, "b3", lambda m: None, image=seed)
    assert [c[0] for c in calls] == ["r7", "r7", "r16"] and rung == "grok video" and clip
