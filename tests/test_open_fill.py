"""Round 2 open-media gap fill (owner 2026-12-08): one ask per video with the owner's own sentence, licence-checked links,
the asset spliced IN BETWEEN the existing shots (the original returns), failures logged and skipped, cached."""
from pathlib import Path

from studio import open_fill as of, edit


def _tl():
    words = [[f"rocket{i}" if i % 3 == 0 else f"launch{i}", 0.5 * i, 0.5 * i + 0.4] for i in range(60)]
    img = lambda src, t, **k: dict({"type": "image", "src": src, "tag": "GENERATED · FLOW", "from": t}, **k)
    return {"w": 1920, "h": 1080, "beats": [
        {"id": "s1", "start": 0, "dur": 30.0, "words": words,
         "bgs": [img("img/a.jpg", 0.0), img("img/a.jpg", 4.0, cut=True), img("img/a.jpg", 8.0, cut=True),
                 img("img/b.jpg", 12.0), {"type": "graphic", "from": 26.0}]},
        {"id": "end", "start": 30, "dur": 4, "words": [], "bgs": [img("img/end.png", 0.0)]}]}


def test_round_two_splices_in_between_and_logs_failures(tmp_path, monkeypatch):
    pub = tmp_path / "job" / "build" / "public"; (pub / "media" / "of").mkdir(parents=True)
    got = pub / "media" / "of" / "of_x.jpg"; got.write_bytes(b"jpg")
    asked, logs = [], []
    def gemini(cfg, items, log):
        asked.append(items); return {0: ["https://commons.wikimedia.org/wiki/File:Dawn.jpg"], 1: ["https://example.com/bad"]}
    def resolve(u):
        if "bad" in u: return []
        return [{"kind": "photo", "file": "https://x/dawn.jpg", "page": u, "title": "Rocket launch pad at dawn",
                 "desc": "", "author": "NASA", "license": "pd", "license_name": "Public domain", "src": "Wikimedia Commons"}]
    monkeypatch.setattr(of, "download", lambda cfg, x, d, log, job=None, tall=False: got)
    data = _tl()
    before = edit._frames_of(dict(data, total=34.0))[0]
    n = of.fill({"open_fill_jit": True}, tmp_path / "job", data, pub, "explainer", logs.append, gemini=gemini, resolve=resolve)
    assert n == 1 and len(asked) == 1 and len(asked[0]) == 2
    assert all(it["ask"].startswith(of.ASK) and "Scene:" in it["ask"] for it in asked[0])   # the owner's own sentence, no site list
    bgs = data["beats"][0]["bgs"]
    ins = [k for k, bg in enumerate(bgs) if bg.get("open_fill")]
    assert len(ins) == 1 and bgs[ins[0]]["cut"] and "ARCHIVE" in bgs[ins[0]]["tag"] and bgs[ins[0]]["side_credit"]
    assert bgs[ins[0] + 1]["src"] == bgs[ins[0] - 1]["src"] and bgs[ins[0] + 1]["cut"]          # the original comes back
    froms = [bg["from"] for bg in bgs]; assert froms == sorted(froms)
    after = edit._frames_of(dict(data, total=34.0))[0]
    assert [x[0] for x in after] == [x[0] for x in before]                                       # editor slots unchanged
    assert any("keeps its round-1 shot" in l for l in logs)                                      # failure logged, moved on
    assert (pub.parent / "open_fill.json").is_file()
    assert "Public-domain" in of.description_block(tmp_path / "job")
    data2 = _tl()   # cached: a re-render asks nothing
    assert of.fill({}, tmp_path / "job", data2, pub, "explainer", logs.append, gemini=lambda *a: 1 / 0, resolve=resolve) == 1


def test_round_two_is_gathered_in_the_plan_and_the_build_fetches_nothing(tmp_path, monkeypatch):
    """owner 2026-12-08 ("nothing should be fetched JIT"): the ask + downloads happen in the plan, on the slots' narration;
    the build only splices in what is on disk - and with nothing gathered it asks nothing."""
    job = tmp_path / "job"; pub = job / "build" / "public"; (pub / "media" / "of").mkdir(parents=True)
    got = pub / "media" / "of" / "of_x.jpg"; got.write_bytes(b"jpg")
    asked, logs = [], []
    def gemini(cfg, items, log):
        asked.append(items); return {0: ["https://commons.wikimedia.org/wiki/File:Dawn.jpg"]}
    resolve = lambda u: [{"kind": "photo", "file": "https://x/dawn.jpg", "page": u, "title": "Rocket launch pad at dawn",
                          "desc": "", "author": "NASA", "license": "pd", "license_name": "Public domain", "src": "Wikimedia Commons"}]
    monkeypatch.setattr(of, "download", lambda cfg, x, d, log, job=None, tall=False: got)
    line = " ".join(w[0] for w in _tl()["beats"][0]["words"][:24])
    assert of.prefetch({}, job, [("s1_0", line), ("s1_1", "too short")], "explainer", logs.append, gemini=gemini, resolve=resolve) == 1
    assert len(asked) == 1 and len(asked[0]) == 1                       # one message, only lines long enough
    assert of.prefetch({}, job, [("s1_0", line)], "explainer", logs.append, gemini=lambda *a: 1 / 0) == 1   # kept, not asked again
    data = _tl()
    assert of.fill({}, job, data, pub, "explainer", logs.append, gemini=lambda *a: 1 / 0, resolve=lambda u: 1 / 0) == 1
    assert any(bg.get("open_fill") for bg in data["beats"][0]["bgs"])
    empty = tmp_path / "other"; (empty / "build" / "public").mkdir(parents=True)
    assert of.fill({}, empty, _tl(), empty / "build" / "public", "explainer", logs.append, gemini=lambda *a: 1 / 0) == 0
    assert any("no fetching at render time" in l for l in logs)


def test_round_two_off_and_never_raises(tmp_path):
    assert of.fill({"open_fill_on": False}, tmp_path, _tl(), tmp_path, "explainer", print) == 0
    assert of.fill({}, tmp_path, None, tmp_path, "explainer", print) == 0


def test_dvids_page_comes_from_the_api_only(monkeypatch):
    """Owner 2026-12-08 ("for dvids use the API"): no request to dvidshub.net; a copyright note in the record = not used."""
    import requests
    from studio import dvids
    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("website fetched")))
    rec = {"title": "Launch", "url": "https://www.dvidshub.net/image/1/x", "unit_name": "SLD 45", "credit": [{"rank": "SrA", "name": "A B"}],
           "image": "https://x/1.jpg", "dimensions": {"width": "3000", "height": "2000"}, "description": "A launch."}
    monkeypatch.setattr(dvids, "api_asset", lambda d, timeout=30: rec)
    d = dvids.page("https://www.dvidshub.net/image/1/x")
    assert d["pd"] and d["w"] == 3000 and "Photo by SrA A B, SLD 45" in d["credit"]
    rec["description"] = "A launch. (c) 2025 Acme, used with permission."
    assert dvids.page("https://www.dvidshub.net/image/1/x")["pd"] is False
