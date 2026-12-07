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
    """arrivals: {seconds since send: number of tiles by then}. -> (driver, page, logs, clock, t0)"""
    clock = _Clock(); monkeypatch.setattr(time, "time", clock.time)
    t0 = clock.t; logs = []
    d = _driver()
    class Page:
        def wait_for_timeout(self, ms): clock.t += ms / 1000
    def tiles(page):
        n = max([v for k, v in arrivals.items() if clock.t - t0 >= k] or [0])
        return [{"key": f"k{i}"} for i in range(n)]
    monkeypatch.setattr(d.fw, "tiles", tiles)
    monkeypatch.setattr(d.fw, "check_session", lambda page, msg: None)
    monkeypatch.setattr(d.fw, "approve", lambda page: True)
    monkeypatch.setattr(d, "log", logs.append)
    return d, Page(), logs, clock, t0


def test_flow_stops_three_minutes_after_the_last_new_picture(monkeypatch):
    d, page, logs, clock, t0 = _fake(monkeypatch, {100: 3, 280: 7})       # 7 of 20 by 4:40, then nothing
    got = d._wait_stall(page, set(), 20, 15, "msg", 5, 3)
    assert len(got) == 7
    assert (clock.t - t0) / 60 < 8.5                                         # not the full 15 minutes
    assert any("no new item for 3 min" in l for l in logs)


def test_flow_stops_early_when_nothing_comes(monkeypatch):
    d, page, logs, clock, t0 = _fake(monkeypatch, {})
    assert d._wait_stall(page, set(), 20, 15, "msg", 5, 3) == []
    assert (clock.t - t0) / 60 <= 5.4


def test_flow_returns_as_soon_as_all_are_in(monkeypatch):
    d, page, logs, clock, t0 = _fake(monkeypatch, {60: 20})
    assert len(d._wait_stall(page, set(), 20, 15, "msg", 5, 3)) == 20
    assert (clock.t - t0) < 120


def test_no_cpu_warp_anywhere_by_default():
    """Owner 2026-12-03: static or real 3D; warped paper is banned."""
    from studio import config, camera_moves
    # owner 2026-12-04: real 3D (Atlas depth-mesh) moves by default; "static" still means none; the CPU warp is never used
    assert config.DEFAULTS["camera_moves"] == "static" and not config.DEFAULTS.get("cpu_parallax", False)
    assert camera_moves.mode({}) == "framed" and camera_moves.mode({"camera_moves": "static"}) == "legacy"
    src = (ROOT / "remotion" / "src" / "Background.tsx").read_text(encoding="utf-8")
    assert 'objectFit: "contain"' in src and "const stillMove = false" in src and "blur(38px)" in src
