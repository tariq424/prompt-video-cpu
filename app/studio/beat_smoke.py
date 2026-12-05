"""Beat smoke test: a catalog of bugs the owner has already found and we fixed, checked on EVERY beat of every render.

owner 2026-12-05: "maybe have catalog of fixed bug that you smoke test upon each beats render" - a bug that was fixed once
must never come back silently with a "pass" status. Two halves:

  guard(data, pub, log)   before a render (the whole video, and every beat splice): each shot of each beat is checked
                          against the catalog; what can be put right in the timeline is put right there and logged.
  scan(mp4, data, log)    after a render: every beat's frames are measured (flashes, stutter, black holes); the beats
                          that fail are written to <video>.smoke.json and logged, for a splice of only those beats.

Each catalog entry names the owner's report it came from, so the log says WHICH old bug was caught."""
import json, math
from pathlib import Path

FPS = 30
TAIL = 1.15   # Teaser.tsx: every shot plays OVERLAP_S = 1.0 s (framed 1.1 s) under the next one (the double exposure); + margin

# id -> (owner report, what the guard / scan does)
CATALOG = {
    "short-crop": ("2026-12-05 'look at how badly the shorts are clipped': a wide source clip cropped down the middle of the tall "
                   "frame cut its own text and zoomed it ~1.8x", "guard: shown whole over a blurred copy (fit=frame)"),
    "punch-on-whole": ("2026-12-05 'unacceptable zoom and clip, even with pass status': a punch-in (zoom crop) on a clip that is "
                       "meant to be shown whole", "guard: punch removed from fit=frame/portal shots"),
    "slow-motion": ("2026-12-05 'visible judder when using source clips': a clip slowed (rate 0.6-0.98) to fill its slot repeats "
                    "frames", "guard: real speed, last frame held"),
    "overrun": ("2026-12-05 AI-reckoning splice: a clip shorter than its slot plus the 0.4 s it plays under the next shot made "
                "the player seek past its end and the render stalled", "guard: its last frame is held (freezeAt)"),
    "flash": ("2026-12-04 Katt 13:10/13:39 and 4:14/11:16: a shot on screen for a blink at a beat's start or end",
              "scan: a shot under 0.5 s inside a beat"),
    "stutter": ("2026-12-05: 24 fps footage put on the 30 fps timeline by repeating every 4th frame; slowed clips",
                "scan: 10%+ of a moving shot's frames repeat (source_visuals.to30 blends 24/25 fps footage up to 30)"),
    "black-hole": ("2026-11/12: a missing or failed picture renders as black mid-beat", "scan: 0.2 s+ of black inside a beat"),
    "blueprint": ("2026-12-04 Iran, 2026-12-05 AI reckoning: flat blueprint STAGE scenes, no shade, passed as fine",
                  "guarded where scenes are made (scene_beats.LOOKS has no blueprint; tests/test_fix39_source_first.py)"),
    "chart-illustrative": ("2026-12-05 'why did chart fail?': a chart marked illustrative was thrown away whole, even the numbers "
                           "the narration says", "guarded in render.do_charts (charts.salvage keeps the stated numbers)"),
    "card-over-source": ("2026-12-05 AI reckoning Short 0:45 / 2:51: our compare / icon cards sat on the source clip's own "
                         "caption panel once wide clips were shown whole", "guarded here: cards and emoji over a "
                         "framed source clip or still are lifted above it (top=true, Teaser.tsx)"),
    "asset-missing": ("2026-12-05 pipeline step 4 'make sure all assets are good before assembly': a picture missing from the "
                      "render folder killed a render", "asset_gate: copied back from the job, else the beat's previous picture, "
                      "else a headline card"),
    "moov-at-end": ("2026-12-04 AI reckoning Short: two clips with their index at the end failed through the render proxy",
                    "asset_gate: index moved to the front before the bundle"),
    "backup-after-bundle": ("2026-12-04 AI reckoning: the runtime recovery's still was made after the bundle (404) and the "
                            "piece failed again (25 min lost twice)", "asset_gate: a backup still of every clip made before the bundle"),
    "chart-negative": ("2026-12-05 AI reckoning s2_1 'The Sell-Off': drawdowns (-12/-40/-70 %) drawn on a 0..1 axis, an empty "
                       "chart that passed", "guarded in charts.render (the bar axis spans min..max through zero)"),
}


def _tall(data):
    w, h = data.get("w"), data.get("h")
    return not (w and h) or float(h) > float(w)


def _probe(path):
    """-> (width, height, duration) of a video, or (0, 0, 0)."""
    import subprocess
    from . import media
    try:
        r = subprocess.run([media._bin("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                            "-of", "json", str(path)], capture_output=True, text=True, timeout=20)
        j = json.loads(r.stdout or "{}"); s = (j.get("streams") or [{}])[0]
        return float(s.get("width") or 0), float(s.get("height") or 0), float((j.get("format") or {}).get("duration") or 0)
    except Exception:
        return 0.0, 0.0, 0.0


def _source_like(bg):
    return bg.get("rung") == "source" or str(bg.get("tag") or "").startswith("SOURCE")


def framed_windows(bgs, dur):
    """-> [(t0, t1)] while a whole-frame (fit=frame) source clip is on screen in a tall video. Such a clip sits across the card
    band (y 1000-1430 of 1920) and other people's clips burn their captions / text panels into exactly that part."""
    out = []
    for i, bg in enumerate(bgs):
        whole = (bg.get("type") == "video" and bg.get("fit") == "frame") or (bg.get("type") == "image" and bg.get("pos") is None
                                                                               and bg.get("fit") != "cover")   # source stills: framed too
        if whole and not bg.get("user") and _source_like(bg):
            out.append((bg.get("from") or 0, (bgs[i + 1].get("from") if i + 1 < len(bgs) else dur) or 0))
    return out


def _clear_framed(b):
    """Owner 2026-12-05 ("move them above it"): a graphic card / emoji that would play over a whole-frame source clip is lifted
    into the blurred band ABOVE the clip ("top": true; Teaser.tsx draws it there) -> [(what, count)]."""
    wins = framed_windows(b.get("bgs") or [], b.get("dur") or 0)
    if not wins: return []
    hit = lambda a, e: any(w0 < e and a < w1 for w0, w1 in wins)
    gfx = b.get("graphics") or []; out = []; n = 0
    for i, g in enumerate(gfx):
        nxt = gfx[i + 1]["at"] if i + 1 < len(gfx) else (b.get("dur") or 0)
        if (g.get("g") or {}).get("kind") != "cta" and not g.get("top") and hit(g["at"], g["at"] + min(nxt - g["at"], 4.6)):
            g["top"] = True; n += 1
    if n: out.append(("graphic card(s)", n))
    m = 0
    for ic in b.get("icons") or []:
        if not ic.get("top") and hit(ic["at"], ic["at"] + ic.get("dur", 0)): ic["top"] = True; m += 1
    if m: out.append(("emoji", m))
    return out


def guard(data, pub, log=print):
    """Check every shot of every beat in a Teaser timeline against the catalog and correct it in place.
    -> [(beat id, catalog id, what was done)]."""
    pub = Path(pub); tall = _tall(data); done = []
    for b in data.get("beats") or []:
        bgs = b.get("bgs") or []
        for i, bg in enumerate(bgs):
            if bg.get("type") != "video" or not bg.get("src"): continue
            slot = ((bgs[i + 1].get("from") if i + 1 < len(bgs) else b.get("dur")) or 0) - (bg.get("from") or 0)
            w = h = d = None
            def probe():
                nonlocal w, h, d
                if d is None: w, h, d = _probe(pub / bg["src"])
            if tall and _source_like(bg) and not bg.get("fit") and bg.get("pos") is None and not bg.get("seq") and not bg.get("user"):
                probe()
                if not w or w / max(h, 1) > 1.05:
                    bg["fit"] = "frame"; done.append((b.get("id"), "short-crop", "wide source clip shown whole (fit=frame)"))
            if bg.get("fit") in ("frame", "portal") and bg.get("punch"):
                bg.pop("punch", None); done.append((b.get("id"), "punch-on-whole", "zoom crop removed from a whole-frame clip"))
            r = bg.get("rate")
            if r is not None and float(r) < 0.98 and not bg.get("user"):
                probe(); bg["rate"] = 1.0
                # a shot keeps playing TAIL s under the next one (Teaser.tsx overlap / dissolve): a clip that ends before then
                # must hold its last frame, or the player seeks past its end and the render stalls (2026-12-05, s2 c0deff...)
                if d and d < slot + TAIL: bg["freezeAt"] = round(max(0.1, d - 0.12), 2)
                else: bg.pop("freezeAt", None)
                done.append((b.get("id"), "slow-motion", f"rate {float(r):.2f} -> real speed"))
            elif bg.get("freezeAt") is None and not bg.get("loop") and not bg.get("user"):
                probe(); rt = float(bg.get("rate") or 1.0)
                if d and d / rt < slot + TAIL:
                    bg["freezeAt"] = round(max(0.1, d / rt - 0.12), 2)
                    done.append((b.get("id"), "overrun", f"clip ends {slot + TAIL - d / rt:.2f}s too early: last frame held"))
        if tall:
            for what, n in _clear_framed(b): done.append((b.get("id"), "card-over-source", f"{what} lifted above the clip ({n}): "
                                                                                       "it sat on a whole-frame source clip's own text"))
    for bid, cid, what in done:
        log(f"  smoke guard {bid}: [{cid}] {what}")
    if done: log(f"  smoke guard: {len(done)} old bug(s) caught and corrected before the render")
    return done


def _shots(data, total_frames=None):
    """-> [(beat id, shot index, bg, first frame, end frame)] on the 30 fps timeline."""
    out = []
    for b in data.get("beats") or []:
        bgs = b.get("bgs") or []
        for i, bg in enumerate(bgs):
            a = (b.get("start") or 0) + (bg.get("from") or 0)
            e = (b.get("start") or 0) + ((bgs[i + 1].get("from") if i + 1 < len(bgs) else b.get("dur")) or 0)
            fa, fe = int(round(a * FPS)), int(round(e * FPS))
            if total_frames: fe = min(fe, total_frames)
            if fe > fa: out.append((b.get("id"), i, bg, fa, fe))
    return out


def stutter(d):
    """Share of frames that repeat the one before while their neighbours move (a frame barely changes, the frames around it
    do): the cadence of fps=30 on 24 fps footage (every 4th frame, ~0.2) and of slowed clips. Smooth slow motion is not
    counted. Calibrated 2026-12-05 on the AI-reckoning explainer: real-speed clips 0.00-0.06, every stuttering one >= 0.15."""
    n = k = 0
    for i in range(1, len(d) - 1):
        nb = max(d[i - 1], d[i + 1])
        if nb > 0.08:
            n += 1; k += d[i] < 0.25 * nb
    return k / n if n >= 20 else 0.0


def measure(diffs, lumas, a, e, bg):
    """Problems in one shot from its per-frame differences and brightness (frames a..e-1). -> [(catalog id, detail)]."""
    probs = []
    d = diffs[a + 1:e]; l = lumas[a:e]
    if len(d) < 6: return probs
    # flash: a hard cut leaves a picture on screen for under 0.5 s (dissolves rise gradually and are not cuts)
    srt = sorted(d); med = srt[len(srt) // 2]
    cuts = [k for k, x in enumerate(d) if x > max(28.0, 8 * med)]
    edges = [0] + [k + 1 for k in cuts] + [len(d) + 1]
    for p, q in zip(edges, edges[1:]):
        if 0 < q - p < int(0.5 * FPS) and not (p == 0 and q - p < 3):
            probs.append(("flash", f"a picture on screen for {(q - p) / FPS:.2f}s at +{p / FPS:.1f}s")); break
    # stutter: a moving video shot whose frames repeat often (skip the held last frame and the 0.4 s seam dissolve)
    if bg.get("type") == "video":
        hold = bg.get("freezeAt")
        end = len(d) if hold is None else min(len(d), int(float(hold) * FPS) - 1)
        m = d[int(1.0 * FPS):end]   # past the 0.9 s double exposure
        reps = stutter(m)
        if len(m) >= FPS and reps >= 0.10:
            probs.append(("stutter", f"{reps:.0%} of frames repeat while the picture moves"))
    # black hole: 0.2 s+ of black inside the shot (not its first or last 3 frames)
    run = best = 0
    for x in l[3:-3]:
        run = run + 1 if x < 8 else 0; best = max(best, run)
    if best >= int(0.2 * FPS): probs.append(("black-hole", f"{best / FPS:.2f}s of black"))
    return probs


def _frames(mp4, start=0, end=None):
    """-> (diffs, lumas): mean absolute difference to the previous frame and mean brightness, per frame (160x90 grey)."""
    import cv2, numpy as np
    cap = cv2.VideoCapture(str(mp4)); diffs, lumas = [], []
    if start: cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    prev = None; n = start
    while end is None or n < end:
        ok, fr = cap.read()
        if not ok: break
        g = cv2.resize(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), (160, 90), interpolation=cv2.INTER_AREA).astype(np.int16)
        diffs.append(0.0 if prev is None else float(np.abs(g - prev).mean())); lumas.append(float(g.mean()) if g.max() < 40 else 255.0)   # 'black' = dark AND nothing lit (a dark neon scene is not black); prev = g; n += 1
    cap.release()
    return diffs, lumas


def scan(mp4, data, log=print, only=None, report=True):
    """Measure every shot of every beat (or only beats in `only`) in a rendered video. -> {beat id: [(catalog id, detail)]}."""
    mp4 = Path(mp4)
    shots = [s for s in _shots(data) if not only or s[0] in only]
    if not shots: return {}
    a0 = min(s[3] for s in shots) if only else 0
    e0 = max(s[4] for s in shots) if only else None
    diffs, lumas = _frames(mp4, a0, e0)
    bad = {}
    for bid, i, bg, a, e in shots:
        for cid, detail in measure(diffs, lumas, a - a0, min(e - a0, len(diffs)), bg):
            bad.setdefault(bid, []).append((cid, f"shot {i}: {detail}"))
    for bid, ps in bad.items():
        log(f"  smoke scan {bid}: " + "; ".join(f"[{c}] {d}" for c, d in ps))
    log(f"  smoke scan: {len(shots)} shot(s) checked, " + (f"{len(bad)} beat(s) need a splice: {', '.join(bad)}" if bad else "all clean"))
    if report:
        try:
            out = mp4.with_suffix(".smoke.json")
            prev = json.loads(out.read_text(encoding="utf-8")) if (only and out.exists()) else {}
            beats = {k: v for k, v in (prev.get("beats") or {}).items() if not only or k not in only}
            beats.update({k: [{"bug": c, "detail": d, "why": CATALOG.get(c, ("", ""))[0]} for c, d in v] for k, v in bad.items()})
            out.write_text(json.dumps({"video": mp4.name, "beats": beats}, indent=1), encoding="utf-8")
        except OSError:
            pass
    return bad
