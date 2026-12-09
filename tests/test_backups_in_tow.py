"""Owner 2026-12-05: "have assets and backups in tow" - every beat's backup (a still of the source) is on disk right after the
roadmap, before the walk; a beat that has spent its budget failing rungs takes it straight away."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import media, roadmap  # noqa: E402


def _job(tmp_path):
    job = tmp_path / "job"; (job / "src").mkdir(parents=True); (job / "build").mkdir()
    media.ff("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30", "-t", 20, "-c:v", "libx264", "-pix_fmt", "yuv420p",
             job / "src" / "source_video.mp4")
    (job / "src" / "meta.json").write_text(json.dumps({"channel": "Some Channel"}), encoding="utf-8")
    plan = {"sections": [{"id": "s0", "visuals": [{"id": "s0_0", "director": {"vo": "first line"}},
                                                  {"id": "s0_1", "director": {"vo": "second line"}}]}]}
    rm = {"beats": [{"id": "s0_0", "vo": "first line", "chain": ["flow_batch", "snapshot", "card"], "first": "flow_batch"},
                    {"id": "s0_1", "vo": "second line", "chain": ["flow_batch", "snapshot", "card"], "first": "flow_batch"}]}
    return job, plan, rm


def test_every_beat_has_its_backup_on_disk_before_the_walk(tmp_path):
    job, plan, rm = _job(tmp_path)
    n = roadmap.prefetch_backups({}, job, rm, plan, log=lambda m: None)
    assert n == 2
    for b in rm["beats"]:
        bk = roadmap.backup(rm, b["id"])
        assert bk["rung"] == "snapshot" and (job / bk["file"]).is_file() and bk["credit"] == "Some Channel"
    saved = json.loads((job / "build" / "roadmap.json").read_text(encoding="utf-8"))
    assert all(b.get("backup") for b in saved["beats"])


def test_no_source_video_means_no_backup_and_no_error(tmp_path):
    job, plan, rm = _job(tmp_path)
    (job / "src" / "source_video.mp4").unlink()
    assert roadmap.prefetch_backups({}, job, rm, plan, log=lambda m: None) == 0
    assert roadmap.backup(rm, "s0_0") is None


def test_the_director_wires_the_backup_and_the_budget():
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "director.py").read_text(encoding="utf-8")
    assert "roadmap.prefetch_backups(cfg, job, rm, plan, log)" in src
    assert "budgeted(bid, attempt)" in src and "budgeted(bid, limited(second))" in src and "roadmap.budgeted(rm, bid" in src
    assert 'bk = roadmap.backup(rm, bid) if rm else None' in src


def test_a_beat_over_its_budget_goes_straight_to_its_backup():
    rm = {"beats": [{"id": "b", "backup": {"rung": "snapshot", "file": "x.jpg", "t": 1.0, "credit": "c"}},
                    {"id": "nb"}]}
    now = [0.0]; tried = []
    def slow(name):   # every rung fails after 5 "minutes"
        tried.append(name); now[0] += 300; return ("fired", "ok", {}) if name == "snapshot" else ("failed", "no", None)
    spent = {}
    run = roadmap.budgeted(rm, "b", slow, spent, 8 * 60, clock=lambda: now[0])
    got = [run(n)[0] for n in ("flow_batch", "stock", "cloud", "static_image", "snapshot", "card")]
    assert tried == ["flow_batch", "stock", "snapshot", "card"]       # 10 min spent: cloud and static_image skipped
    assert got[2] == got[3] == "skipped" and got[4] == "fired"
    # a beat with no backup is never cut short
    run2 = roadmap.budgeted(rm, "nb", slow, spent, 8 * 60, clock=lambda: now[0]); tried.clear()
    for n in ("flow_batch", "stock", "cloud"): run2(n)
    assert tried == ["flow_batch", "stock", "cloud"]


def test_shorts_get_backups_before_the_walk_and_try_them_before_the_card(tmp_path):
    job, plan, rm = _job(tmp_path)
    sd = job / "short"
    got = roadmap.source_stills({}, job, [("b0", {"id": "b0"}, "first line", 0.25, sd / "director" / "b0" / "backup_snapshot.jpg"),
                                          ("b1", {"id": "b1"}, "second line", 0.75, sd / "director" / "b1" / "backup_snapshot.jpg")])
    assert set(got) == {"b0", "b1"} and all((job / v["file"]).is_file() for v in got.values())
    assert got["b0"]["t"] != got["b1"]["t"]   # each beat its own moment
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "director.py").read_text(encoding="utf-8")
    body = src[src.index("def short_fallback("):src.index("def _long_assets_of(")]
    assert "roadmap.source_stills(" in body and 'names.insert(names.index("card")' in body
    assert "roadmap.budgeted(rmb, bid, recorded, spent, budget_s)" in body and 'if name == "snapshot":' in body
