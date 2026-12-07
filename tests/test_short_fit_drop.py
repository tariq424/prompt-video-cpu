"""owner 2026-12-06: "If a Short is over 3:00 after the publisher adds its cards, the publisher must either speed up the video
slightly, trim a few frames from the B-roll, or skip the intro/outro card entirely." The main-channel drop adds no cards, so a
Short still over 3:00 uploads a slightly sped-up COPY (never the render), or is held back when even that is not enough."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import media, youtube_main  # noqa: E402


def _short(p, secs):
    p.parent.mkdir(parents=True, exist_ok=True)
    media.ff("-f", "lavfi", "-i", "testsrc2=size=72x128:rate=10", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=22050",
             "-t", secs, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", p)
    return p


def test_a_short_under_3min_uploads_as_is(tmp_path):
    src = _short(tmp_path / "output" / "s.mp4", 30)
    assert youtube_main.fit_short(tmp_path, src, say=lambda m: None) == src


def test_a_short_just_over_3min_uploads_a_slightly_faster_copy(tmp_path):
    src = _short(tmp_path / "output" / "s.mp4", 186)
    said = []
    got = youtube_main.fit_short(tmp_path, src, say=said.append)
    assert got != src and got.parent == tmp_path / "output" / "publish"
    assert media.dur(got) <= youtube_main.SHORTS_MAX and media.dur(src) > 185      # the render itself is untouched
    assert "copy" in said[0]
    assert youtube_main.fit_short(tmp_path, src, say=lambda m: None) == got        # made once per version


def test_a_short_too_long_for_a_slight_speedup_is_held_back(tmp_path):
    src = _short(tmp_path / "output" / "s.mp4", 204)                                # the 3:24 Cembalest Short (drop 3)
    said = []
    assert youtube_main.fit_short(tmp_path, src, say=said.append) is None and "held back" in said[0]


def test_the_drop_uploads_the_fitted_short():
    src = (Path(__file__).resolve().parents[1] / "app" / "studio" / "youtube_main.py").read_text(encoding="utf-8")
    i = src.index("fit = fit_short(job_dir, vids[\"short\"], say)")
    assert i < src.index("short_d = dict(_draft(cfg, job, \"short\"")
