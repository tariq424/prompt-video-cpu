"""Several beats spliced in one pass (apply_many / _splice_many) and the editor's apply queue (owner 2026-12-04)."""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from studio import edit, camera_moves  # noqa: E402


def test_overlapping_ranges_are_refused(tmp_path):
    try:
        edit._splice_many(tmp_path, "explainer", tmp_path / "x.mp4", [(0, 30, "a", None), (20, 40, "b", None)], print)
        assert False, "overlap accepted"
    except ValueError as e:
        assert "overlap" in str(e)


def test_applies_sent_while_busy_are_queued_and_go_in_together(tmp_path, monkeypatch):
    job = tmp_path / "job"; job.mkdir()
    calls, gate = [], threading.Event()
    monkeypatch.setattr(edit, "_iv", lambda j: False)
    def fake_apply(j, bid, cids, fit, cfg, log):
        gate.wait(5); calls.append(("one", bid))
    def fake_batch(j, items, cfg, log):
        calls.append(("batch", sorted(b for b, _, _ in items)))
    monkeypatch.setattr(edit, "apply", fake_apply)
    monkeypatch.setattr(edit, "apply_batch", fake_batch)
    import studio.gpu_lock as G, studio.editor_session as S
    from contextlib import nullcontext
    monkeypatch.setattr(G, "holder", lambda **k: nullcontext())
    monkeypatch.setattr(S, "apply_started", lambda j: None); monkeypatch.setattr(S, "apply_finished", lambda j: None)
    log = []
    assert edit.start_apply(job, "s1_0", ["c1"], "auto", {}, log.append) == ""
    assert edit.start_apply(job, "s2_0", ["c2"], "auto", {}, log.append) == ""   # queued, not refused
    assert edit.start_apply(job, "s3_0", ["c3"], "auto", {}, log.append) == ""
    assert "queued" in edit.status(job)
    gate.set()
    for _ in range(100):
        if len(calls) == 2 and not edit.status(job): break
        threading.Event().wait(0.05)
    assert calls == [("one", "s1_0"), ("batch", ["s2_0", "s3_0"])]
    assert any("queued" in m for m in log)


def test_a_failed_camera_move_is_remembered_not_retried(tmp_path):
    target = tmp_path / "framed" / "abc.mp4"
    assert not camera_moves._failed(target).exists()
    camera_moves._mark_failed(target, "Atlas could not render it")
    assert camera_moves._failed(target).exists() and camera_moves._failed(target).name == "abc.failed"
