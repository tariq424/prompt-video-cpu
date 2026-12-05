"""2026-12-05: a 106-slot splice whose keyframes didn't line up re-encoded the whole 19-min explainer once PER slot (44 min
each). edit.rebuild_once puts every new segment in place in ONE encode, frame-exact."""
import sys
from pathlib import Path
import numpy as np, cv2
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import edit, media  # noqa: E402


def _clip(p, n, color=None):
    if color is None:
        media.ff("-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=30", "-frames:v", n, *edit.ENC_S, p)
    else:
        media.ff("-f", "lavfi", "-i", f"color=c={color}:size=320x180:rate=30", "-frames:v", n, *edit.ENC_S, p)


def _mean(p, i):
    cap = cv2.VideoCapture(str(p)); cap.set(cv2.CAP_PROP_POS_FRAMES, i); ok, f = cap.read(); cap.release(); return f.mean(axis=(0, 1))


def test_every_segment_lands_on_its_frames_in_one_encode(tmp_path):
    base, out = tmp_path / "base.mp4", tmp_path / "out.mp4"
    _clip(base, 300)
    r, g = tmp_path / "r.mp4", tmp_path / "g.mp4"
    _clip(r, 40, "red"); _clip(g, 25, "green")
    ranges = [(200, 225, g, None), (37, 77, r, None)]   # out of order on purpose
    edit.rebuild_once(base, ranges, 300, out, edit._kf_times([37, 77, 200, 225]))
    assert edit._nframes(out) == 300
    b, gr, rd = _mean(out, 50), _mean(out, 210), _mean(out, 120)
    assert b[2] > 150 and b[1] < 60          # red inside 37-77 (BGR)
    assert gr[1] > 90 and gr[2] < 60         # green inside 200-225
    assert abs(_mean(out, 120) - _mean(base, 120)).max() < 12   # untouched stretch is the original
    assert abs(_mean(out, 36) - _mean(base, 36)).max() < 12 and abs(_mean(out, 77) - _mean(base, 77)).max() < 12
