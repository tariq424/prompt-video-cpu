"""Owner 2026-12-07 eve: the judge can watch a PUBLIC YouTube link instead of an uploaded file; a link run uploads nothing
and does not count against gemini_judge_per_day."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import gemini_judge as gj  # noqa: E402


def test_link_mode_uploads_nothing_and_skips_the_upload_cap(tmp_path, monkeypatch):
    v = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=24:duration=2", "-pix_fmt",
                    "yuv420p", str(v)], check=True)
    cfg = {"jobs_dir": str(tmp_path / "jobs"), "gemini_judge_per_day": 0}   # the upload cap is already reached
    seen = {}
    def fake_ask(cfg_, clip, prompt, log, timeout=900, url=None):
        seen.update(clip=clip, prompt=prompt, url=url); return '{"issues": [], "seen": ["0:00 a test pattern"]}'
    monkeypatch.setattr(gj, "ask", fake_ask)
    monkeypatch.setattr(gj, "judge_copy", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no upload copy in link mode")))
    rep = gj.judge(cfg, tmp_path, "factory", v, {"beats": []}, [("b1", 0, 60)], print, url="https://www.youtube.com/watch?v=x")
    assert rep and rep["issues"] == [] and seen["url"].endswith("v=x")
    assert seen["prompt"].startswith("Watch this YouTube video: https://www.youtube.com/watch?v=x")
    assert "I attached" not in seen["prompt"]
    assert not (tmp_path / "gemini_judge_usage.json").exists()   # not counted
    assert gj.judge(cfg, tmp_path, "factory", v, {"beats": []}, [], print) is None   # an upload run still obeys the cap


def test_a_link_gemini_cannot_open_is_no_verdict_not_a_clean_pass(tmp_path, monkeypatch):
    v = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=24:duration=2", "-pix_fmt",
                    "yuv420p", str(v)], check=True)
    for answer in ("CANNOT WATCH", '{"issues": []}'):   # 2026-12-07: a bare clean answer for a video it never opened
        monkeypatch.setattr(gj, "ask", lambda *a, answer=answer, **k: answer)
        assert gj.judge({}, tmp_path, "factory", v, {"beats": []}, [], print, url="https://youtu.be/x") is None
