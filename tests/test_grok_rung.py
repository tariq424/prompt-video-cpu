"""Owner 2026-11-29: Grok (grok.com Imagine, the owner's account in its own signed-in Chrome profile, like meta.ai) is a free
picture service in the image rung and a free video service between Meta and Flow. No API, nothing billed per picture."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import config, imagegen, media, mediaroutes, qc_repair  # noqa: E402
from studio.routelib import routes  # noqa: E402


def test_grok_routes_are_registered_with_sign_in_checks():
    ids = {r["id"]: r for r in routes.ROUTES}
    assert ids["r15"]["fn"] is routes.r15_grok_image and ids["r16"]["fn"] is routes.r16_grok_video
    assert routes.HOME_URLS["grok"] == "https://grok.com/imagine"
    assert "accounts.x.ai" in routes.WALL_URL_MARKERS["grok"] and routes.POSITIVE_SIGNALS["grok"]
    login = (Path(__file__).resolve().parents[1] / "scripts" / "media-login.ps1").read_text(encoding="utf-8")
    assert "'grok'" in login and "grok.com/imagine" in login


def test_grok_is_a_picture_service_after_chatgpt():
    assert "grok" in imagegen.PROVIDERS
    order = config.DEFAULTS["imagegen_providers"] if hasattr(config, "DEFAULTS") else None
    order = order or next(v for k, v in vars(config).items() if isinstance(v, dict) and "imagegen_providers" in v)["imagegen_providers"]
    assert order.index("grok") > order.index("chatgpt")   # Flow's 0-credit stills (r14) now sit between them


def _clip(p):
    media.ff("-f", "lavfi", "-i", "color=c=0x204060:s=320x180:r=30:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", p)


def test_video_rung_tries_grok_after_meta_and_before_flow(tmp_path, monkeypatch):
    calls = []
    def run(cfg, route, desc, aspect, out, log, image=None, timeout=None):
        calls.append(route)
        if route == "r16":
            _clip(out); return {"output": Path(out), "note": ""}
        return None
    monkeypatch.setattr(mediaroutes, "run", run)
    monkeypatch.setattr(mediaroutes, "available", lambda cfg, route=None: True)
    import studio.flow as flow
    monkeypatch.setattr(flow, "visual_prompt", lambda cfg, sec, log: "a 737 on final approach over the desert")
    clip, tag, rung = mediaroutes.video_rung({"video_seed_required": False, "flow_on": True}, tmp_path, {"id": "s1", "vo": "x"}, "s1", lambda m: None)
    assert calls == ["r7", "r16"] and rung == "grok video" and tag == "GENERATED · GROK" and media.ok(clip)


def test_grok_video_is_capped_per_video(tmp_path, monkeypatch):
    d = tmp_path / "flow"; d.mkdir()
    for i in range(2): _clip(d / f"b{i}_grok.mp4")
    calls = []
    monkeypatch.setattr(mediaroutes, "run", lambda cfg, route, *a, **k: calls.append(route))
    monkeypatch.setattr(mediaroutes, "available", lambda cfg, route=None: True)
    import studio.flow as flow
    monkeypatch.setattr(flow, "visual_prompt", lambda cfg, sec, log: "p")
    mediaroutes.video_rung({"video_seed_required": False, "grok_video_max_per_video": 2, "flow_on": False, "meta_video_on": False}, tmp_path,
                           {"id": "s9", "vo": "x"}, "s9", lambda m: None)
    assert "r16" not in calls


def test_grok_clips_are_labelled_grok():
    import inspect
    assert '"grok video": "Grok video"' in inspect.getsource(qc_repair._rung_video)
