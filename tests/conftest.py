"""Tests never render real Atlas / STAGE clips (2026-12-07: the guard's Atlas passes rendered plates on the GPU during
test runs). A test that wants a render stubs stage_rung itself; its monkeypatch wins over this one."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))


@pytest.fixture(autouse=True)
def _no_real_atlas(monkeypatch, request):
    try:
        from studio import stage_rung, legal_gate
    except Exception:
        yield; return
    for name in ("render_plate", "render_pattern"):
        if hasattr(stage_rung, name):
            monkeypatch.setattr(stage_rung, name, lambda *a, **k: None)
    # the guard's camera pass (legal_gate._framed) renders on the CPU; only tests about it do so for real
    if not any(w in request.node.name for w in ("atlas_stills", "gentle_moves", "rigid_render")):
        monkeypatch.setattr(legal_gate, "_framed", lambda *a, **k: (lambda cb, *x, **y: cb))
    yield
