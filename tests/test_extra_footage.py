"""Wikimedia Commons video (on) and DVIDS (wired, off until its key) as stock sources (owner 2026-12-04)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from studio import extra_footage as x, footage  # noqa: E402

M = lambda **kw: {k: {"value": v} for k, v in kw.items()}


def page(title, w, h, dur, lic, short, artist="Jane Doe", derivs=(240, 480, 1080), idx=1):
    return {"index": idx, "title": f"File:{title}.webm",
            "imageinfo": [{"width": w, "height": h, "duration": dur, "url": f"https://upload.wikimedia.org/x/{title}.webm?utm_source=a",
                           "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{title}.webm",
                           "extmetadata": M(License=lic, LicenseShortName=short, Artist=f"<a href='#'>{artist}</a>", ObjectName=title,
                                            ImageDescription="<p>Real footage</p>")}],
            "videoinfo": [{"derivatives": [{"src": f"https://upload.wikimedia.org/t/{title}.webm.{d}p.vp9.webm", "height": d} for d in derivs]}]}


def fake(monkeypatch, pages):
    monkeypatch.setattr(x, "_get", lambda *a, **k: {"query": {"pages": {str(i): p for i, p in enumerate(pages)}}})


def test_licences():
    assert x.commons_licence(M(License="pd", LicenseShortName="Public domain")) == ("pd", "Public domain")
    assert x.commons_licence(M(License="cc0", LicenseShortName="CC0")) == ("cc0", "CC0")
    assert x.commons_licence(M(License="cc-by-sa-4.0", LicenseShortName="CC BY-SA 4.0")) == ("by-sa", "CC BY-SA 4.0")
    assert x.commons_licence(M(License="cc-by-3.0", LicenseShortName="CC BY 3.0")) == ("by", "CC BY 3.0")
    for bad in (M(License="cc-by-nc-4.0", LicenseShortName="CC BY-NC 4.0"), M(License="cc-by-nd-2.0", LicenseShortName="CC BY-ND"),
                M(License="", LicenseShortName=""), M(License="fal", LicenseShortName="Free Art")):
        assert x.commons_licence(bad) is None


def test_commons_candidates_carry_credits_and_skip_unusable(monkeypatch):
    fake(monkeypatch, [page("Volcano", 3840, 2160, 24, "cc-by-sa-4.0", "CC BY-SA 4.0", "Giles L"),
                       page("Bridge", 640, 480, 150, "pd", "Public domain", derivs=(240, 480), idx=2),
                       page("NC clip", 1920, 1080, 30, "cc-by-nc-4.0", "CC BY-NC 4.0", idx=3),
                       page("Vertical", 1080, 1920, 30, "pd", "Public domain", idx=4),
                       page("Too short", 1920, 1080, 2, "pd", "Public domain", idx=5),
                       page("Tiny", 320, 240, 30, "pd", "Public domain", idx=6)])
    c = x.commons("volcano eruption", "landscape", lambda m: None)
    assert [k["desc"].split(".")[0] for k in c] == ["Volcano", "Bridge"]
    v, b = c
    assert v["file"].endswith(".1080p.vp9.webm") and v["preview"].endswith(".240p.vp9.webm")   # 4K original -> its 1080p transcode
    assert b["file"].endswith(".480p.vp9.webm") and "utm_" not in b["file"]
    assert v["license"] == "by-sa" and v["credit"].startswith('Video: "Volcano" by Giles L, CC BY-SA 4.0 (modified: cropped, reframed), via Wikimedia Commons - https://')
    assert v["clip_credit"] == "Clip: Giles L · Wikimedia Commons · CC BY-SA 4.0 · modified"


def test_commons_never_for_a_short():
    assert x.commons("volcano", "portrait", lambda m: None) == []


def test_dvids_is_off_by_default_even_with_a_key(monkeypatch):
    monkeypatch.setattr(footage.config, "load", lambda: {})
    monkeypatch.setattr(footage, "_keys", lambda: {"DVIDS_API_KEY": "k"})
    assert footage._extra_sources() == {"commons": True, "dvids": None}
    monkeypatch.setattr(footage.config, "load", lambda: {"dvids_on": True})
    assert footage._extra_sources()["dvids"] == "k"
    monkeypatch.setattr(footage, "_keys", lambda: {})
    assert footage._extra_sources()["dvids"] is None   # switched on but no key: still nothing
    assert x.dvids("tank", "landscape", lambda m: None, key=None) == []


def test_dvids_candidates(monkeypatch):
    answers = {"/search": {"results": [{"id": "video:123", "title": "Flood rescue"}]},
               "/asset": {"results": {"title": "Flood rescue", "credit": "1st Battalion", "url": "https://www.dvidshub.net/video/123",
                                      "duration": 40, "files": [{"src": "https://d/123_1080.mp4", "width": 1920, "height": 1080},
                                                                {"src": "https://d/123_360.mp4", "width": 640, "height": 360}]}}}
    monkeypatch.setattr(x, "_get", lambda url, *a, **k: answers["/" + url.rsplit("/", 1)[1]])
    c = x.dvids("flood rescue", "landscape", lambda m: None, key="k")
    assert len(c) == 1 and c[0]["file"].endswith("_1080.mp4") and c[0]["preview"].endswith("_360.mp4")
    assert c[0]["clip_credit"] == "Clip: 1st Battalion · DVIDS" and "public domain" in c[0]["credit"]


def test_search_slot_adds_commons_for_long_videos_only(monkeypatch):
    monkeypatch.setattr(footage, "pexels", lambda *a: [])
    monkeypatch.setattr(footage, "pixabay", lambda *a: [])
    monkeypatch.setattr(footage, "_extra_sources", lambda: {"commons": True, "dvids": None})
    import studio.archive as ar
    monkeypatch.setattr(ar, "videos", lambda *a, **k: [])
    monkeypatch.setattr(x, "commons", lambda q, orient, log, w: [{"id": "wc1", "src": "Wikimedia Commons"}])
    got = footage.search_slot(["lava flow"], "landscape", "Lava poured down the slope.", lambda m: None, 1920, {})
    assert [c["id"] for c in got] == ["wc1"]
    assert footage.search_slot(["lava flow"], "portrait", "Lava poured down.", lambda m: None, 2560, {}) == []


def test_credits_follow_the_clip_to_the_visual_and_the_screen(tmp_path):
    v = {"id": "s1_0", "credit": "stale", "clip_credit": "stale"}
    footage.apply_credit(v, {"credit": "Video: X by Y, CC BY 4.0", "clip_credit": "Clip: Y · Wikimedia Commons · CC BY 4.0"})
    assert v["credit"].startswith("Video: X") and v["clip_credit"].startswith("Clip: Y")
    footage.apply_credit(v, {"id": "pexels"})   # a Pexels clip needs no credit: the old one is not left behind
    assert "credit" not in v and "clip_credit" not in v
    from studio import explainer
    bg = {}
    explainer._credit_source(tmp_path, {"stock": "x.mp4", "clip_credit": "Clip: Y · Wikimedia Commons · CC BY 4.0"}, bg)
    assert bg["side_credit"] == "Clip: Y · Wikimedia Commons · CC BY 4.0"
