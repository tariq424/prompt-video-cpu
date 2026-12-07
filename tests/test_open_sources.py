"""Owner 2026-12-07: open sources gathered in the PLANNER (Gemini, else DeepSeek, links -> licence checked at the source) and
handed to the existing rungs first; the rungs fire exactly as before."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from studio import open_sources as o  # noqa: E402


def test_links_parse_from_a_json_block_or_numbered_lines_and_google_wrappers_unwrap():
    t = 'x ```json\n{"results": [{"n": 1, "links": ["https://images.nasa.gov/details/a"]}, {"n": 2, "links": []}]}\n```'
    assert o.parse_links(t, 2) == {0: ["https://images.nasa.gov/details/a"], 1: []}
    t2 = "1. NASA: https://svs.gsfc.nasa.gov/31250\n2. Carter https://commons.wikimedia.org/wiki/Category:Camp_David_Accords."
    assert o.parse_links(t2, 2)[1] == ["https://commons.wikimedia.org/wiki/Category:Camp_David_Accords"]
    assert o.unwrap("https://www.google.com/search?q=https://catalog.archives.gov/search%3Fq%3DJimmy") == \
        "https://catalog.archives.gov/search?q=Jimmy"


def test_only_federal_agency_hosts_count_as_public_domain():
    assert o._federal("https://svs.gsfc.nasa.gov/x") and o._federal("https://www.dvidshub.net/image/1")
    assert not o._federal("https://www.ca.gov/x") and not o._federal("https://nasa.gov.evil.com/x")


def test_a_persons_media_must_name_them():
    a = {"ask": "Carter at Camp David", "generic": "Jimmy Carter in the White House", "person": "Jimmy Carter"}
    assert o.matches({"title": "Begin, Carter and Sadat at Camp David", "desc": ""}, a)
    assert not o.matches({"title": "Camp David aerial view", "desc": ""}, a)
    assert o.matches({"title": "Indian Air Force medic, Cope India", "desc": ""},
                     {"ask": "Indian Air Force officer Cope India", "generic": "", "person": ""})


def test_planned_media_reach_the_stock_and_photo_rungs_as_their_own_candidates(tmp_path):
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "open_sources.json").write_text(json.dumps({"s1_2": [
        {"kind": "video", "file": "https://svs.gsfc.nasa.gov/a/landing-1080p.mp4", "page": "https://svs.gsfc.nasa.gov/31250",
         "title": "Perseverance landing", "author": "NASA", "license": "pd", "license_name": "Public domain (US federal work)",
         "src": "svs.gsfc.nasa.gov", "w": 1920, "h": 1080, "dur": 60, "desc": "", "ask": "Perseverance landing"},
        {"kind": "photo", "file": "https://upload.wikimedia.org/x.jpg", "page": "p", "title": "Jimmy Carter portrait",
         "author": "White House", "license": "pd", "license_name": "Public domain", "src": "Wikimedia Commons", "desc": "",
         "person": "Jimmy Carter"},
        {"kind": "video", "file": "https://www.youtube.com/watch?v=x", "page": "p", "title": "Carter arrival", "author": "Library",
         "license": "by", "license_name": "CC BY 3.0", "src": "YouTube (CC BY)", "desc": ""}]}), encoding="utf-8")
    st = o.stock_candidates(tmp_path, "s1_2")
    assert len(st) == 1 and st[0]["file"].endswith("1080p.mp4") and "Public domain" in st[0]["credit"]   # YouTube: no local copy yet
    ph = o.photo_candidates(tmp_path, "Jimmy Carter")
    assert len(ph) == 1 and ph[0]["license"] == "pdm"
    assert o.photo_candidates(tmp_path, "Gerald Ford") == []


def test_the_planner_not_a_rung_gathers_them():
    d = (ROOT / "app" / "studio" / "director.py").read_text(encoding="utf-8")
    s = (ROOT / "app" / "studio" / "short.py").read_text(encoding="utf-8")
    r = (ROOT / "app" / "studio" / "rungs.py").read_text(encoding="utf-8")
    assert "open_sources.collect(" in d and "open_sources.collect(" in s and "open_sources" not in r
