"""Owner 2026-11-29: when YouTube refuses the caption file (HTTP 429 on captions), the job does not stop: the audio is
downloaded and transcribed on this PC instead, and caption files are not asked for again during the cooldown."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import transcript  # noqa: E402

INFO = {"id": "abcdefghijk", "title": "FZ1073", "channel": "c", "uploader": "u", "upload_date": "20261129", "duration": 600,
        "webpage_url": "https://www.youtube.com/watch?v=abcdefghijk", "description": "",
        "subtitles": {"en": [{"ext": "json3", "url": "https://example.invalid/timedtext"}]}}


class FakeYDL:
    def __init__(self, opts): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=False): return INFO


@pytest.fixture
def fake(monkeypatch):
    import types
    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=FakeYDL))
    calls = {"caption": 0, "whisper": 0}
    def refused(url, log):
        calls["caption"] += 1
        raise RuntimeError(transcript.BLOCKED.format(why="HTTP 429 on captions"))
    def whisper(url, outdir, log):
        calls["whisper"] += 1
        return "word " * 400
    monkeypatch.setattr(transcript, "_fetch_caption", refused)
    monkeypatch.setattr(transcript, "_whisper", whisper)
    return calls


def test_a_refused_caption_file_falls_back_to_local_transcription(tmp_path, fake):
    logs = []
    meta, text = transcript.fetch(INFO["webpage_url"], tmp_path, logs.append)
    assert len(text.split()) == 400 and fake == {"caption": 1, "whisper": 1}
    assert meta["captions_blocked"] is True                      # the caller starts the caption cooldown
    assert any("making the transcript here from the audio" in m for m in logs)
    assert (tmp_path / "transcript.txt").exists()


def test_during_the_cooldown_no_caption_file_is_asked_for(tmp_path, fake):
    meta, text = transcript.fetch(INFO["webpage_url"], tmp_path, lambda m: None, captions=False)
    assert fake == {"caption": 0, "whisper": 1}
    assert "captions_blocked" not in meta and len(text.split()) == 400


def test_a_refused_video_still_stops(tmp_path, monkeypatch):
    import types
    class Refused(FakeYDL):
        def extract_info(self, url, download=False): raise Exception("HTTP Error 429: Too Many Requests")
    monkeypatch.setitem(sys.modules, "yt_dlp", types.SimpleNamespace(YoutubeDL=Refused))
    with pytest.raises(RuntimeError, match="blocking or rate-limiting"):
        transcript.fetch(INFO["webpage_url"], tmp_path, lambda m: None)
