"""2026-12-07: a Short-only job crashed the main-channel drop with KeyError 'long' and retried every 10 min forever."""
import json
from app.studio import youtube_main as y


def test_short_only_job_drops_the_short(tmp_path, monkeypatch):
    jd = tmp_path / "20261207_000000"; (jd / "output").mkdir(parents=True)
    vid = jd / "output" / "x_short.mp4"; vid.write_bytes(b"0" * 10)
    (jd / "state.json").write_text(json.dumps({"title": "T"}), encoding="utf-8")
    monkeypatch.setattr(y, "outputs", lambda d: [("short", str(vid))])
    monkeypatch.setattr(y, "fit_short", lambda d, p, say: p)
    monkeypatch.setattr(y, "_draft", lambda cfg, job, kind, *a, **k: {"kind": kind, "visibility": "unlisted"})
    import app.studio.media as media
    monkeypatch.setattr(media, "dur", lambda p: 170.0)
    sent = []
    monkeypatch.setattr(y, "_publish", lambda cfg, body: sent.append(body) or "t1")
    def http(cfg, path, data=None, **k):
        if path.startswith("/publish/status"): return {"status": "complete", "result": {"url": "https://youtu.be/abc", "video_id": "abc"}}
        if path == "/drops/prune": return {}
        return []
    monkeypatch.setattr(y, "_http", http)
    monkeypatch.setattr(y.time, "sleep", lambda s: None)
    assert y.process({}, jd) is True
    assert [b["kind"] for b in sent] == ["short"]
    led = json.loads((jd / "output" / y.LEDGER).read_text(encoding="utf-8"))
    assert led["drops"][-1]["short"]["url"] == "https://youtu.be/abc"
