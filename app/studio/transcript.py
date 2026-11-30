"""Get a YouTube video's metadata + transcript.
1) one English caption track, fetched directly (avoids yt-dlp's multi-track requests that trigger HTTP 429)
2) fallback when the video has no captions: download the audio only and transcribe locally with faster-whisper.
If YouTube blocks or rate-limits us, stop at once with a clear error (no retries, no audio download)."""
import json, os, re, time, glob
from pathlib import Path
import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128 Safari/537.36"}

def _clean(t):
    t = re.sub(r"\[(Music|Applause|Laughter|__)\]", " ", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()

def _from_json3(d):
    out, last = [], ""
    for ev in d.get("events", []):
        t = "".join(s.get("utf8", "") for s in ev.get("segs", []) or []).replace("\n", " ").strip()
        if t and t != last: out.append(t); last = t
    return _clean(" ".join(out))

def _pick_track(info):
    for src, prefs in ((info.get("subtitles") or {}, ["en", "en-US", "en-GB"]), (info.get("automatic_captions") or {}, ["en-orig", "en", "en-US"])):
        for lang in prefs:
            for f in src.get(lang, []) or []:
                if f.get("ext") == "json3": return f["url"], lang
    return None, None

BLOCKED = ("YouTube is blocking or rate-limiting requests from this PC ({why}). Stopped without retrying. "
           "Try again later, or paste the transcript into a new job.")

def _blocked(e):
    m = str(e).lower()
    return any(k in m for k in ("429", "too many requests", "sign in to confirm", "403", "forbidden", "rate"))

def _fetch_caption(url, log):
    r = requests.get(url, headers=UA, timeout=60)
    if r.status_code == 200 and r.text.strip().startswith("{"): return r.json()
    if r.status_code in (429, 403, 503): raise RuntimeError(BLOCKED.format(why=f"HTTP {r.status_code} on captions"))
    return None

def _cuda_dlls():
    """Windows: make the pip-installed CUDA 12 libraries (nvidia/*/bin) loadable by CTranslate2."""
    if os.name != "nt": return
    import importlib.util
    spec = importlib.util.find_spec("nvidia")
    for root in (spec.submodule_search_locations or []) if spec else []:
        for b in Path(root).glob("*/bin"):
            try: os.add_dll_directory(str(b))
            except OSError: pass
            os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")


def _whisper(url, outdir, log):
    import yt_dlp
    log("  falling back to local speech-to-text (downloading audio only)...")
    opts = {"format": "bestaudio[ext=m4a]/bestaudio", "outtmpl": str(outdir / "audio.%(ext)s"), "quiet": True, "no_warnings": True}
    try:
        with yt_dlp.YoutubeDL(opts) as y: y.extract_info(url, download=True)
    except Exception as e:
        if _blocked(e): raise RuntimeError(BLOCKED.format(why=str(e)[:120]))
        raise
    audio = sorted(glob.glob(str(outdir / "audio.*")))[0]
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise RuntimeError("Captions were blocked and local transcription isn't installed. Paste the transcript into the job, or run Reinstall in Pinokio.")
    def run(m, lang="en"):
        segs, _ = m.transcribe(audio, language=lang, vad_filter=True)
        text = []; cues = []; t0 = time.time()
        for s in segs:
            text.append(s.text.strip())
            cues.append({"start": s.start, "text": s.text.strip()})
            if time.time() - t0 > 60: log(f"  transcribed to {int(s.end//60)} min..."); t0 = time.time()
        (outdir / "source_cues.json").write_text(json.dumps(cues, ensure_ascii=False), encoding="utf-8")
        return _clean(" ".join(text))
    try:
        _cuda_dlls()
        return run(WhisperModel("large-v3-turbo", device="cuda", compute_type="float16"), None)   # multilingual: detects the language
    except Exception as e:
        # 2026-11-30: the CUDA 12 libraries come from the nvidia-cublas-cu12 / nvidia-cudnn-cu12 wheels (install.js);
        # without them the CPU fallback took ~20 min per video.
        log(f"  GPU transcription unavailable ({str(e)[:80]}); using CPU (slower)")
        return run(WhisperModel("small.en", device="cpu", compute_type="int8"), "en")

def fetch_video(url, outdir, log, max_h=720, max_secs=7200, duration=None):
    """The source video itself (<= max_h, mp4) as outdir/source.mp4, for the rungs that work from its frames (Meta snapshot,
    own frame). Never stops the job: a refusal, a very long source or any error is logged and the job goes on. -> Path or None."""
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    have = [p for p in outdir.glob("*") if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov") and p.stat().st_size > 100_000]
    if have:
        return have[0]
    if duration and float(duration) > max_secs:
        log(f"  source video not downloaded ({float(duration) / 60:.0f} min is longer than {max_secs // 60} min)"); return None
    try:
        import yt_dlp
        opts = {"format": f"bv*[height<={max_h}][ext=mp4]+ba[ext=m4a]/b[height<={max_h}][ext=mp4]/b[height<={max_h}]",
                "merge_output_format": "mp4", "outtmpl": str(outdir / "source.%(ext)s"), "quiet": True, "no_warnings": True,
                "noplaylist": True, "socket_timeout": 30}
        t0 = time.time()
        with yt_dlp.YoutubeDL(opts) as y: y.extract_info(url, download=True)
        got = sorted(outdir.glob("source.*"), key=lambda p: -p.stat().st_size)
        got = [p for p in got if p.suffix.lower() in (".mp4", ".mkv", ".webm")]
        if got:
            log(f"  source video: {got[0].name} ({got[0].stat().st_size / 1e6:.0f} MB, {time.time() - t0:.0f}s)"); return got[0]
        log("  source video: download produced no file; the rungs that need its frames will be skipped")
    except Exception as e:
        log(f"  source video not downloaded ({'YouTube refused it' if _blocked(e) else type(e).__name__}: {str(e)[:100]}); "
            "the rungs that need its frames will be skipped")
    return None


def video_id(url):
    m = re.search(r"(?:youtu\.be/|[?&]v=|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else ""

def meta_only(url, outdir):
    """Title/channel/description only (one light request, no captions)."""
    import yt_dlp
    try:
        with yt_dlp.YoutubeDL({"skip_download": True, "quiet": True, "no_warnings": True}) as y:
            info = y.extract_info(url, download=False)
    except Exception as e:
        if _blocked(e): raise RuntimeError(BLOCKED.format(why=str(e)[:120]))
        raise
    meta = {k: info.get(k) for k in ["id", "title", "channel", "uploader", "upload_date", "duration", "webpage_url", "description"]}
    meta["chapters"] = [{"title": c.get("title"), "start": c.get("start_time")} for c in (info.get("chapters") or [])]
    return meta

def fetch(url, outdir, log, captions=True):
    """-> (meta, text). Captions first; when YouTube refuses the caption file (429 on timedtext, owner 2026-11-29) or
    `captions` is False (a recent refusal), the audio is downloaded and transcribed here instead. meta["captions_blocked"] is
    True when this call was refused, so the caller can stop asking for caption files for a while."""
    import yt_dlp
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    try:
        with yt_dlp.YoutubeDL({"skip_download": True, "quiet": True, "no_warnings": True}) as y:
            info = y.extract_info(url, download=False)
    except Exception as e:
        if _blocked(e): raise RuntimeError(BLOCKED.format(why=str(e)[:120]))
        raise
    meta = {k: info.get(k) for k in ["id", "title", "channel", "uploader", "upload_date", "duration", "webpage_url", "description"]}
    meta["chapters"] = [{"title": c.get("title"), "start": c.get("start_time")} for c in (info.get("chapters") or [])]
    (outdir / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    text = ""
    turl, lang = _pick_track(info)
    blocked = False
    if turl and not captions:
        log("  YouTube refused caption files recently: making the transcript here from the audio instead")
    if turl and captions:
        try:
            d = _fetch_caption(turl, log)
        except RuntimeError as e:
            if "blocking or rate-limiting" not in str(e): raise
            log(f"  YouTube refused the caption file ({str(e).split('(')[1].split(')')[0] if '(' in str(e) else 'rate limit'}); "
                "making the transcript here from the audio instead")
            d, blocked = None, True
        if d:
            cues = [{"start": e.get("tStartMs", 0) / 1000,
                     "text": "".join(s.get("utf8", "") for s in e.get("segs", [])).strip()}
                    for e in d.get("events", []) if e.get("segs")]
            (outdir / "source_cues.json").write_text(json.dumps(cues, ensure_ascii=False), encoding="utf-8")
        if d: text = _from_json3(d); log(f"  captions: {lang}")
    if len(text.split()) < 200:
        text = _whisper(url, outdir, log)
    (outdir / "transcript.txt").write_text(text, encoding="utf-8")
    log(f"Transcript: {len(text.split())} words from '{meta['title']}' ({(meta['duration'] or 0)//60} min)")
    return (dict(meta, captions_blocked=True) if blocked else meta), text
