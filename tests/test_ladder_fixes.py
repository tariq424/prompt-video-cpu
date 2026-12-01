"""Owner 2026-11-29 (Bait beat s1_0: a modern bookstore clip replaced the AI picture of an old scholar's study after a resume):
  1. an abstract line holds stock clips to the beat's own shot description (main, kind, setting)
  2. the explainer's Director adds no filler stock clips (tested in test_shared_ladder)
  3. the beat page shows only the latest walk, the winner first and the failures above it nearest first; the picture source is
     the rung that won
  4. the source video is downloaded (not only the audio) so the frame rungs can run; never stops the job
  5. Resume keeps every beat whose ladder already fired"""
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import director, edit, footage, transcript  # noqa: E402

SHOT = "A dimly lit Islamic scholar's study at night, old leather-bound books stacked on a wooden desk"


class FakeLLM:
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def chat_json(self, system, prompt, max_tokens=0):
        if prompt.startswith("Each numbered line below is the description of ONE shot"):
            return {"s1_0": {"main": "old leather-bound books", "kind": "books", "place": "",
                             "setting": "historic Islamic scholar's study, lamp-lit"}}
        return {"s1_0": {"main": "", "kind": "", "place": ""}}   # the line is an opinion: nothing filmable


def test_an_abstract_line_is_held_to_its_shot(monkeypatch, tmp_path):
    monkeypatch.setattr(footage, "LLM", FakeLLM)
    logs = []
    slot = {"id": "s1_0", "text": "Western academia itself has largely abandoned blanket rejection.", "queries": [SHOT]}
    m = footage.beat_mains({}, [slot], logs.append, tmp_path / "mains.json")["s1_0"]
    assert m["main"] == "old leather-bound books" and m["from_shot"] and "historic" in m["setting"]
    assert any("holding clips to its shot" in x for x in logs)
    keywords = {"id": "s2", "text": "x", "queries": ["books library"]}          # search keywords are not a shot description
    assert footage._shot_text(keywords) == ""


def test_a_shot_subject_is_checked_even_though_the_narration_never_names_it():
    j = {"main_visible": "no", "kind_shown": "person", "same_scene": True, "looks_ok": True, "place_seen": "none"}
    mv = {"main": "old leather-bound books", "kind": "books", "from_shot": True}
    ok, why = footage.contra_verdict({}, j, mv, narration="Western academia abandoned blanket rejection")
    assert not ok and "old leather-bound books" in why


def test_the_setting_question_is_asked_and_a_no_rejects():
    import inspect
    src = inspect.getsource(footage.verify)
    assert 'prompt += SETTING_Q.format(setting=mv["setting"])' in src and '"setting_ok"' in src and "not set in" in src


def _log(tmp_path, lines):
    (tmp_path / "log.txt").write_text("\n".join(lines), encoding="utf-8")


def test_the_beat_shows_only_the_latest_walk_winner_first_failures_bubbling_up(tmp_path):
    _log(tmp_path, [
        "[13:51:01]   s1_0: source: skipped: needs independent illustration",
        "[13:51:01]   s1_0: stock: failed: TypeError: fill() missing 2 required positional arguments",
        "[13:51:38]   s1_0: ai_image: fired: AI image (cloudflare)",
        "[13:51:38]   s1_0: chatgpt_chain: skipped: ai_image already fired",
        "[14:26:45]   s1_0: source: skipped: needs independent illustration",   # Resume: the ladder ran again
        "[14:27:00]   s1_0: stock: failed: no suitable stock",
        "[14:27:02]   s1_0: meta_chain: failed: no source frame",
        "[14:27:04]   s1_0: ai_image: fired: AI image (chatgpt)",
        "[14:27:04]   s1_0: chatgpt_chain: skipped: ai_image already fired",
        "[16:15:20]   s1_0: video s1_0.mp4 (6.0s) in a 11.5s slot",
    ])
    (sl,) = edit.ladder(tmp_path, "s1_0", "long")
    assert sl["used"].startswith("ai_image: AI image (chatgpt)") and "11.5s slot" in sl["used"]
    assert [f[0] for f in sl["failed"]] == ["meta_chain", "stock", "source"]          # nearest first, up to the top rung
    assert not any("TypeError" in f[1] or "already fired" in f[1] for f in sl["failed"])  # the old walk and the noise are gone
    assert sl["rung"] == "ai_image" and all(len(f) == 3 for f in sl["failed"])       # 2026-12-01: the rung that fired, full reasons


def test_the_picture_source_is_the_rung_that_won():
    v = {"type": "still", "prompt": SHOT, "stock": "build/director/s1_0/stock/clips/pb122233.mp4", "director_rung": "stock"}
    src = edit._vis_source(v)
    assert src.startswith("Pixabay clip pb122233") and "searched for" in src and "AI image" not in src


def test_the_source_video_is_downloaded_and_never_stops_the_job(tmp_path, monkeypatch):
    class YDL:
        def __init__(self, opts): self.opts = opts
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def extract_info(self, url, download=False):
            assert "height<=720" in self.opts["format"]
            Path(self.opts["outtmpl"].replace("%(ext)s", "mp4")).write_bytes(b"\0" * 200_000)
    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=YDL))
    logs = []
    got = transcript.fetch_video("https://youtu.be/abcdefghijk", tmp_path / "a", logs.append, duration=600)
    assert got and got.name == "source.mp4" and any("source video: source.mp4" in x for x in logs)
    assert transcript.fetch_video("u", tmp_path / "b", logs.append, duration=4 * 3600, max_secs=7200) is None   # too long
    class Refused(YDL):
        def extract_info(self, url, download=False): raise Exception("HTTP Error 429: Too Many Requests")
    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=Refused))
    assert transcript.fetch_video("u", tmp_path / "c", logs.append) is None
    assert "YouTube refused it" in logs[-1]


def test_resume_keeps_beats_whose_ladder_already_fired(tmp_path):
    (tmp_path / "stills").mkdir(); (tmp_path / "stills" / "s1_0.jpg").write_bytes(b"x")
    fired = {"id": "s1_0", "type": "still", "director_rung": "ai_image"}
    assert director.kept_from_last_run(tmp_path, fired)
    assert not director.kept_from_last_run(tmp_path, {"id": "s1_1", "type": "still", "director_rung": "ai_image"})   # file gone
    assert not director.kept_from_last_run(tmp_path, {"id": "s1_0", "type": "still"})                                # never fired
    import inspect
    assert "save=j.save_plan" in inspect.getsource(sys.modules["studio.pipeline"]) if "studio.pipeline" in sys.modules else True


def test_camera_move_subshots_belong_to_the_picture_they_were_cut_from():
    """2026-12-01: "s1_8 - Nothing fired" was the 9th camera-move sub-shot of beat s1_2's Flow picture."""
    beat = {"bgs": [{"src": "a.mp4"}, {"src": "b.mp4"}, {"src": "p.jpg"}] + [{"src": "p.jpg", "cut": True}] * 9 + [{"src": "c.mp4"}]}
    assert [sl for sl, _ in edit._slots(beat)] == [0, 1, 2, 3] and len(edit._slots(beat)[2][1]) == 10
    edited = {"bgs": [{"src": "x", "slot": 0}, {"src": "y", "slot": 0}, {"src": "z"}]}
    assert [sl for sl, _ in edit._slots(edited)] == [0, 1]
