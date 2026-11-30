"""Owner 2026-11-30: b-roll took ~2.5 h. AI pictures were made and thrown away because no cloud checker was set, and
transcription ran on the CPU because the CUDA 12 libraries were missing."""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from studio import llm, rung_walk, transcript  # noqa: E402


class _R:
    status_code = 200
    def __init__(self, txt): self._t = txt
    def json(self): return {"message": {"content": self._t}}


def _pic(tmp_path):
    p = tmp_path / "p.png"; Image.new("RGB", (64, 36), (90, 90, 90)).save(p); return p


def test_with_no_cloud_checker_the_local_vision_model_checks_the_picture(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(llm.requests, "post", lambda url, **k: seen.append((url, k["json"]["model"])) or _R('{"ok": true, "issue": ""}'))
    ok, why = rung_walk._qa_image({"cfg": {"qa_provider": "off"}, "prompt": "inside a mosque prayer hall"}, _pic(tmp_path))
    assert ok and why == "" and seen and seen[0][0].endswith("/api/chat") and seen[0][1] == "qwen2.5vl:7b"


def test_the_local_check_still_rejects_a_wrong_picture(tmp_path, monkeypatch):
    monkeypatch.setattr(llm.requests, "post", lambda url, **k: _R('{"ok": false, "issue": "shows an exterior"}'))
    ok, why = rung_walk._qa_image({"cfg": {"qa_provider": "off"}, "prompt": "inside a cockpit"}, _pic(tmp_path))
    assert not ok and "exterior" in why


def test_checking_switched_off_on_purpose_stays_off(tmp_path):
    ok, why = rung_walk._qa_image({"cfg": {"qa_provider": "off", "image_qa": False}, "prompt": "inside"}, _pic(tmp_path))
    assert not ok and "not checked" in why


def test_gpu_transcription_finds_the_pip_cuda_libraries():
    transcript._cuda_dlls()          # must not raise, with or without the wheels
    assert "multilingual" in Path(transcript.__file__).read_text(encoding="utf-8")
