"""Owner, 2026-11-29: a job never shows a bare URL as its title, even when it fails before the transcript."""
import sys, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import pipeline  # noqa: E402


def test_provisional_title_is_never_a_url():
    p = pipeline.provisional_title
    assert p("https://youtu.be/AY3CfiPivQU?si=_P0I8v7cv9tow4sv") == "YouTube video AY3CfiPivQU"
    assert p("https://www.youtube.com/watch?v=xcQ7MhOMLrg&t=3") == "YouTube video xcQ7MhOMLrg"
    assert p("https://www.youtube.com/shorts/abcdefghijk") == "YouTube video abcdefghijk"
    assert p("https://example.com/clip") == "Video from example.com"
    assert p("https://youtu.be/x", src_title="The source") == "The source"
    assert p("", upload_name="my_clip.mp4") == "my clip"
    for u in ("https://youtu.be/AY3CfiPivQU", "https://example.com/a"):
        assert "://" not in p(u)


def test_create_saves_a_readable_title(tmp_path, monkeypatch):
    st = pipeline.Studio.__new__(pipeline.Studio)
    monkeypatch.setattr(pipeline, "_fetch_title_later", lambda j, url: None)
    monkeypatch.setattr(st, "job", lambda jid: pipeline.Job(tmp_path / jid), raising=False)
    monkeypatch.setattr(st, "_enqueue", lambda jid: None, raising=False)
    jid = st.create("https://youtu.be/AY3CfiPivQU?si=x", 0)
    assert st.job(jid).state["title"] == "YouTube video AY3CfiPivQU"


def test_page_uses_one_title_helper():
    html = (Path(__file__).resolve().parents[1] / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert "function jt(x)" in html
    assert not re.search(r"title\|\|[sx]\.url", html)
