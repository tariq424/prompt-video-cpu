"""Owner 2026-11-30: Gemini watches a clip as a sparing second opinion when the local check is unsure."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import gemini_check as g  # noqa: E402


def test_the_answer_is_read_from_json_or_plain_words():
    assert g.parse('Gemini said\n{"shows": "no", "seen": "clouds from a cockpit"}') == ("no", "clouds from a cockpit")
    assert g.parse("No, it doesn't show an engine fire.")[0] == "no"
    assert g.parse("Hard to tell.")[0] == "unsure"


def test_only_a_no_rejects_and_the_caps_keep_it_sparing(tmp_path, monkeypatch):
    jobs = tmp_path / "jobs"; work = jobs / "20261130_000000" / "build" / "x" / "stock" / "sheets"; work.mkdir(parents=True)
    cfg = {"jobs_dir": str(jobs), "gemini_check_per_video": 2, "gemini_check_per_day": 10}
    g._job_counts.clear()
    monkeypatch.setattr(g, "small_clip", lambda src, out: out)
    answers = iter([("no", "a cockpit view"), ("yes", "a jet engine"), ("no", "x")])
    monkeypatch.setattr(g, "watch", lambda cfg, clip, nar, main, log: next(answers))
    c = {"id": "px1", "preview": "http://x/clip.mp4"}
    assert g.second_opinion(cfg, c, "an engine fire", "a burning jet engine", work, lambda m: None)[0] == "no"
    assert g.second_opinion(cfg, c, "an engine fire", "a burning jet engine", work, lambda m: None) is None
    assert g.second_opinion(cfg, c, "an engine fire", "a burning jet engine", work, lambda m: None) is None   # per-video cap: not asked
    assert next(answers) == ("no", "x")


def test_a_page_problem_keeps_the_local_verdict(tmp_path, monkeypatch):
    g._job_counts.clear()
    monkeypatch.setattr(g, "small_clip", lambda src, out: out)
    def boom(*a, **k): raise RuntimeError("upload button not found")
    monkeypatch.setattr(g, "watch", boom)
    lines = []
    assert g.second_opinion({"jobs_dir": str(tmp_path)}, {"id": "a", "file": "f.mp4"}, "n", "m", tmp_path, lines.append) is None
    assert any("keeping the local verdict" in l for l in lines)
    assert g.second_opinion({"gemini_check_on": False}, {"id": "a", "file": "f"}, "n", "m", tmp_path, lambda m: None) is None
