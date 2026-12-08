from studio import youtube_main as ym


def test_a_deleted_last_drop_is_dropped_again(monkeypatch):
    last = {"n": 2, "short": {"video_id": "Xq"}}
    monkeypatch.setattr(ym, "_http", lambda cfg, path, **k: [{"video_id": "Xq", "deleted": True}])
    assert ym._gone({}, "ch", "job", last, lambda *_: None) is True
    monkeypatch.setattr(ym, "_http", lambda cfg, path, **k: [{"video_id": "Xq", "deleted": False}])
    assert ym._gone({}, "ch", "job", last, lambda *_: None) is False
