"""Shot cutting (owner, 2026-11-29: "when you show still renditions you are mostly zooming or panning very very slowly ... show shots
from different angles, like overhead shot, dolly shot, zoom in, zoom out, pan etc."). One pass over a finished Teaser timeline,
for explainers and Shorts alike:

  - a generated / sourced STILL on screen longer than ~1.5 sub-shots is cut into sub-shots (explainer ~4 s, Short ~2.5 s). Each
    sub-shot is its own background, so camera_moves gives each a different designed move (wide, push, low angle, pan, pull,
    crane, dolly, hero, tilt, close, overhead spin) and they meet with HARD cuts (the Flow factory's rule: one slow move over
    12 s reads as "a zoomed image drifting"; cuts are what make the shots visible);
  - a CLIP plays at real speed, never slowed and never frozen. A slot longer than a sub-shot is cut between the clip and
    punch-in "angles" of it (a closer crop on a different part of the frame, from another point in the clip);
  - your own footage, source excerpts, slides/charts, credited photos and graphics are left exactly as they were.
Off with shot_cuts: false."""
import math

PUNCH = [None, {"s": 1.32, "x": 0.30, "y": 0.42}, {"s": 1.26, "x": 0.70, "y": 0.45}, {"s": 1.42, "x": 0.50, "y": 0.36}]
STARTS = [0.0, 0.55, 0.2, 0.85]


def _own(bg):
    tag = str(bg.get("tag") or "").upper()
    return bool(bg.get("user") or bg.get("seq") or bg.get("insert") or bg.get("framed") or "YOUR FOOTAGE" in tag or "SOURCE" in tag
                or "FILE" == tag or bg.get("textbg") or bg.get("inset"))


def still_ok(bg):
    if bg.get("type") != "image" or _own(bg): return False
    if bg.get("fit") == "still": return False                      # a slide / chart stays readable
    if bg.get("fit") == "frame" and bg.get("credit"): return False  # a credited photo is shown whole
    return bool(bg.get("src"))


# designed renders: a chart, a STAGE / Blender scene, motion graphics, Unreal, HyperFrames, three.js. Their framing IS the
# design; a punch-in crops into it (owner 2026-11-30: the PBS 4.8 GW chart played as a blown-up "4.8")
DESIGNED = ("BLENDER", "STAGE", "UNREAL", "MOTION", "HYPERFRAMES", "THREEJS", "STUDIO3D", "PHYSICS", "CHART", "GRAPHIC", "ATLAS", "CARD")


def designed(bg):
    tag = str(bg.get("tag") or "").upper()
    return any(k in tag for k in DESIGNED)


def clip_ok(bg):
    return bg.get("type") == "video" and not _own(bg) and not designed(bg) and bool(bg.get("src"))


def split(data, sub_secs, clip_len, log=print):
    """Cut the timeline's shots in place. clip_len(src) -> the clip's length in seconds (0 if unknown). -> number of cuts added."""
    added = 0
    for b in data.get("beats", []):
        bgs = b.get("bgs") or []
        if not bgs: continue
        out = []
        for i, bg in enumerate(bgs):
            a = float(bg.get("from", 0))
            e = float(bgs[i + 1].get("from", b["dur"])) if i + 1 < len(bgs) else float(b["dur"])
            dur = max(0.1, e - a)
            if still_ok(bg) and dur > sub_secs * 1.5:
                n = max(2, round(dur / sub_secs))
                for k in range(n):
                    nb = dict(bg, **{"from": round(a + dur * k / n, 3)})
                    nb.pop("cam", None)
                    if k: nb["cut"] = True
                    out.append(nb)
                added += n - 1
                continue
            if clip_ok(bg):
                d = float(clip_len(bg["src"]) or 0)
                nb = dict(bg); nb.pop("freezeAt", None); nb["rate"] = 1.0   # real speed, never frozen
                if d <= 0:
                    out.append(dict(bg)); continue
                n = max(1, math.ceil(dur / max(0.5, min(d, sub_secs * 1.25))))
                if n == 1:
                    out.append(nb); continue
                sub = dur / n
                for k in range(n):
                    sb = dict(nb, **{"from": round(a + sub * k, 3)})
                    room = max(0.0, d - sub - 0.15)
                    st = round(room * STARTS[k % len(STARTS)], 2) + float(bg.get("start", 0) or 0) * (k == 0)
                    if st > 0: sb["start"] = st
                    else: sb.pop("start", None)
                    p = None if bg.get("fit") == "frame" else PUNCH[k % len(PUNCH)]   # a landscape clip shown whole: cut, no crop
                    if p: sb["punch"] = p
                    if k: sb["cut"] = True
                    if sub > d - 0.05: sb["freezeAt"] = max(0.1, round(d - (sb.get("start") or 0) - 0.12, 2))   # a very short clip
                    out.append(sb)
                added += n - 1
                continue
            out.append(bg)
        b["bgs"] = out
    if added: log(f"Shot cuts: {added} extra cut(s) - stills get a new camera move per sub-shot, clips play at real speed with punch-in angles")
    return added
