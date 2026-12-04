"""Owner 2026-12-03: the b-roll time sinks of the Cybersecurity job."""
import importlib.util
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _driver():
    spec = importlib.util.spec_from_file_location("flow_batch_driver", ROOT / "scripts" / "flow_batch_driver.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


class _Clock:
    def __init__(self): self.t = 1000.0
    def time(self): return self.t


def _fake(monkeypatch, arrivals):
    """arrivals: {seconds since send: number of tiles by then}"""
    clock = _Clock(); monkeypatch.setattr(time, "time", clock.time)
    t0 = clock.t
    class Page:
        def wait_for_timeout(self, ms): clock.t += ms / 1000
    class TV:
        logs = []
        def _approve_once(self, page, ok): return True
        def _tiles(self, page):
            n = max([v for k, v in arrivals.items() if clock.t - t0 >= k] or [0])
            return [{"key": f"k{i}"} for i in range(n)]
        def log(self, m): self.logs.append(m)
    class FA:
        def _session_refusal(self, page, msg): pass
    return Page(), TV(), FA(), clock, t0


def test_flow_stops_three_minutes_after_the_last_new_picture(monkeypatch):
    page, tv, fa, clock, t0 = _fake(monkeypatch, {100: 3, 280: 7})       # 7 of 20 by 4:40, then nothing
    got = _driver()._wait_stall(fa, tv, page, set(), 20, 15, "msg", 5, 3)
    assert len(got) == 7
    assert (clock.t - t0) / 60 < 8.5                                         # not the full 15 minutes
    assert any("no new picture for 3 min" in l for l in tv.logs)


def test_flow_stops_early_when_nothing_comes(monkeypatch):
    page, tv, fa, clock, t0 = _fake(monkeypatch, {})
    assert _driver()._wait_stall(fa, tv, page, set(), 20, 15, "msg", 5, 3) == []
    assert (clock.t - t0) / 60 <= 5.4


def test_flow_returns_as_soon_as_all_are_in(monkeypatch):
    page, tv, fa, clock, t0 = _fake(monkeypatch, {60: 20})
    assert len(_driver()._wait_stall(fa, tv, page, set(), 20, 15, "msg", 5, 3)) == 20
    assert (clock.t - t0) < 120
