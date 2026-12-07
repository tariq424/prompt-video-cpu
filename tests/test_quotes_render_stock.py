"""Owner 2026-12-06: Cembalest quotes 'very very brief' and 'cut off ... could not even complete a sentence'; the Weinstein job
took 4+ hours (render pieces timed out one clip at a time, stock searched 25 min for 9 clips). Catalog: quote-cut-off,
render-timeout."""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from studio import asset_gate, beat_smoke, quotes as Q, short  # noqa: E402


def test_quotes_are_a_whole_point_not_a_few_seconds():
    assert Q.MIN_S >= 8 and Q.MAX_S >= 20 and Q.MAX_SENT >= 4


def _h(*ws, t0=1.0):
    """[(word, start, end)]: each word 0.2 s, 0.1 s apart; a word given as (text, pause_before) waits that long first."""
    out, t = [], t0
    for w in ws:
        w, gap = (w, 0.1) if isinstance(w, str) else w
        t += gap; out.append((" " + w, round(t, 2), round(t + 0.2, 2))); t += 0.2
    return out


def test_align_ends_on_the_sentence_end_not_the_caption_guess():
    heard = _h("So", "rates", "went", "up,", "and", "then", "everything", "broke.", ("Next", 0.5), "topic.")
    # the captions' sentence stopped at "up," - the speaker was still talking
    s, e, words = Q.align(heard, "So rates went up,", base=100.0)
    assert words[0][1] == "So" and words[-1][1] == "broke."
    assert heard[7][2] + 100 < e < heard[8][1] + 100   # after "broke.", never into "Next"


def test_a_period_with_no_pause_is_not_a_sentence_end():
    # owner 2026-12-06: "whether the sentence ends where there is an actual period" - Whisper wrote a period, the speaker
    # ran straight on; the quote runs to the real stop
    heard = _h("Rates", "went", "up.", "So", "the", "bonds", "fell.", ("Then", 0.6), "more.")
    s, e, words = Q.align(heard, "Rates went up.", base=0.0)
    assert words[-1][1] == "fell."


def test_align_starts_at_the_sentence_start_not_mid_sentence():
    heard = _h(("And", 0.8), "the", "way", "that", "I", "think", "this", "plays", "out", "is", "a", "crash.", ("Next", 0.5), "one.")
    s, e, words = Q.align(heard, "think this plays out is a crash.", base=0.0)
    assert words[0][1] == "And" and words[-1][1] == "crash."


def test_align_refuses_a_sentence_that_never_ends():
    heard = _h("So", "rates", "went", "up", "and")
    assert Q.align(heard, "So rates went up", base=0.0) is None
    assert Q.align(_h("Something", "else."), "So rates went up", base=0.0) is None


def test_caption_text_is_cleaned_before_sentences_are_found():
    assert Q.clean("before then.And the way [sighs] is you ,ok  7 and a half % rate") ==         "before then. And the way is you, ok 7 and a half% rate"


def _wav(path, speech_s, quiet_s, sr=48000):
    t = np.arange(int(sr * speech_s)) / sr
    x = np.concatenate([0.5 * np.sin(2 * np.pi * 220 * t), np.zeros(int(sr * quiet_s))])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype(np.int16).tobytes())


def test_ends_quiet_catches_a_cut_mid_word(tmp_path):
    _wav(tmp_path / "ok.wav", 3.0, 0.35); _wav(tmp_path / "cut.wav", 3.0, 0.0)
    assert Q.ends_quiet(tmp_path / "ok.wav") and not Q.ends_quiet(tmp_path / "cut.wav")


def _clip(path, g, pix="yuv420p"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=6",
                    "-c:v", "libx264", "-g", str(g), "-pix_fmt", pix, str(path)], check=True)


def test_sparse_keyframe_clips_are_rekeyed(tmp_path):
    _clip(tmp_path / "sparse.mp4", 300); _clip(tmp_path / "dense.mp4", 30); _clip(tmp_path / "full.mp4", 30, "yuvj420p")
    assert asset_gate._needs_rekey(tmp_path / "sparse.mp4")
    assert not asset_gate._needs_rekey(tmp_path / "dense.mp4")
    assert asset_gate._needs_rekey(tmp_path / "full.mp4")
    assert asset_gate._rekey(tmp_path / "sparse.mp4", print) and not asset_gate._needs_rekey(tmp_path / "sparse.mp4")


def test_every_browser_gets_the_two_minute_load_timeout():
    for exe in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\x\chrome-headless-shell.exe"):
        f = short._flags_for_browser(exe)
        assert f.count("--timeout=120000") == 1, f


def test_stock_has_a_budget():
    src = (ROOT / "app" / "studio" / "director.py").read_text(encoding="utf-8")
    assert "stock_budget_min" in src and "_stock_unused" not in src and "def _stock(" in src


def test_catalog_names_both():
    assert "quote-cut-off" in beat_smoke.CATALOG and "render-timeout" in beat_smoke.CATALOG


def test_a_short_never_runs_past_three_minutes():
    # owner 2026-12-06: "fix the rule so Shorts never exceed 3:00"
    secs = [{"id": "b0", "vo": "Our take: hook line here.", "take": "Our take: hook line here."},
            {"id": "b1", "vo": "Fact one."}, {"id": "b2", "vo": "Honestly, opinion two.", "take": "Honestly, opinion two."},
            {"id": "b3", "vo": "Fact three."}, {"id": "b4", "vo": "Our take: opinion four.", "take": "Our take: opinion four."},
            {"id": "b5", "vo": "The verdict."}, {"id": "b6", "vo": "Follow for more.", "cta": {"kind": "cta"}}]
    tm = {s["id"]: {} for s in secs}
    plan = {"sections": secs}
    assert short.length_cut(plan, tm) == "b4"           # the latest opinion beat, never the hook b0
    plan = {"sections": [s for s in secs if s["id"] not in ("b2", "b4")]}
    assert short.length_cut(plan, tm) == "b3"           # then the fact beat before the verdict
    assert short.length_cut({"sections": secs[:3]}, tm) is None   # hook + one + verdict: nothing left to drop
    src = (ROOT / "app" / "studio" / "short.py").read_text(encoding="utf-8")
    assert "if t > MAX_SECS and cfg.get(\"short_never_over_3min\", True)" in src
    assert "short-over-3min" in beat_smoke.CATALOG
