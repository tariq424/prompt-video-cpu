"""Owner 2026-12-06: 'all rungs should be prechecked before pipeline starts ... I would rather you fail and stop and try to
fix that and resume.' The Weinstein job started with the Flow batch not signed in and 40 beats fell to stock silently."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from studio import precheck  # noqa: E402


def _cfg(tmp):
    return {"jobs_dir": str(tmp / "jobs"), "deepseek_api_key": "x", "script_provider": "deepseek", "precheck_min_free_gb": 0}


def test_a_signed_out_rung_fails_opens_its_login_and_writes_the_table(tmp_path, monkeypatch):
    seen, opened = [], []
    monkeypatch.setattr(precheck, "_signin", lambda cfg, site, fresh: seen.append(site) or
                        (("signed_in", "ok") if site != "grok" else ("login_wall", "accounts.x.ai")))
    monkeypatch.setattr(precheck, "open_login", lambda cfg, site, log: opened.append(site))
    monkeypatch.setattr(precheck.time, "sleep", lambda s: None)
    bad = precheck.run(_cfg(tmp_path), tmp_path / "job", lambda *_: None)
    assert [r["rung"] for r in bad if r.get("site")] == ["grok"] and opened == ["grok"]
    assert seen.count("grok") == 2                      # retried once before failing
    assert "flow" in seen and (tmp_path / "job" / "build" / "precheck.json").is_file()


def test_rungs_that_are_off_are_not_checked(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(precheck, "_signin", lambda cfg, site, fresh: (seen.append(site) or ("signed_in", "ok")))
    cfg = {**_cfg(tmp_path), "flow_batch_on": False, "grok_video_on": False, "grok_rung_on": False, "meta_video_on": False, "meta_chain_on": False}
    precheck.checks(cfg, lambda *_: None)
    assert seen == []


def test_a_rung_that_switched_itself_off_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(precheck, "_signin", lambda cfg, site, fresh: ("signed_in", "ok"))
    (tmp_path / "flow_batch_off.json").write_text('{"why": "rate limited"}', encoding="utf-8")
    rows = precheck.checks(_cfg(tmp_path), lambda *_: None)
    fb = [r for r in rows if r["rung"] == "flow_batch"]
    assert len(fb) == 1 and fb[0]["state"] == "failed" and "rate limited" in fb[0]["why"]


def test_pipeline_runs_the_precheck_before_the_first_stage():
    src = (ROOT / "app" / "studio" / "pipeline.py").read_text(encoding="utf-8")
    assert src.index("precheck.run(") < src.index("for st in stages_for(mode):")
