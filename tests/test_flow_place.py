"""2026-12-01: Flow pictures with no scene-number titles are placed by what they show, only when 2 of 3 answers agree."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import flow_batch, llm


def _run(tmp_path, monkeypatch, answers):
    for i in range(3): (tmp_path / f"extra_{i:02d}.jpg").write_bytes(b"j")
    monkeypatch.setattr(llm, "vision", lambda cfg, p, t: {"extra_00.jpg": "a man by a plant", "extra_01.jpg": "a server hall",
                                                           "extra_02.jpg": "a table of papers"}[Path(p).name])
    it = iter(answers)
    class Fake:
        def __init__(self, *a): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def chat_json(self, *a, **k): return next(it)
    monkeypatch.setattr(llm, "LLM", Fake)
    beats = [{"id": i, "prompt": p, "narration": ""} for i, p in (("a", "a man"), ("b", "servers"), ("c", "papers"))]
    return flow_batch.place({}, beats, [{"file": f"extra_{i:02d}.jpg"} for i in range(3)], tmp_path, lambda m: None)


def test_two_of_three_agree(tmp_path, monkeypatch):
    out = _run(tmp_path, monkeypatch, [{"a": "P0", "b": "P1", "c": "P2"}, {"a": "P0", "b": "P2", "c": "P1"}, {"a": "P0", "b": "P1"}])
    assert out == {"a": "extra_00.jpg", "b": "extra_01.jpg"}   # c: P2, P1, - -> no two agree, left out


def test_a_picture_is_never_given_twice(tmp_path, monkeypatch):
    out = _run(tmp_path, monkeypatch, [{"a": "P0", "b": "P0"}, {"a": "P0", "b": "P0"}, {"b": "P0"}])
    assert list(out.values()).count("extra_00.jpg") == 1
