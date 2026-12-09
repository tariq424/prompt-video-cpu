"""More free real-footage sources for the stock search (owner 2026-12-04): Wikimedia Commons video, and DVIDS.

Both return candidates in footage.py's format, plus "license", "credit" (the YouTube-description line CC licences require)
and "clip_credit" (the small on-screen side credit while the clip plays, as for other people's clips).

- Wikimedia Commons (commons_on, on): real event footage, free API, no key. Only free licences that allow reuse and edits:
  public domain, CC0, CC BY, CC BY-SA. NC (non-commercial) and ND (no derivatives) are skipped, so is anything unclear.
  Long videos only (Commons files are mostly <= 1080p landscape: too soft for a 9:16 crop).
- DVIDS (dvids_on, OFF until the owner has a key): US military / government footage, public domain with a credit line.
  The key is DVIDS_API_KEY in the project .env. Wired, not enabled.
Every search has a time budget; on any failure a source returns nothing and the search goes on without it."""
import html
import re
import time

import requests


def _mod(lic):
    from .open_sources import modified
    return modified(lic)

UA = {"User-Agent": "VideoStudio/1.0 (personal YouTube explainer tool; contact via GitHub tariq424)"}
BUDGET = 45
COMMONS = "https://commons.wikimedia.org/w/api.php"
DVIDS = "https://api.dvidshub.net"


def _get(url, params, deadline, log, label):
    if time.time() > deadline:
        return None
    try:
        r = requests.get(url, params=params, headers=UA, timeout=max(5, min(30, deadline - time.time())))
    except Exception as e:
        log(f"  {label}: no answer ({str(e)[:80]})"); return None
    if r.status_code != 200:
        log(f"  {label}: HTTP {r.status_code}"); return None
    try: return r.json()
    except ValueError: return None


def _plain(s, n=80):
    """Commons metadata is HTML: tags out, entities decoded, whitespace squeezed."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()[:n]


def _words(q):
    return " ".join([w for w in re.findall(r"[A-Za-z0-9]+", q or "") if len(w) > 2][:6])


# ------------------------------------------------------------------ Wikimedia Commons
def commons_licence(meta):
    """-> (slug, display name) for a reusable licence, or None. meta = extmetadata."""
    v = lambda k: _plain((meta.get(k) or {}).get("value", ""), 60).lower()
    lic, name = v("License"), _plain((meta.get("LicenseShortName") or {}).get("value", ""), 40)
    probe = f"{lic} {name.lower()}"
    if re.search(r"\b(nc|nd)\b|non-?commercial|no ?deriv", probe):
        return None
    if lic.startswith("pd") or "public domain" in probe:
        return "pd", "Public domain"
    if lic.startswith("cc0") or "cc0" in probe:
        return "cc0", "CC0"
    m = re.match(r"cc-(by(?:-sa)?)-([0-9.]+)", lic)
    if m:
        return m.group(1), f"CC {m.group(1).upper()} {m.group(2)}"
    return None


def _clean_url(u):
    return re.sub(r"\?utm_.*$", "", u or "")


def commons(q, orient, log, want_long_side=1920, limit=5):
    """Wikimedia Commons video candidates (long videos only)."""
    if orient == "portrait":
        return []
    deadline = time.time() + BUDGET
    terms = _words(q)
    if not terms:
        return []
    j = _get(COMMONS, {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                       "gsrsearch": f"{terms} filetype:video", "gsrlimit": 12, "prop": "imageinfo|videoinfo",
                       "iiprop": "url|size|mime|extmetadata", "viprop": "derivatives",
                       "iiextmetadatafilter": "LicenseShortName|License|Artist|ImageDescription|ObjectName"},
             deadline, log, f"Commons '{q[:40]}'")
    pages = sorted(((j or {}).get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        if len(out) >= limit: break
        ii = (p.get("imageinfo") or [{}])[0]; vi = (p.get("videoinfo") or [{}])[0]
        w, h, dur = int(ii.get("width") or 0), int(ii.get("height") or 0), float(ii.get("duration") or 0)
        if not ii.get("url") or w <= h or h < 480 or dur < 4:
            continue   # landscape, at least SD, long enough for a beat
        meta = ii.get("extmetadata") or {}
        lic = commons_licence(meta)
        if not lic:
            continue
        derivs = [d for d in (vi.get("derivatives") or []) if str(d.get("src", "")).endswith(".webm") and d.get("height")]
        want = min(h, 1080)   # a 4K original is slow to cut from a URL: its 1080p transcode is all a 1920x1080 beat needs
        best = max((d for d in derivs if int(d["height"]) <= 1080), key=lambda d: int(d["height"]), default=None)
        small = min(derivs, key=lambda d: int(d["height"]), default=None)
        file = _clean_url(best["src"]) if best and int(best["height"]) >= want else _clean_url(ii["url"])
        title = _plain((meta.get("ObjectName") or {}).get("value") or p.get("title", "").replace("File:", ""), 90)
        artist = _plain((meta.get("Artist") or {}).get("value", ""), 60) or "unknown"
        page = ii.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{requests.utils.quote(p.get('title', ''))}"
        out.append({"id": "wc" + re.sub(r"[^A-Za-z0-9]", "", p.get("title", ""))[5:45], "src": "Wikimedia Commons",
                    "orient": "landscape", "query": q, "dur": round(dur, 1), "w": w, "h": h, "file": file, "page": page,
                    "author": artist, "license": lic[0],
                    "desc": (title + ". " + _plain((meta.get("ImageDescription") or {}).get("value", ""), 160)).strip(),
                    "preview": _clean_url(small["src"]) if small else file,
                    "credit": f"Video: \"{title[:80]}\" by {artist}, {lic[1]}{' (modified: cropped, reframed)' if _mod(lic[0]) else ''}, via Wikimedia Commons - {page}",
                    "clip_credit": f"Clip: {artist[:40]} · Wikimedia Commons · {lic[1]}{_mod(lic[0])}"})
    if out: log(f"  Wikimedia Commons '{q[:40]}': {len(out)} free-licence video(s)")
    return out


# ------------------------------------------------------------------ DVIDS (wired; off until the owner has a key)
def dvids(q, orient, log, key, want_long_side=1920, limit=5):
    """DVIDS video candidates (US military / government footage, public domain; credit the unit). Needs DVIDS_API_KEY.
    Not verified against the live API yet (no key): any surprise in the answer returns nothing."""
    if orient == "portrait" or not key:
        return []
    deadline = time.time() + BUDGET
    terms = _words(q)
    if not terms:
        return []
    j = _get(f"{DVIDS}/search", {"api_key": key, "q": terms, "type": "video", "max_results": 10}, deadline, log, f"DVIDS '{q[:40]}'")
    out = []
    for r in (j or {}).get("results") or []:
        if len(out) >= limit or time.time() > deadline: break
        aid = r.get("id")
        if not aid: continue
        a = _get(f"{DVIDS}/asset", {"api_key": key, "id": aid}, deadline, log, "DVIDS asset")
        a = (a or {}).get("results") or {}
        files = [f for f in (a.get("files") or []) if str(f.get("src", "")).lower().split("?")[0].endswith(".mp4")]
        wide = [f for f in files if int(f.get("width") or 0) > int(f.get("height") or 0)]
        files = [f for f in wide if int(f.get("height") or 0) >= 480]
        if not files: continue
        f = min(files, key=lambda f: (abs(int(f.get("width") or 0) - want_long_side), -int(f.get("width") or 0)))
        small = min(wide, key=lambda f: int(f.get("height") or 0))   # the contact sheet reads the smallest file
        title = _plain(a.get("title") or r.get("title"), 90)
        who = _plain(a.get("credit") or a.get("unit_name") or r.get("unit_name") or "DVIDS", 60)
        page = a.get("url") or r.get("url") or "https://www.dvidshub.net"
        dur = float(a.get("duration") or f.get("duration") or 0)
        out.append({"id": "dv" + re.sub(r"[^A-Za-z0-9]", "", str(aid))[:40], "src": "DVIDS", "orient": "landscape", "query": q,
                    "dur": round(dur, 1), "w": int(f["width"]), "h": int(f["height"]), "file": f["src"], "page": page,
                    "author": who, "license": "pd",
                    "desc": (title + ". " + _plain(a.get("description") or r.get("description"), 160)).strip(),
                    "preview": small["src"],
                    "credit": f"Video: \"{title[:80]}\", {who}, via DVIDS (public domain; no endorsement implied) - {page}",
                    "clip_credit": f"Clip: {who[:40]} · DVIDS"})
    if out: log(f"  DVIDS '{q[:40]}': {len(out)} video(s)")
    return out
