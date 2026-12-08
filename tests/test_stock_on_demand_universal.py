"""Owner 2026-12-07: no job searches stock up front; stock is searched only by the rung walk."""
import re
from pathlib import Path

from app.studio import config

ROOT = Path(__file__).resolve().parents[1] / "app" / "studio"


def test_default_on():
    assert config.DEFAULTS.get("stock_on_demand", True) is True
    assert config.DEFAULTS.get("short_stock_on_demand", True) is True


def test_long_broll_upfront_search_is_guarded():
    src = (ROOT / "pipeline.py").read_text(encoding="utf-8")
    i = src.index("footage.long_broll(")
    branch = src[src.rindex('elif st == "broll"', 0, i):i]
    assert 'cfg.get("stock_on_demand", True)' in branch
    # the guarded elif comes before the long_broll elif, so with the default the up-front search never runs
    assert branch.index("stock_on_demand") < branch.rindex('elif cfg.get("long_broll", True)')
