"""Gemini watches a clip: a sparing second opinion on whether it shows what the narration says (owner, 2026-11-30).

The local vision model judges a stock clip from four still frames. When it cannot tell whether the narration's subject is
in the shot (main_visible "unclear"), the clip used to pass on that doubt. Now Gemini - which can watch video - gets the
clip itself (its first ~8 s at 480p) in the owner's signed-in Google profile (the one the Gemini picture rung and the music
use), with the narration, and answers yes / no. A "no" rejects the clip; anything else (unsure, an error, the cap reached)
keeps the local verdict, so Gemini never stops or slows a job beyond its own short check.

Sparing by design: only on an "unclear" local answer, at most gemini_check_per_video (4) a video and gemini_check_per_day
(15) a day, human pacing between requests. Settings: gemini_check_on (true), and the two caps.
"""
import json
import re
import time
from pathlib import Path

from . import media

ASK = """I attached a short video clip. I want to use it in a documentary while this narration is heard:
"{narration}"
The narration is about: {main}.
Watch the clip. Does it actually show {main} (or something a viewer would clearly read as it), in a way that fits that
narration? Answer with ONLY a JSON object: {{"shows": "yes" | "no" | "unsure", "seen": "<one sentence: what the clip shows>"}}"""

_job_counts = {}


def _usage_file(cfg):
    return Path(cfg.get("jobs_dir") or r"F:\videos_test\jobs").parent / "gemini_check_usage.json"


def _job_of(cfg, path):
    jobs = Path(cfg.get("jobs_dir") or r"F:\videos_test\jobs").resolve()
    p = Path(path).resolve()
    for q in [p] + list(p.parents):
        if q.parent == jobs:
            return q.name
    return "?"


def allowed(cfg, job):
    """(ok, why)."""
    if not cfg.get("gemini_check_on", True):
        return False, "off"
    try:
        d = json.loads(_usage_file(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if d.get(time.strftime("%Y-%m-%d"), 0) >= int(cfg.get("gemini_check_per_day", 15)):
        return False, "today's Gemini checks are used up"
    if _job_counts.get(job, 0) >= int(cfg.get("gemini_check_per_video", 4)):
        return False, "this video's Gemini checks are used up"
    return True, ""


def _count(cfg, job):
    f = _usage_file(cfg); day = time.strftime("%Y-%m-%d")
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = {day: int(d.get(day, 0)) + 1}
    try:
        f.write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass
    _job_counts[job] = _job_counts.get(job, 0) + 1


def small_clip(src, out):
    """The first ~8 s of a clip (a local file or a URL) at 480p, no sound: quick to upload."""
    out = Path(out)
    if media.ok(out):
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    media.ff("-i", str(src), "-t", "8", "-an", "-vf", "scale=-2:480", "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", out, timeout=180)
    return out


def parse(text):
    m = re.search(r"\{.*?\}", str(text or ""), re.S)
    try:
        j = json.loads(m.group(0)) if m else {}
    except ValueError:
        j = {}
    shows = str(j.get("shows") or "").strip().lower()
    if shows not in ("yes", "no", "unsure"):
        low = str(text or "").lower()
        shows = "no" if re.search(r"\b(does not|doesn't|no,)\b", low[:200]) else "unsure"
    return shows, str(j.get("seen") or "")[:160]


def watch(cfg, clip, narration, main, log, timeout=150):
    """Ask Gemini about one clip. -> (shows, seen). Raises on any page problem (the caller keeps its own verdict)."""
    from playwright.sync_api import sync_playwright
    from . import imagegen as ig
    prof = ig.profile_dir(cfg)
    if not prof.exists() or not any(prof.iterdir()):
        raise RuntimeError(f"no signed-in Google profile at {prof}")
    with sync_playwright() as pw:
        # a real Chrome window, off-screen: headless Chrome uploaded the clip but Gemini never answered (2026-11-30 tests)
        kw = dict(user_data_dir=str(prof), headless=False, viewport={"width": 1440, "height": 900},
                  args=["--disable-blink-features=AutomationControlled", "--window-position=-32000,0"])
        if cfg.get("flow_chrome"):
            kw["executable_path"] = cfg["flow_chrome"]
        else:
            kw["channel"] = "chrome"
        context = pw.chromium.launch_persistent_context(**kw)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto(cfg.get("gemini_url") or ig.URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            ig._check(page, "open")
            ig._pause(cfg, log, "a clip check", "gemini")
            _temporary(page)
            _fast_mode(page)
            _upload(page, clip)
            page.wait_for_timeout(8000)   # the video is processed before it can be asked about
            before = len(ig._responses(page))
            ig._send(page, ig._box(page), ASK.format(narration=" ".join(str(narration).split())[:400].replace('"', "'"), main=main))
            answer = ig._wait_answer(page, before, timeout, "clip check")
            ig._answered("gemini")
            return parse(answer)
        finally:
            context.close()


def _temporary(page):
    """A temporary chat, so the checks don't pile up in the owner's Gemini history."""
    b = page.locator("button[aria-label='Turn on temporary chat']")
    try:
        if b.count() and b.first.is_visible():
            b.first.click(); page.wait_for_timeout(2500)
    except Exception:
        pass


def _fast_mode(page):
    """The everyday model answers a clip in ~15 s; the deeper ones took minutes."""
    try:
        b = page.locator("button[aria-label^='Open mode picker']").first
        if b.count() and "Hydrogen" not in (b.get_attribute("aria-label") or ""):
            b.click(); page.wait_for_timeout(1200)
            page.get_by_text("Everyday help").first.click(); page.wait_for_timeout(1200)
    except Exception:
        try: page.keyboard.press("Escape")
        except Exception: pass


def _upload(page, clip):
    """The composer's + ('Upload & tools') -> 'Upload files' (2026-11-30 layout; the sidebar has other 'Upload' buttons)."""
    plus = page.locator("button[aria-label='Upload & tools'], button[aria-label*='upload file menu' i]").first
    if not plus.count():
        raise RuntimeError("Gemini's Upload & tools button was not found")
    plus.click(); page.wait_for_timeout(1500)
    item = page.locator("[aria-label^='Upload files']").filter(visible=True).first
    if not item.count():
        raise RuntimeError("Gemini's Upload files item was not found")
    with page.expect_file_chooser(timeout=15000) as fc:
        item.click()
    fc.value.set_files(str(clip))


def second_opinion(cfg, c, narration, main, work, log):
    """For a stock candidate the local check passed while unsure. -> ("no", why) to reject, else None (keep it)."""
    job = _job_of(cfg, work)
    ok, why = allowed(cfg, job)
    if not ok:
        return None
    src = c.get("preview") or c.get("file")
    if not src:
        return None
    _count(cfg, job)   # counted when tried, so a failing page can't be hammered
    try:
        clip = small_clip(src, Path(work) / "gemini" / f"{c['id']}.mp4")
        t0 = time.time()
        shows, seen = watch(cfg, clip, narration, main or "what the narration describes", log)
        log(f"    Gemini watched clip {c['id']}: {shows} ({seen[:80]}) in {time.time() - t0:.0f}s")
        if shows == "no":
            return "no", f"Gemini watched it: not {main} ({seen[:60]})"
    except Exception as e:
        log(f"    Gemini clip check unavailable ({type(e).__name__}: {' '.join(str(e).split())[:100]}); keeping the local verdict")
    return None
