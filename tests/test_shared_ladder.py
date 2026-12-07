"""Owner, 2026-11-29: every rung is on, Shorts and explainers share one ladder, and the drawn floor comes only after every
picture rung failed."""
import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import config, qc_repair, render, rungs, short  # noqa: E402


def test_full_ladder_is_the_default():
    assert config.DEFAULTS["ladder_v2"] is True
    for k in ("imagegen_on", "meta_chain_on", "meta_video_on", "unreal_on", "blender_on", "studio3d_on", "threejs_on",
              "hyperframes_on", "cloud_on"):
        assert config.DEFAULTS[k] is True, k


def test_picture_rungs_are_the_shared_names_before_the_drawn_floor():
    assert rungs.PICTURE_RUNGS == tuple(n for n in rungs.SHARED_RUNG_NAMES if n not in rungs.DRAWN_FLOOR and n != "stock")
    for n in ("meta_chain", "ai_image", "chatgpt_chain", "unreal", "blender", "video", "cloud", "local_i2v_own_frame", "wangp", "static_image"):
        assert n in rungs.PICTURE_RUNGS
    for n in ("motion", "card", "threejs"):
        assert n not in rungs.PICTURE_RUNGS


def test_picture_walk_tries_each_shared_rung_in_order_and_stops_at_the_first(tmp_path, monkeypatch):
    calls = []
    def make(name, ok=False):
        def fn(ctx):
            calls.append(name)
            if ok:
                p = tmp_path / f"{name}.mp4"; p.write_bytes(b"x"); return p, None, f"{name} ok"
            return None, None, f"{name} nothing"
        return fn
    reg = [(n, make(n, ok=(n == "static_image"))) for n in rungs.SHARED_RUNG_NAMES]
    monkeypatch.setattr(qc_repair, "RUNGS", reg)
    clip, name, _ = rungs.picture_walk({}, "a jet over the desert", tmp_path / "w", tmp_path, 1080, 1920, 5, lambda m: None,
                                       skip=("meta_chain", "ai_image"))
    assert name == "static_image" and clip.name == "static_image.mp4"
    assert calls == [n for n in rungs.PICTURE_RUNGS if n not in ("meta_chain", "ai_image")][:calls.index("static_image") + 1]
    assert "motion" not in calls and "card" not in calls


def test_explainer_stills_always_take_the_shared_walk():
    src = inspect.getsource(render.do_stills)
    assert "climb_explainer(" in src and "ladder_v2\") and cfg.get(\"meta_chain_on\"" not in src
    assert "if not cfg.get(\"ladder_v2\")" not in inspect.getsource(render._do_motion_inner)


def test_short_floor_runs_the_shared_picture_rungs_before_any_drawing():
    src = inspect.getsource(short._v2_rungs)
    assert src.index("picture_walk(") < src.index("studio3d.clip(") < src.index("physics.provide(")


def test_director_stock_rung_calls_fill_with_every_argument_and_gets_the_source():
    from studio import director, footage
    src = inspect.getsource(director.long_assets)
    need = [n for n, p in inspect.signature(footage.fill).parameters.items() if p.default is inspect.Parameter.empty]
    stock = inspect.getsource(director._stock)   # 2026-12-06: the search moved into _stock (the per-job stock budget)
    assert "_stock(cfg, job, work, bid, vo, visual, log, stop)" in src
    call = stock[stock.index("footage.fill("):stock.index('state_file=d / "footage.json")') + 30]
    assert "want_long_side=" in call and "state_file=" in call and len(need) == 10
    assert "fallback=True" not in call            # owner 2026-11-29: no filler clips in the explainer; the rungs below take over
    assert '"src_mp4": render._source_video(job)' in src
