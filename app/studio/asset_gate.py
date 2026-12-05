"""Asset gate (owner 2026-12-05, "make sure all assets are good before assembly" + "backups in tow"): the last check of a
timeline's media before Remotion bundles it. Runs at the end of render_media.sanitize_timeline (explainer and Short), after
the clips' decode check, so the flow is unchanged - it only acts on a broken asset.

1. Pictures (image backgrounds, layer pictures, graphic thumbnails): must exist in the public dir and open. A missing one is
   copied back from the job when a file of the same name is there (a stage that wrote it elsewhere); else the shot falls to
   its backup (the previous good picture of the beat), and only then to a headline card.
2. Clips: index (moov) moved to the front when it sits at the end - two such clips failed through the render proxy while
   three pieces fetched at once (2026-12-04 AI reckoning).
3. Backups in tow: a still of EVERY clip is made now, before the bundle. Remotion copies the public dir when it bundles, so
   a still made mid-render by the runtime recovery was never served (404) and the piece failed again; now the recovery's
   still is already in the bundle.
Each fix is a beat_smoke.CATALOG entry (asset-missing, moov-at-end, backup-after-bundle)."""
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import media


def _pic_ok(p):
    p = Path(p)
    if not p.is_file() or p.stat().st_size < 32: return False
    try:
        from PIL import Image
        with Image.open(p) as im: im.verify()
        return True
    except Exception:
        return False


def _moov_at_end(p):
    """True when the clip's index (moov atom) comes after its media data (mdat): walk the top-level atoms."""
    import struct
    try:
        with open(p, "rb") as f:
            size_total = Path(p).stat().st_size; pos = 0
            while pos + 8 <= size_total:
                f.seek(pos); hdr = f.read(16)
                if len(hdr) < 8: return False
                n, kind = struct.unpack(">I4s", hdr[:8])
                if n == 1 and len(hdr) >= 16: n = struct.unpack(">Q", hdr[8:16])[0]
                elif n == 0: n = size_total - pos
                if kind == b"moov": return False
                if kind == b"mdat": return True
                if n < 8: return False
                pos += n
    except OSError:
        pass
    return False


def _faststart(p, log):
    tmp = p.with_name("_fs_" + p.name)
    try:
        media.ff("-i", p, "-map", "0", "-c", "copy", "-movflags", "+faststart", tmp, timeout=300)
        if tmp.is_file() and tmp.stat().st_size > 0.9 * p.stat().st_size:
            tmp.replace(p); return True
    except Exception as e:
        log(f"  asset gate: could not move the index of {p.name} to the front ({str(e)[:80]})")
    tmp.unlink(missing_ok=True); return False


def _recover(job, root, rel):
    """A same-named file elsewhere in the job -> copied into the public dir. -> True when the picture is good now."""
    name = Path(rel).name
    for cand in job.rglob(name):
        if cand.is_file() and root not in cand.parents and _pic_ok(cand):
            dst = root / rel; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(cand, dst)
            return _pic_ok(dst)
    return False


def _card(bg, beat):
    title = beat.get("title") or " ".join(str(w[0]) for w in beat.get("words", [])[:12]) or str(beat.get("id", "")).replace("_", " ")
    return {**{k: bg[k] for k in ("from", "slot") if k in bg}, "type": "graphic",
            "g": {"kind": "headline", "text": title[:90], "kicker": "VIDEO STUDIO", "sub": ""}}


def gate(data, public_dir, log=print, workers=6):
    """-> [(beat id, catalog id, what was done)]. Changes `data` and the staged public files in place."""
    from .render_media import still_of_clip, _still_bg
    root = Path(public_dir).resolve(); job = root.parent.parent if root.parent.name in ("build", "short") else root.parent
    done, checked, clips = [], {}, set()

    def pic(rel):
        if rel not in checked:
            p = (root / rel).resolve()
            ok = p.is_relative_to(root) and _pic_ok(p)
            if not ok and p.is_relative_to(root) and _recover(job, root, rel): ok = "recovered"
            checked[rel] = ok
        return checked[rel]

    for beat in data.get("beats") or []:
        bid = beat.get("id"); bgs = beat.get("bgs") or []; last_good = None
        for i, bg in enumerate(bgs):
            t = bg.get("type")
            if t == "video" and bg.get("src"): clips.add(bg["src"]); continue
            if t == "image" and bg.get("src") and not str(bg["src"]).startswith(("http:", "https:")):
                ok = pic(bg["src"])
                if ok == "recovered": done.append((bid, "asset-missing", f"{bg['src']} was not in the render folder: copied back from the job"))
                if ok: last_good = bg; continue
                if last_good is not None:
                    bgs[i] = {**{k: bg[k] for k in ("from", "slot", "tag", "side_credit", "cut") if k in bg}, "type": "image",
                              "src": last_good["src"], "cam": "pull" if last_good.get("cam") == "push" else "push"}
                    done.append((bid, "asset-missing", f"{bg['src']} missing or unreadable: the beat's previous picture instead"))
                else:
                    bgs[i] = _card(bg, beat); done.append((bid, "asset-missing", f"{bg['src']} missing or unreadable: headline card"))
            elif t == "layers":
                good = [s for s in bg.get("layers") or [] if pic(s)]
                if len(good) < len(bg.get("layers") or []):
                    done.append((bid, "asset-missing", f"{len(bg['layers']) - len(good)} layer picture(s) missing: dropped"))
                    if good: bg["layers"] = good
                    else: bgs[i] = _card(bg, beat)
            elif t == "graphic":
                th = (bg.get("g") or {}).get("thumb")
                if th and not str(th).startswith(("http:", "https:")) and not pic(th):
                    bg["g"].pop("thumb", None); done.append((bid, "asset-missing", f"graphic thumbnail {th} missing: drawn without it"))
        for g in beat.get("graphics") or []:
            th = (g.get("g") or {}).get("thumb")
            if th and not str(th).startswith(("http:", "https:")) and not pic(th):
                g["g"].pop("thumb", None); done.append((bid, "asset-missing", f"card thumbnail {th} missing: drawn without it"))

    def prep(src):
        p = (root / src).resolve()
        if not p.is_file() or not p.is_relative_to(root): return src, False, None
        moved = _moov_at_end(p) and _faststart(p, lambda *_: None)
        return src, moved, still_of_clip(root, src)   # the backup, made BEFORE the bundle copies the folder

    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(prep, sorted(clips)))
    moved = [s for s, m, _ in res if m]; stills = {s: st for s, _, st in res if st}
    if moved: done.append(("*", "moov-at-end", f"{len(moved)} clip(s): index moved to the front"))
    for beat in data.get("beats") or []:
        for bg in beat.get("bgs") or []:
            if bg.get("type") == "video" and stills.get(bg.get("src")): bg["backup"] = stills[bg["src"]]
    log(f"Asset gate: {len(checked)} picture(s) and {len(clips)} clip(s) checked; {len(stills)} backup still(s) ready before the bundle"
        + (f"; {len(done)} fixed" if done else ""))
    for bid, cid, what in done: log(f"  asset gate {bid}: [{cid}] {what}")
    return done
