"""Owner 2026-12-06: 'how come there are no overhead shots at all ... neither any camera view going around people?' and the
factory's prompt route (DeepSeek + the owner's guideline doc, sanitized, references first). Three fixes pinned here:
framing variety in the written shot, the factory sanitizer on every Flow prompt, Veo orbit rows within the shared allowance."""
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "scripts"))
from studio import beat_smoke, flow_batch, flow_prompts as fp, story_facts  # noqa: E402


class FakeLLM:
    replies = []
    asks = []
    def __init__(self, *a): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def chat_json(self, system, ask, max_tokens=0):
        FakeLLM.asks.append(ask); return FakeLLM.replies.pop(0)


def _shots(monkeypatch, replies):
    import studio.llm as L
    FakeLLM.replies, FakeLLM.asks = list(replies), []
    monkeypatch.setattr(L, "LLM", FakeLLM)
    story_facts._SHOTS.clear(); story_facts._LAST["angle"] = None


LONG = "word " * 20


def test_shot_names_its_framing_and_never_repeats_the_previous_beat(monkeypatch):
    _shots(monkeypatch, [{"prompt": "Tabuk airport " + LONG, "angle": "aerial"},
                         {"prompt": "Tabuk ramp again " + LONG, "angle": "aerial"},   # same framing: asked again
                         {"prompt": "Two pilots on the flight deck " + LONG, "angle": "eye"}])
    cfg = {"story_facts": "A flydubai 737 diverted to Tabuk."}
    a = story_facts.shot_prompt(cfg, "The jet came down at Tabuk.", log=lambda *_: None)
    assert a.startswith("Tabuk airport") and story_facts.shot_angle(a) == "aerial"
    b = story_facts.shot_prompt(cfg, "The crew waited for clearance.", log=lambda *_: None)
    assert story_facts.shot_angle(b) == "eye"
    assert "Not aerial" in FakeLLM.asks[1] and "DIFFERENT framing" in FakeLLM.asks[2]
    for k in ("aerial", "overhead", "low", "close"):
        assert k in FakeLLM.asks[0]


def test_veo_picks_people_and_aerial_beats_never_neighbours():
    beats = [{"id": "a", "prompt": "Pilots walking across the ramp at dusk", "angle": "tracking"},
             {"id": "b", "prompt": "Crowd of passengers in the terminal", "angle": "wide"},
             {"id": "c", "prompt": "A contract on a desk", "angle": "close"},
             {"id": "d", "prompt": "Tabuk airport from above", "angle": "aerial"},
             {"id": "e", "prompt": "The terminal facade", "angle": "low"}]
    got = flow_batch.veo_pick({}, beats)
    assert got[0] in ("a", "b") and "c" not in got and "e" not in got and "d" in got
    assert not ({"a", "b"} <= set(got))   # never two neighbouring beats
    assert flow_batch.veo_pick({"flow_batch_veo_on": False}, beats) == []


def test_veo_rows_keep_only_what_todays_allowance_has_left(tmp_path):
    jobs = tmp_path / "jobs"; jobs.mkdir()
    beats = [{"id": "a", "prompt": "Pilots on the ramp"}, {"id": "d", "prompt": "The airport", "angle": "aerial"},
             {"id": "f", "prompt": "A hangar"}]
    base = {"jobs_dir": str(jobs), "veo_daily": 3, "veo_max": 2}
    fp.veo_add(str(jobs), 2)
    out = fp.veo_rows(beats, {**base, "veo": ["a", "d", "f"]}, log=lambda *_: None)
    assert list(out) == ["a"] and "orbit around the people" in out["a"]
    fp.veo_add(str(jobs), 1)
    assert fp.veo_rows(beats, {**base, "veo": ["a"]}, log=lambda *_: None) == {}
    assert fp.ledger_file(str(jobs)) == tmp_path / "veo_ledger.json"   # Video Studio's own ledger, beside the jobs folder


def test_veo_rows_order_and_aerial_move(tmp_path):
    beats = [{"id": "a", "prompt": "Pilots on the ramp"}, {"id": "d", "prompt": "The airport", "angle": "aerial"}]
    out = fp.veo_rows(beats, {"jobs_dir": str(tmp_path / "j"), "veo": ["d", "a"], "veo_max": 2}, log=lambda *_: None)
    assert list(out) == ["d", "a"] and "aerial" in out["d"]
    assert fp.veo_rows(beats, {"jobs_dir": str(tmp_path / "j")}, log=lambda *_: None) == {}


def test_own_sanitizer_softens_refused_words_and_keeps_the_shot():
    assert fp.sanitize("A quiet harbour at dawn, aerial view") == "A quiet harbour at dawn, aerial view"
    out = fp.sanitize("Soldiers with rifles at a missile base after an airstrike, children watching, blood on the road")
    for w in ("soldier", "rifle", "missile", "airstrike", "children", "blood"):
        assert w not in out.lower(), w
    assert "base" in out and "road" in out
    src = (ROOT / "scripts" / "flow_batch_driver.py").read_text(encoding="utf-8")
    assert "fp.sanitize(" in src and "sanitize_prompt" not in src and "veo_today" not in src


def test_veo_clip_found_beside_its_poster(tmp_path):
    pic = tmp_path / "s1_0.jpg"; pic.write_bytes(b"x")
    assert flow_batch.clip_for(pic) is None
    (tmp_path / "s1_0.mp4").write_bytes(b"0" * 20000)
    assert flow_batch.clip_for(pic) == tmp_path / "s1_0.mp4"


def test_catalog_names_both():
    assert "same-framing" in beat_smoke.CATALOG and "flow-refused-word" in beat_smoke.CATALOG


def test_nothing_imports_the_video_factory():
    """Owner 2026-12-06: 'nothing in this project should be importing from video factory'."""
    import re
    for f in list((ROOT / "app" / "studio").glob("*.py")) + list((ROOT / "scripts").glob("*.py")) + [ROOT / "app" / "server.py"]:
        src = f.read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"^\s*(import|from)\s+(flow_automation|topic_video|flow_generate|interlock|deepseek_client)\b", src, re.M), f.name
        assert "video-flow" not in src.replace("(F:/code/video-flow)", ""), f.name


def test_flow_profile_is_this_projects_own():
    from studio import flow_web
    from studio import mediaroutes
    cfg = {"jobs_dir": r"F:ideos_test\jobs"}   # 2026-12-06: the media routes' signed-in Flow profile, not a second empty one
    assert flow_web.profile_dir(cfg) == mediaroutes.data_dir(cfg) / "profiles" / "flow" and flow_web.cdp_port({}) == 9232
    assert not flow_batch.enabled({"jobs_dir": "x", "flow_profile_dir": str(ROOT / "no_such_profile")})[0]
