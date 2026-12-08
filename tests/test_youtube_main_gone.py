from studio import youtube_main as ym


def test_a_deleted_last_drop_is_dropped_again(monkeypatch):
    last = {"n": 2, "short": {"video_id": "Xq"}}
    monkeypatch.setattr(ym, "_http", lambda cfg, path, **k: [{"video_id": "Xq", "deleted": True}])
    assert ym._gone({}, "ch", "job", last, lambda *_: None) is True
    monkeypatch.setattr(ym, "_http", lambda cfg, path, **k: [{"video_id": "Xq", "deleted": False}])
    assert ym._gone({}, "ch", "job", last, lambda *_: None) is False


def test_a_short_only_drop_links_to_its_sibling_explainer(tmp_path, monkeypatch):
    """Owner 2026-12-08: a Short from its own job gets the same source's newest live explainer as its Related video."""
    import json
    jobs = tmp_path / "jobs"
    for name, url, led in [("short_job", "https://youtu.be/AAAAAAAAAAA", {"drops": [{"n": 1, "at": ym.SIBLING_LINK_FROM + 5,
                                                                           "short": {"video_id": "S1", "metadata": {"x": 1}}}]}),
                           ("long_job", "https://youtu.be/AAAAAAAAAAA", {"drops": [{"n": 1, "at": 1, "long": {"video_id": "L_old"}},
                                                                          {"n": 2, "at": 2, "long": {"video_id": "L_new", "url": "u"}}]})]:
        (jobs / name / "output").mkdir(parents=True)
        (jobs / name / "state.json").write_text(json.dumps({"url": url}))
        (jobs / name / "output" / "youtube_main.json").write_text(json.dumps(led))
    monkeypatch.setattr(ym, "_http", lambda cfg, path, **k: [{"video_id": "L_new"}, {"video_id": "L_old", "deleted": True}])
    linked = []
    monkeypatch.setattr(ym, "_link_only", lambda cfg, mine, say: linked.append(mine["long"]["video_id"]) or True)
    monkeypatch.setattr(ym, "_over_shorts_limit", lambda *a, **k: 0)
    last = json.loads((jobs / "short_job" / "output" / "youtube_main.json").read_text())["drops"][-1]
    assert ym._relink({}, jobs / "short_job", "short_job", "ch", last, lambda *_: None) is True
    assert linked == ["L_new"]
    last["at"] = ym.SIBLING_LINK_FROM - 10; linked.clear()   # an older Short-only drop (India) is left as it is
    ym._relink({}, jobs / "short_job", "short_job", "ch", last, lambda *_: None)
    assert linked == []
