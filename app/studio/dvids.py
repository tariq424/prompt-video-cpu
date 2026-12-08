"""DVIDS (owner 2026-12-08): "DVIDS only required me to verify an account to download media ... Give me the PowerShell command
to launch a Chrome profile so I can log into DVIDS and close the window. You will then use that saved profile to download."

  page(url)        the DVIDS page itself is the licence source: its own "PUBLIC DOMAIN" mark (else the item is dropped), the
                   title, the photographer ("Photo by ...") or "Courtesy Photo" with whom it is courtesy of, and the unit
  fetch(cfg, ...)  the full-size file through the official DVIDS API (DVIDS_API_KEY in .env: /asset -> the original image, or
                   the largest MP4 <= 1080p). The site's own /download link is behind CloudFront bot protection (403 for an
                   automated browser), so the signed-in-profile route runs only with dvids_browser=true. No key / API down:
                   the page's public preview (1000 px still; a video's own og:video).
                   Never played in a browser: the raw file is saved and FFmpeg makes it H.264 when it is not.
  credit + DISCLAIMER  every DVIDS item used is recorded in <job>/dvids_credits.json; youtube_main appends its credits and the
                   DoW disclaimer to the description.

Sign in once (Video Studio closed or idle):  python -m studio.dvids login   (prints the PowerShell line that opens the profile)
"""
import html
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

DISCLAIMER = ("The appearance of U.S. Department of War (DoW) visual information does not imply or constitute DoW "
              "endorsement.")
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/130.0 Safari/537.36"}
URL_RE = re.compile(r"dvidshub\.net/(image|video)/(\d+)", re.I)


def is_dvids(url):
    return bool(URL_RE.search(str(url or "")))


def profile_dir(cfg):
    from .mediaroutes import data_dir
    return data_dir(cfg) / "profiles" / "dvids"


def login_command(cfg):
    """The PowerShell line the owner runs once: Chrome on the DVIDS profile, at the sign-in page."""
    from .flow_web import _chrome
    chrome = _chrome() or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    return (f'& "{chrome}" --user-data-dir="{profile_dir(cfg)}" --no-first-run --no-default-browser-check '
            f'"https://www.dvidshub.net/login"')


def _text(t):
    t = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", t)
    t = re.sub(r"<[^>]+>", " | ", t)
    return re.sub(r"(\s*\|\s*)+", " | ", re.sub(r"\s+", " ", html.unescape(t)))


def page(url, timeout=30):
    """-> {id, kind, title, pd, photographer, courtesy, unit, preview, video, w, h, credit, page} or None (no page)."""
    m = URL_RE.search(url or "")
    if not m: return None
    kind, vid = m.group(1).lower(), m.group(2)
    try:
        r = requests.get(url, headers=BROWSER_UA, timeout=timeout)
    except requests.RequestException:
        return None
    if r.status_code != 200: return None
    t = r.text; txt = _text(t)
    meta = lambda p: html.unescape((re.search(rf"<meta[^>]+(?:property|name)=[\"']{p}[\"'][^>]+content=[\"']([^\"']*)", t, re.I) or [None, ""])[1])
    title = meta("og:title") or html.unescape((re.search(r"<title[^>]*>(.*?)</title>", t, re.I | re.S) or [None, ""])[1]).strip()
    title = re.sub(r"^DVIDS\s*-\s*(Images|Video)\s*-\s*", "", title).strip()
    by = re.search(r"(?:Photo|Video)\s+by\s*:?\s*\|?\s*([A-Z][^|]{2,80}?)\s*\|", txt)
    courtesy = re.search(r"\((?:Photo|Video|Image)\s+courtesy\s+of\s+([^)]{2,80})\)", txt, re.I) \
        or re.search(r"courtesy\s+(?:photo|video)\s+(?:by|of|from)\s+([^.|]{2,80})", txt, re.I)
    unit = re.search(r"href=[\"']/unit/[^\"']+[\"'][^>]*>\s*([^<]{2,120})</a>", t, re.I)
    res = re.search(r"Resolution:\s*\|\s*(\d+)x(\d+)", txt)
    d = {"id": vid, "kind": "video" if kind == "video" else "photo", "title": title[:160], "page": url,
         "pd": "PUBLIC DOMAIN" in txt.upper(),
         "photographer": by.group(1).strip() if by else "", "courtesy": courtesy.group(1).strip() if courtesy else "",
         "courtesy_photo": "Courtesy Photo" in txt or "Courtesy Video" in txt,
         "unit": html.unescape(unit.group(1)).strip() if unit and unit.group(1).strip().lower() != "units" else "",
         "preview": meta("og:image"), "video": meta("og:video") or meta("og:video:url"),
         "w": int(res.group(1)) if res else 0, "h": int(res.group(2)) if res else 0}
    if not d["unit"]:   # the first real unit link (the site menu's "Units" link is not one)
        for u in re.findall(r"href=[\"']/unit/([^\"'/]+)[\"'][^>]*>\s*([^<]{2,120})</a>", t, re.I):
            if u[1].strip().lower() != "units": d["unit"] = html.unescape(u[1]).strip(); break
    d["credit"] = credit(d)
    return d


def credit(d):
    """"<title>" - Photo by <name>, <unit> / Courtesy of <who> (posted by <unit>) - DVIDS <page>, public domain."""
    who = []
    if d.get("photographer"): who.append(f"{'Video' if d.get('kind') == 'video' else 'Photo'} by {d['photographer']}")
    if d.get("courtesy"): who.append(f"courtesy of {d['courtesy']}")
    elif d.get("courtesy_photo") and not d.get("photographer"): who.append("courtesy photo")
    if d.get("unit"): who.append(("posted by " if d.get("courtesy") or d.get("courtesy_photo") else "") + d["unit"])
    return f"\"{d.get('title', '')[:100]}\" - {', '.join(who) or 'DVIDS'} - via DVIDS {d.get('page', '')} (public domain)"


API = "https://api.dvidshub.net"


def _api_key():
    """The owner's DVIDS public key (project .env DVIDS_API_KEY); never logged."""
    try:
        from .footage import _keys
        return _keys().get("DVIDS_API_KEY") or ""
    except Exception:
        return ""


def api_asset(d, timeout=30):
    """The official DVIDS API record of a page's asset -> dict or None (owner 2026-12-08: the site's download link sits
    behind CloudFront bot protection; the API is the sanctioned way to the full-size file)."""
    k = _api_key()
    if not k: return None
    try:
        r = requests.get(f"{API}/asset", params={"id": f"{'video' if d['kind'] == 'video' else 'image'}:{d['id']}", "api_key": k},
                         timeout=timeout)
        return (r.json() or {}).get("results") if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        return None


def _api_file(rec, kind, tall=False):
    """The full-size image URL, or the largest MP4 no bigger than 1080p (else the smallest one)."""
    if kind != "video":
        return rec.get("image")
    files = [f for f in rec.get("files") or [] if str(f.get("type", "")).endswith("mp4") and f.get("src")]
    if not files: return None
    ok = [f for f in files if int(f.get("height") or 0) <= (1920 if tall else 1080)]
    return (max(ok, key=lambda f: int(f.get("height") or 0) * 10 ** 6 + int(f.get("size") or 0)) if ok
            else min(files, key=lambda f: int(f.get("height") or 0)))["src"]


def _api_fetch(d, out, log):
    """-> Path of the full-size file through the API, or None."""
    rec = api_asset(d)
    if not rec:
        log(f"  DVIDS {d['id']}: {'no API key (DVIDS_API_KEY in .env)' if not _api_key() else 'API lookup failed'}"); return None
    if not d.get("unit") and rec.get("unit_name"): d["unit"] = rec["unit_name"]
    cr = rec.get("credit")
    if isinstance(cr, list) and cr and not d.get("photographer"):
        d["photographer"] = ", ".join(" ".join(str(c.get(k) or "") for k in ("rank", "name")).strip() for c in cr if isinstance(c, dict))[:80]
    d["credit"] = credit(d)
    url = _api_file(rec, d["kind"])
    if not url: log(f"  DVIDS {d['id']}: the API lists no file"); return None
    tgt = out.with_suffix(".mp4" if d["kind"] == "video" else (Path(url.split("?")[0]).suffix.lower() or ".jpg"))
    try:
        with requests.get(url, headers=BROWSER_UA, timeout=120, stream=True) as r:
            if r.status_code != 200: log(f"  DVIDS {d['id']}: file download HTTP {r.status_code}"); return None
            with open(tgt, "wb") as f:
                for chunk in r.iter_content(1 << 20): f.write(chunk)
    except requests.RequestException as e:
        log(f"  DVIDS {d['id']}: file download failed ({type(e).__name__})"); return None
    return tgt if tgt.stat().st_size > 10000 else None


def _signed_in_fetch(cfg, d, out, log, timeout=180):
    """The full-size file through the signed-in profile -> Path or None. Headless; the download, never a player."""
    prof = profile_dir(cfg)
    if not prof.is_dir() or not any(prof.iterdir()):
        log(f"  DVIDS: no signed-in profile yet ({prof}); using the public preview"); return None
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            kw = dict(user_data_dir=str(prof), headless=True, accept_downloads=True)
            if cfg.get("flow_chrome"): kw["executable_path"] = cfg["flow_chrome"]
            else: kw["channel"] = "chrome"
            ctx = pw.chromium.launch_persistent_context(**kw)
            try:
                pg = ctx.new_page()
                url = f"https://www.dvidshub.net/download/{'video' if d['kind'] == 'video' else 'image'}/{d['id']}"
                try:
                    with pg.expect_download(timeout=timeout * 1000) as dl:
                        try: pg.goto(url, timeout=60000)
                        except Exception: pass   # a download aborts the navigation: expected
                    f = dl.value
                    if f.failure(): raise RuntimeError(f.failure())
                    tgt = out.with_suffix(Path(f.suggested_filename or "x.bin").suffix.lower() or out.suffix)
                    f.save_as(str(tgt)); return tgt
                except Exception as e:
                    body = ""
                    try: body = pg.inner_text("body")[:300]
                    except Exception: pass
                    why = "login issue (DVIDS asked to sign in)" if re.search(r"log ?in|sign ?in|register", body, re.I) else f"{type(e).__name__}: {str(e)[:120]}"
                    log(f"  DVIDS: full-size download failed - {why}; using the public preview"); return None
            finally:
                ctx.close()
    except Exception as e:
        log(f"  DVIDS: profile did not open ({type(e).__name__}: {str(e)[:120]}); using the public preview"); return None


def _h264(src, out):
    """Raw file -> H.264 MP4 (yuv420p, no sound), only when it is not already."""
    from . import media
    try:
        codec = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,pix_fmt",
                                "-of", "csv=p=0", str(src)], capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception:
        codec = ""
    if codec.startswith("h264,yuv420p") and src.suffix.lower() == ".mp4":   # already H.264: only the sound comes off
        media.ff("-i", src, "-an", "-c:v", "copy", "-movflags", "+faststart", out, timeout=600)
        return out if out.is_file() and out.stat().st_size > 10000 else src
    media.ff("-i", src, "-an", "-c:v", "libx264", "-preset", "fast", "-crf", 18, "-pix_fmt", "yuv420p",
             "-vf", "scale='min(1920,iw)':-2", "-movflags", "+faststart", out, timeout=1800)
    return out if out.is_file() and out.stat().st_size > 10000 else None


def fetch(cfg, url, out_dir, log=print, job=None):
    """A DVIDS page -> (local file, info) or (None, info/None). Failures are logged and return None: the caller moves on."""
    d = page(url)
    if not d:
        log(f"  DVIDS: page did not load ({url})"); return None, None
    if not d["pd"]:
        log(f"  DVIDS {d['id']}: not marked public domain on its own page - not used"); return None, d
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / f"dvids_{d['id']}"
    have = next((p for p in out_dir.glob(f"dvids_{d['id']}.*") if p.stat().st_size > 10000), None)
    got = have or _api_fetch(d, stem, log) or (_signed_in_fetch(cfg, d, stem.with_suffix(".bin"), log) if cfg.get("dvids_browser") else None)
    if not got:   # the public preview: the 1000 px still, or the page's own video file
        src = d["video"] if d["kind"] == "video" and d["video"] else d["preview"]
        try:
            r = requests.get(src, headers=BROWSER_UA, timeout=120) if src else None
        except requests.RequestException:
            r = None
        if not r or r.status_code != 200 or len(r.content) < 10000:
            log(f"  DVIDS {d['id']}: no preview to download"); return None, d
        got = stem.with_suffix(".mp4" if d["kind"] == "video" else ".jpg"); got.write_bytes(r.content)
        d["preview_only"] = True
    if d["kind"] == "video" or got.suffix.lower() in (".mov", ".mxf", ".avi", ".mkv", ".bin", ".m4v", ".wmv"):
        try:
            if d["kind"] == "video": got = _h264(got, stem.with_name(stem.name + "_h264.mp4")) or None
        except Exception as e:
            log(f"  DVIDS {d['id']}: FFmpeg could not convert it ({str(e)[:100]})"); got = None
    if not got:
        return None, d
    if job: record(job, d)
    log(f"  DVIDS {d['id']}: {'already saved' if have else 'preview' if d.get('preview_only') else 'full size'} - {d['credit'][:140]}")
    return got, d


def record(job, d):
    """<job>/dvids_credits.json += this item (the description's credits + disclaimer read it)."""
    f = Path(job) / "dvids_credits.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    try: rows = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError): rows = []
    if not any(r.get("id") == d["id"] for r in rows):
        rows.append({k: d.get(k) for k in ("id", "kind", "title", "page", "photographer", "courtesy", "unit", "credit")})
        f.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


def description_block(job):
    """Credits + the DoW disclaimer for a job that used DVIDS media, else ""."""
    try: rows = json.loads((Path(job) / "dvids_credits.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return ""
    if not rows: return ""
    return "DVIDS media:\n" + "\n".join(r["credit"] for r in rows) + "\n\n" + DISCLAIMER


def add_to_description(desc, job):
    """desc with the job's DVIDS credits + disclaimer appended once."""
    blk = description_block(job)
    if not blk or DISCLAIMER in (desc or ""): return desc
    return ((desc or "").rstrip() + "\n\n" + blk).strip()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from studio import config
    cfg = config.load()
    if sys.argv[1:2] == ["login"]:
        profile_dir(cfg).mkdir(parents=True, exist_ok=True)
        print(login_command(cfg))
    elif sys.argv[1:2] == ["fetch"]:
        f, d = fetch(cfg, sys.argv[2], Path(sys.argv[3]), print)
        print(f, json.dumps(d, indent=1)[:800] if d else d)
