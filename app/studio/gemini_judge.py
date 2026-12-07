"""Gemini judges a finished video (owner 2026-12-05: "the Gemini app is installed ... drag and drop the video to the judge"
and ask about "narration mismatch, judder, and other bugs we have found"). A small copy of the render (480p, with its
narration) is uploaded to Gemini in the owner's signed-in Chrome profile (the same upload gemini_check uses - Gemini cannot
watch an Unlisted YouTube drop, tested 2026-12-05), with each beat's narration and timestamps and a checklist built from
the bug catalog. Gemini answers in JSON; every issue is mapped to its beat and saved as <video>.judge.json for the inline
repair (a re-splice of that beat only).

Sparing: one upload per finished video, at most gemini_judge_per_day (8) a day; temporary chat. judge() never raises
(cancel aside): a page problem, a refusal or a limit leaves the video as it is and is logged."""
import json
import re
import time
from pathlib import Path

from . import media

KINDS = {
    "narration_mismatch": "the picture shows something different from what the narration says at that moment",
    "judder": "motion stutters, repeats frames or jerks (especially in real-footage clips)",
    "stretched": "the picture is stretched or squashed (wrong aspect ratio)",
    "zoom_crop": "the picture is zoomed in so far that faces, text or the subject are cut off",
    "freeze": "the picture freezes while it should be moving",
    "flash": "a flash, a black frame or a jump at a shot change",
    "overlap": "our captions, cards or icons cover faces or the video's own on-screen text",
    "garbled_text": "text on screen is misspelled, cut off or gibberish",
    "empty_chart": "a chart with missing bars, no data or wrong numbers",
    "flat": "a flat, unshaded or sketch-like scene that looks unfinished",
    "other": "any other visual or audio problem a viewer would notice",
}

ASK = """I attached a finished video ({length}). Act as a strict video editor and find every problem a viewer would notice.
Check especially:
{checks}

This is what the narration says, beat by beat (start time - words):
{beats}

Watch the WHOLE video. Answer with ONLY a JSON object, no other text:
{{"issues": [{{"start": "m:ss", "end": "m:ss", "kind": "<one of: {kinds}>", "detail": "<one sentence: what is wrong>"}}]}}
List each problem once, with the times where it happens. If there are no problems, answer {{"issues": []}}."""

# owner 2026-12-07 eve: a YouTube link instead of a file upload (a short PUBLIC check clip; Gemini cannot open Unlisted)
LINK = "Watch this YouTube video: {url}\n\n"
# 2026-12-07 eve: by link Gemini answered {"issues": []} for a video it could not open (asked what was on screen, it said
# CANNOT WATCH): a link run must prove it watched, else it is "could not run", never a clean pass
LINK_TAIL = ("\n\nIf you cannot open or watch this video, answer exactly CANNOT WATCH. Otherwise add to the JSON a key "
             "\"seen\": one short line per 10 seconds saying what picture is on screen.")


def _usage_file(cfg):
    return Path(cfg.get("jobs_dir") or r"F:\videos_test\jobs").parent / "gemini_judge_usage.json"


def allowed(cfg):
    if not cfg.get("gemini_judge_on", True): return False, "off in settings"
    f = _usage_file(cfg); day = time.strftime("%Y-%m-%d")
    try: u = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError): u = {}
    if u.get(day, 0) >= int(cfg.get("gemini_judge_per_day", 8)): return False, "daily limit reached"
    return True, ""


def _count(cfg):
    f = _usage_file(cfg); day = time.strftime("%Y-%m-%d")
    try: u = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError): u = {}
    u[day] = u.get(day, 0) + 1; f.write_text(json.dumps(u), encoding="utf-8")


def judge_copy(video, out, height=480):
    """The video small enough to upload quickly: 480p (short side), 24 fps, mono 64k narration."""
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    w, h = _wh(video)
    vf = f"scale=-2:{height}" if (w or 1) >= (h or 1) else f"scale={height}:-2"
    media.ff("-i", video, "-vf", vf + ",fps=24", "-c:v", "libx264", "-preset", "veryfast", "-crf", 30,
             "-c:a", "aac", "-ac", 1, "-b:a", "64k", out, timeout=1800)
    return out


def _wh(p):
    import subprocess
    o = subprocess.run([media._bin("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip().split(",")
    try: return int(o[0]), int(o[1])
    except (ValueError, IndexError): return None, None


def mmss(t):
    t = max(0, int(round(t))); return f"{t // 60}:{t % 60:02d}"


def secs(s):
    m = re.match(r"^\s*(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\s*$", str(s or ""))
    if not m: return None
    h, mi, se = m.groups(); return (int(h or 0) * 3600) + int(mi) * 60 + float(se)


def beat_lines(data, max_chars=9000):
    """'m:ss - words' per beat of a Teaser timeline (Short beats / explainer sections), from the caption words."""
    out = []
    for b in data.get("beats") or []:
        words = " ".join(str(w[0]) for w in b.get("words") or [])
        if words: out.append(f"{mmss(b.get('start') or 0)} - {words}")
    s = "\n".join(out)
    return s[:max_chars]


def parse(text):
    """-> [{start, end, kind, detail}] (times in seconds); [] when nothing usable."""
    m = re.search(r"\{.*\}", str(text or ""), re.S)
    try: j = json.loads(m.group(0)) if m else {}
    except ValueError: j = {}
    out = []
    for it in j.get("issues") or []:
        a = secs(it.get("start")); e = secs(it.get("end")) if it.get("end") else a
        if a is None: continue
        k = str(it.get("kind") or "other").strip().lower().replace(" ", "_")
        out.append({"start": a, "end": max(a, e or a), "kind": k if k in KINDS else "other", "detail": str(it.get("detail") or "")[:240]})
    return out


def to_beats(issues, units):
    """units = [(id, a, e)] frame ranges at 30 fps (edit.tl_frames). Each issue gets the units it overlaps (a 1 s margin)."""
    out = []
    for it in issues:
        a, e = (it["start"] - 0.5) * 30, (it["end"] + 0.5) * 30
        ids = [u for u, x, y in units if x < e and a < y]
        out.append({**it, "beats": ids})
    return out


def ask(cfg, clip, prompt, log, timeout=900, url=None):
    """Upload the clip to Gemini (or, with url, give it a public YouTube link: no upload) and ask. -> the answer text.
    Raises on a page problem."""
    from playwright.sync_api import sync_playwright
    from . import imagegen as ig, gemini_check as gc
    prof = ig.profile_dir(cfg)
    if not prof.exists() or not any(prof.iterdir()): raise RuntimeError(f"no signed-in Google profile at {prof}")
    with sync_playwright() as pw:
        kw = dict(user_data_dir=str(prof), headless=False, viewport={"width": 1440, "height": 900},
                  args=["--disable-blink-features=AutomationControlled", "--window-position=-32000,0"])
        if cfg.get("flow_chrome"): kw["executable_path"] = cfg["flow_chrome"]
        else: kw["channel"] = "chrome"
        context = pw.chromium.launch_persistent_context(**kw)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto(cfg.get("gemini_url") or ig.URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            ig._check(page, "open")
            _new_chat(page)
            gc._temporary(page)
            if not url: gc._upload(page, clip)
            # the upload must finish processing before the question is sent (a long video takes a while)
            t0 = time.time()
            while not url and time.time() - t0 < 300:
                busy = page.locator("[role=progressbar], mat-progress-bar, .uploading, [aria-label*='Uploading' i]")
                if not busy.count() or not busy.first.is_visible(): break
                page.wait_for_timeout(2000)
            page.wait_for_timeout(6000)
            # 2026-12-07: twice the judge returned an OLD chat's answer (a link list) - the page showed a past
            # conversation that finished loading after the answers were counted. Only an answer that was not on the
            # page when the question went out counts.
            old = set(ig._responses(page))
            ig._send(page, ig._box(page), prompt)
            ans = _new_answer(page, old, timeout, ig)
            ig._answered("gemini")
            try: page.screenshot(path=str(Path(clip).with_suffix(".answer.png")), full_page=False)
            except Exception: pass
            return ans
        except Exception:
            try: page.screenshot(path=str(Path(clip).with_suffix(".fail.png")), full_page=False)   # what the page showed
            except Exception: pass
            raise
        finally:
            context.close()


def _new_chat(page):
    """Start from an empty chat: when Gemini reopens a past conversation, its answers must not be mistaken for ours."""
    try:
        page.wait_for_timeout(3000)
        b = page.locator("[aria-label='New chat'], a[href='/app'][aria-label*='New' i], button[aria-label*='New chat' i]").first
        if b.count() and b.is_visible():
            b.click(); page.wait_for_timeout(3000)
    except Exception:
        pass


def _new_answer(page, old, timeout, ig):
    """Wait for an answer that was not on the page before the question, finished streaming. -> its text."""
    t0, last, stable = time.time(), "", 0
    while time.time() - t0 < timeout:
        page.wait_for_timeout(2500)
        ig._check(page, "video judge")
        fresh = [r for r in ig._responses(page) if r not in old]
        text = fresh[-1].strip() if fresh else ""
        stable = stable + 1 if text and text == last and not ig._busy(page) else 0
        last = text
        if stable >= 2: return text
    if last: return last
    raise RuntimeError(f"no answer from Gemini after {timeout}s")


def judge(cfg, job, kind, video, data, units, log, url=None):
    """Gemini watches the finished video. -> report dict (also <video>.judge.json), or None when it could not run.
    url: the same video as a PUBLIC YouTube link - Gemini watches it there, nothing is uploaded, and it does not count
    against gemini_judge_per_day (owner 2026-12-07 eve: the cap is for uploads)."""
    if url:
        if not cfg.get("gemini_judge_on", True): log("  Gemini judge skipped (off in settings)"); return None
    else:
        ok, why = allowed(cfg)
        if not ok: log(f"  Gemini judge skipped ({why})"); return None
    video = Path(video); t0 = time.time()
    try:
        dur = media.dur(video) or 0
        prompt = ASK.format(length=mmss(dur), checks="\n".join(f"- {k}: {v}" for k, v in KINDS.items()),
                            beats=beat_lines(data), kinds=", ".join(KINDS))
        if url:
            prompt = LINK.format(url=url) + prompt.replace("I attached a finished video", "It is a finished video", 1) + LINK_TAIL
            log(f"Gemini judge: watching {url} ({mmss(dur)}, YouTube link - no upload)")
            answer = ask(cfg, video, prompt, log, url=url)
            if "CANNOT WATCH" in answer.upper() or not re.search(r'"seen"\s*:', answer):
                log(f"  Gemini judge could not watch {url} ({' '.join(answer.split())[:120]}); no verdict"); return None
        else:
            clip = judge_copy(video, Path(job) / "edit" / "judge" / (video.stem + "_480.mp4"))
            _count(cfg)
            log(f"Gemini judge: watching {video.name} ({mmss(dur)}, upload {clip.stat().st_size / 1e6:.0f} MB)")
            answer = ask(cfg, clip, prompt, log)
    except Exception as e:
        if str(e) == "cancelled": raise
        log(f"  Gemini judge could not run ({str(e).splitlines()[0][:160]}); the video stays as it is"); return None
    issues = to_beats(parse(answer), units)
    if not issues and not re.search(r'"issues"\s*:\s*\[\s*\]', answer):
        log(f"  Gemini judge: no usable answer ({' '.join(answer.split())[:160]})"); return None
    rep = {"video": video.name, "kind": kind, "t": time.strftime("%Y-%m-%d %H:%M"), "secs": round(time.time() - t0),
           "issues": issues, "raw": answer[:6000]}
    (video.with_suffix(".judge.json")).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"Gemini judge: {len(issues)} issue(s) in {video.name} ({rep['secs']}s)")
    for it in issues:
        log(f"  {mmss(it['start'])}-{mmss(it['end'])} [{it['kind']}] {', '.join(it['beats']) or '?'}: {it['detail']}")
    return rep
